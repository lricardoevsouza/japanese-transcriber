// jt_audiocap — captura o áudio do sistema no macOS e escreve PCM float32 mono 16 kHz
// (little-endian) em stdout. Encerra quando stdin é fechado (processo pai terminou).
//
// Modos:
//   1) ScreenCaptureKit (macOS 13+) — padrão; precisa da permissão "Gravação de Tela e Áudio".
//   2) Core Audio Process Tap (macOS 14.2+) — usado quando não há monitor disponível
//      (ex.: tela bloqueada/apagada) ou com --tap.
//
// Compilar:  swiftc -O -target arm64-apple-macos13 -o jt_audiocap jt_audiocap.swift
import AudioToolbox
import CoreAudio
import CoreMedia
import Foundation
import ScreenCaptureKit

setvbuf(stdout, nil, _IONBF, 0)
let outHandle = FileHandle.standardOutput
let writeLock = NSLock()

func log(_ msg: String) {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
}

func fail(_ msg: String, code: Int32) -> Never {
    log(msg)
    exit(code)
}

func emit(_ samples: UnsafePointer<Float>, _ count: Int) {
    guard count > 0 else { return }
    let data = Data(bytes: samples, count: count * MemoryLayout<Float>.size)
    writeLock.lock()
    defer { writeLock.unlock() }
    do { try outHandle.write(contentsOf: data) } catch { exit(0) }
}

// ------------------------------------------------------------------ ScreenCaptureKit
final class SCKCapturer: NSObject, SCStreamOutput, SCStreamDelegate {
    var stream: SCStream?

    /// Retorna false se não há monitor disponível.
    func start() async -> Bool {
        var content: SCShareableContent?
        for _ in 0..<3 {
            do {
                content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
            } catch {
                fail("PERMISSION: \(error.localizedDescription)", code: 3)
            }
            if content?.displays.first != nil { break }
            try? await Task.sleep(nanoseconds: 500_000_000)
        }
        guard let display = content?.displays.first else { return false }
        let filter = SCContentFilter(display: display, excludingApplications: [], exceptingWindows: [])
        let cfg = SCStreamConfiguration()
        cfg.capturesAudio = true
        cfg.excludesCurrentProcessAudio = true
        cfg.sampleRate = 16000
        cfg.channelCount = 1
        cfg.width = 2
        cfg.height = 2
        cfg.minimumFrameInterval = CMTime(value: 1, timescale: 1)
        cfg.queueDepth = 5
        let s = SCStream(filter: filter, configuration: cfg, delegate: self)
        do {
            try s.addStreamOutput(self, type: .audio, sampleHandlerQueue: DispatchQueue(label: "jt.audio"))
            try s.addStreamOutput(self, type: .screen, sampleHandlerQueue: DispatchQueue(label: "jt.screen"))
            try await s.startCapture()
        } catch {
            fail("START_FAILED: \(error.localizedDescription)", code: 5)
        }
        stream = s
        log("READY sck")
        return true
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sb: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .audio, sb.isValid else { return }
        try? sb.withAudioBufferList { abl, _ in
            guard let first = abl.first, let ptr = first.mData else { return }
            let n = Int(first.mDataByteSize) / MemoryLayout<Float>.size
            emit(ptr.assumingMemoryBound(to: Float.self), n)
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        // Ex.: a tela foi bloqueada. Tenta continuar com o Process Tap.
        log("SCK_STOPPED: \(error.localizedDescription)")
        if #available(macOS 14.2, *) {
            DispatchQueue.main.async {
                do { try startTap() } catch { fail("STOPPED: \(error.localizedDescription)", code: 6) }
            }
        } else {
            fail("STOPPED: \(error.localizedDescription)", code: 6)
        }
    }
}

// ------------------------------------------------------------------ Core Audio Process Tap
final class Resampler {
    let ratio: Double   // taxa de entrada / 16000
    var pos: Double = 0
    var prev: Float = 0
    var out: [Float] = []
    init(inputRate: Double) { ratio = inputRate / 16000.0 }

    /// Interpolação linear contínua entre blocos.
    func process(_ x: [Float]) -> [Float] {
        out.removeAll(keepingCapacity: true)
        let n = x.count
        while pos < Double(n) {
            let i = Int(pos.rounded(.down))
            let frac = Float(pos - Double(i))
            let a = i == 0 ? prev : x[i - 1]
            let b = x[i]
            out.append(a + (b - a) * frac)
            pos += ratio
        }
        pos -= Double(n)
        if n > 0 { prev = x[n - 1] }
        return out
    }
}

var tapHolder: AnyObject?

@available(macOS 14.2, *)
final class TapCapturer {
    var tapID = AudioObjectID(kAudioObjectUnknown)
    var aggID = AudioObjectID(kAudioObjectUnknown)
    var procID: AudioDeviceIOProcID?
    var resampler: Resampler!

    func start() throws {
        let desc = CATapDescription(stereoGlobalTapButExcludeProcesses: [])
        desc.uuid = UUID()
        desc.muteBehavior = .unmuted
        desc.isPrivate = true
        var err = AudioHardwareCreateProcessTap(desc, &tapID)
        guard err == noErr else { throw NSError(domain: "tap", code: Int(err)) }

        var addr = AudioObjectPropertyAddress(mSelector: kAudioTapPropertyFormat,
                                              mScope: kAudioObjectPropertyScopeGlobal,
                                              mElement: kAudioObjectPropertyElementMain)
        var asbd = AudioStreamBasicDescription()
        var size = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
        err = AudioObjectGetPropertyData(tapID, &addr, 0, nil, &size, &asbd)
        guard err == noErr else { throw NSError(domain: "tapformat", code: Int(err)) }
        resampler = Resampler(inputRate: asbd.mSampleRate > 0 ? asbd.mSampleRate : 48000)

        let aggDesc: [String: Any] = [
            kAudioAggregateDeviceNameKey: "JapaneseTranscriber Tap",
            kAudioAggregateDeviceUIDKey: UUID().uuidString,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceIsStackedKey: false,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceTapListKey: [
                [kAudioSubTapDriftCompensationKey: true, kAudioSubTapUIDKey: desc.uuid.uuidString],
            ],
        ]
        err = AudioHardwareCreateAggregateDevice(aggDesc as CFDictionary, &aggID)
        guard err == noErr else { throw NSError(domain: "aggregate", code: Int(err)) }

        let q = DispatchQueue(label: "jt.tap")
        err = AudioDeviceCreateIOProcIDWithBlock(&procID, aggID, q) { [weak self] _, inData, _, _, _ in
            guard let self = self else { return }
            let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: inData))
            var mono: [Float] = []
            var totalCh = 0
            for buf in abl {
                guard let p = buf.mData else { continue }
                let ch = max(1, Int(buf.mNumberChannels))
                let frames = Int(buf.mDataByteSize) / (MemoryLayout<Float>.size * ch)
                let f = p.assumingMemoryBound(to: Float.self)
                if mono.isEmpty { mono = [Float](repeating: 0, count: frames) }
                for i in 0..<min(frames, mono.count) {
                    var s: Float = 0
                    for c in 0..<ch { s += f[i * ch + c] }
                    mono[i] += s
                }
                totalCh += ch
            }
            if totalCh > 1 { for i in 0..<mono.count { mono[i] /= Float(totalCh) } }
            let out = self.resampler.process(mono)
            out.withUnsafeBufferPointer { emit($0.baseAddress!, $0.count) }
        }
        guard err == noErr, let pid = procID else { throw NSError(domain: "ioproc", code: Int(err)) }
        err = AudioDeviceStart(aggID, pid)
        guard err == noErr else { throw NSError(domain: "start", code: Int(err)) }
        log("READY tap")
    }

    func stop() {
        if let pid = procID {
            AudioDeviceStop(aggID, pid)
            AudioDeviceDestroyIOProcID(aggID, pid)
        }
        if aggID != kAudioObjectUnknown { AudioHardwareDestroyAggregateDevice(aggID) }
        if tapID != kAudioObjectUnknown { AudioHardwareDestroyProcessTap(tapID) }
    }
}

func startTap() throws {
    if #available(macOS 14.2, *) {
        let t = TapCapturer()
        try t.start()
        tapHolder = t
    } else {
        fail("NO_DISPLAY", code: 4)
    }
}

func cleanupAndExit(_ code: Int32) -> Never {
    if #available(macOS 14.2, *), let t = tapHolder as? TapCapturer { t.stop() }
    exit(code)
}

// ------------------------------------------------------------------ main
let forceTap = CommandLine.arguments.contains("--tap")
let sck = SCKCapturer()

Task {
    if !forceTap, await sck.start() { return }
    DispatchQueue.main.async {
        do { try startTap() } catch { fail("START_FAILED: tap \(error)", code: 5) }
    }
}

signal(SIGTERM) { _ in cleanupAndExit(0) }

// Encerra quando o processo pai fecha o stdin.
Thread.detachNewThread {
    while true {
        let d = FileHandle.standardInput.availableData
        if d.isEmpty { cleanupAndExit(0) }
    }
}

dispatchMain()
