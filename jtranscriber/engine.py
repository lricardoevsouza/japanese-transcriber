"""Motor em tempo real: captura → segmentação por pausas → Whisper → análise → tradução.

Roda em threads próprias e comunica com a interface por sinais Qt.
"""
from __future__ import annotations

import logging
import queue
import re
import shutil
import threading
import time
import traceback

import numpy as np
from PySide6.QtCore import QObject, Signal

from . import japanese
from .audio import SAMPLE_RATE
from .audio.capture import make_source
from .config import Settings
from . import models
from .audio.wavfile import read_wav
from .sessions import Session
from .translation import Translator
from .i18n import t

log = logging.getLogger(__name__)

# Frases que o Whisper costuma "alucinar" em silêncio/música.
HALLUCINATIONS = [
    "ご視聴ありがとうございました", "ご視聴ありがとうございます", "チャンネル登録",
    "最後までご視聴", "字幕", "おやすみなさい。", "ありがとうございました。",
    "日本語の会話の書き起こし",
]

SOUND_RMS = 0.004          # abaixo disso é silêncio (o limite real se adapta ao volume da fala)
MIN_SOUND_RMS = 0.0005     # limite mínimo, para áudio muito baixo
NOISE_FACTOR = 3.0         # fala = bem acima do ruído de fundo medido
INCOMPLETE_SILENCE_S = 2.5 # frase cortada no meio (termina em に, の, て…): espera mais antes de fechar
MAX_GAIN = 8.0             # amplificação máxima do áudio baixo antes de transcrever
MAX_SEGMENT_S = 8.0        # força o fechamento de um trecho longo
EARLY_COMMIT_S = 2.5       # a partir daqui, frases completas são confirmadas sem esperar pausa
SENTENCE_END = {"。", "！", "？", "!", "?", "…"}
END_SILENCE_S = 0.6        # pausa que encerra uma frase
KEEP_SILENCE_S = 1.0       # silêncio mantido na gravação (o resto é descartado)
PARTIAL_EVERY_S = 1.0
WORD_GAP_BREAK_S = 0.7     # pausa entre palavras que separa frases (quando o Whisper não pontua)
STRETCHED_CHAR_S = 0.6     # palavra com mais que isso por caractere = esticada sobre uma pausa
FILE_CHUNK_S = 20.0        # arquivos anexados: trechos de até ~20 s, cortados no meio das pausas
# Texto de contexto em japonês natural (com kanji e pontuação): o Whisper imita o estilo do prompt,
# o que reduz frases inteiras em hiragana e números por extenso.
PROMPT_PREFIX = "以下は、日本語の会話の書き起こしです。"


def _mmss(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60:02d}:{sec % 60:02d}"


def _context_before(session: Session, seg: dict, lang: str, by: str, n: int = 4) -> list[tuple[str, str]]:
    """As `n` frases anteriores a `seg` com a tradução feita pelo mesmo tradutor (contexto para o LLM)."""
    segs = session.segments
    i = next((k for k in range(len(segs) - 1, -1, -1) if segs[k]["id"] == seg["id"]), len(segs))
    out = []
    for g in segs[max(0, i - n):i]:
        tr = g.get("translations", {}).get(lang)
        if tr and g.get("tr_by", {}).get(lang, "nllb") == by:
            out.append((g.get("text", ""), tr))
    return out


class Engine(QObject):
    partial = Signal(str, str, list)      # session_id, texto provisório, tokens (kana/romaji)
    partial_translation = Signal(str, str, str, str)  # session_id, texto, idioma, tradução
    segment_added = Signal(str, dict)     # session_id, segmento
    segment_updated = Signal(str, dict)   # session_id, segmento (traduções novas)
    stats = Signal(str, float, int)       # session_id, duração, palavras
    level = Signal(float)                 # nível do áudio capturado (0–1), para o medidor
    status = Signal(str)
    error = Signal(str)
    state_changed = Signal(bool)          # ouvindo?
    reprocessed = Signal(str)             # session_id
    file_progress = Signal(str, float, str)   # session_id, fração (−1 = indeterminado), mensagem
    file_state = Signal(str, bool)        # session_id, transcrevendo arquivo?
    task_changed = Signal()               # começou/terminou reprocessar ou traduzir uma sessão
    task_progress = Signal(str, str, int, int)   # session_id, idioma, frases feitas, total

    def __init__(self, settings: Settings, translator: Translator, dictionary=None):
        super().__init__()
        self.settings = settings
        self.translator = translator
        self.dictionary = dictionary
        self._model = None
        self._model_key = None
        self._model_lock = threading.Lock()
        self._audio_q: queue.Queue = queue.Queue()
        self._tr_q: queue.Queue = queue.Queue()
        self._running = False
        self._source = None
        self._session: Session | None = None
        self._asr_thread = None
        self._partial_slot = None          # (session, texto) mais recente a traduzir provisoriamente
        self._partial_lock = threading.Lock()
        self._file_session: Session | None = None   # arquivo sendo transcrito
        self._task: str | None = None           # reprocess | translate
        self._task_sid: str | None = None
        self._task_cancel = threading.Event()
        self._task_lock = threading.Lock()
        self._file_stop = False
        self._file_thread = None
        threading.Thread(target=self._translate_loop, daemon=True).start()

    # ------------------------------------------------------------------ modelo
    def _get_model(self):
        key = (self.settings.model_size, self.settings.device)
        with self._model_lock:
            if self._model is None or self._model_key != key:
                from faster_whisper import WhisperModel
                if not models.is_downloaded(key[0]):
                    models.download(key[0], lambda m, f: self.status.emit(m))
                path = str(models.model_path(key[0]))
                self.status.emit(t("Carregando modelo de transcrição '{name}'…", name=key[0]))
                log.info("carregando modelo %s (%s)", path, key[1])
                device = key[1]
                compute = {"cpu": "int8", "mps": "float16"}.get(device, "default")
                try:
                    self._model = WhisperModel(path, device=device, compute_type=compute)
                except Exception:
                    if device != "cpu":
                        log.exception("falha na GPU; usando CPU")
                        self.status.emit(t("GPU indisponível, usando CPU…"))
                        self._model = WhisperModel(path, device="cpu", compute_type="int8")
                    else:
                        raise
                self._model_key = key
                self.status.emit(t("Modelo carregado."))
            return self._model

    def preload(self):
        threading.Thread(target=self._safe_preload, daemon=True).start()

    def _safe_preload(self):
        try:
            self._get_model()
        except Exception as e:
            self.error.emit(t("Não foi possível carregar o modelo de transcrição:\n{msg}", msg=e))

    # ------------------------------------------------------------------ controle
    @property
    def running(self) -> bool:
        return self._running

    @property
    def session(self) -> Session | None:
        return self._session

    def start(self, session: Session):
        """Carrega o modelo (se preciso), abre a captura e começa a transcrever — tudo em segundo plano."""
        if self.busy:
            return
        self._session = session
        self._running = True
        self._audio_q = queue.Queue()
        self.state_changed.emit(True)
        self._asr_thread = threading.Thread(target=self._run, args=(session, self._audio_q), daemon=True)
        self._asr_thread.start()

    def _run(self, session: Session, q: queue.Queue):
        try:
            model = self._get_model()
        except Exception as e:
            log.exception("falha ao carregar o modelo")
            self.error.emit(t("Não foi possível carregar o modelo de transcrição:\n{msg}", msg=e))
            self._abort(session)
            return
        if not self._running:   # usuário parou enquanto o modelo carregava
            self._abort(session)
            return
        self._warm_translator()
        offset = session.start_recording()
        try:
            src = make_source(self.settings.audio_source)
            log.info("iniciando captura: %s (%s)", src.name, self.settings.audio_source)
            src.start(q.put, self._on_capture_error)
            self._source = src
        except Exception as e:
            log.exception("falha ao iniciar captura")
            self.error.emit(t("Erro ao iniciar captura de áudio:\n{msg}", msg=e))
            self._abort(session)
            return
        self.status.emit(t("Ouvindo: {src} — toque um áudio em japonês.", src=t(src.name)))
        self._asr_loop(model, session, offset, q)

    def _warm_translator(self):
        """Carrega o tradutor já no início, para a primeira frase não esperar."""
        def run():
            for lang in self.settings.live_translation_langs():
                if self.translator.is_available(lang):
                    try:
                        self.translator.translate("はい。", lang)
                    except Exception:
                        log.exception("pré-carregar tradutor")
                    break
        threading.Thread(target=run, daemon=True).start()

    def _abort(self, session: Session):
        self._running = False
        session.stop_recording()
        if self._session is session:
            self._session = None
        self.state_changed.emit(False)

    def stop(self):
        if not self._running:
            return
        log.info("parando")
        self._running = False
        src, self._source = self._source, None
        if src:
            src.stop()
        self._audio_q.put(None)  # finaliza o trecho pendente e encerra a thread
        self.state_changed.emit(False)
        self.status.emit(t("Parado."))

    def _on_capture_error(self, msg: str):
        log.error("erro de captura: %s", msg)
        self.error.emit(msg)
        if self._running:
            self.stop()

    # ------------------------------------------------------------------ arquivos anexados
    @property
    def file_session(self) -> Session | None:
        return self._file_session

    @property
    def busy(self) -> bool:
        return self._running or self._file_session is not None or self._task is not None

    def transcribe_file(self, session: Session, source: str | None = None):
        """Anexa um arquivo de áudio/vídeo (se `source`) e transcreve todo o áudio, do ponto onde
        parou (meta transcribed_to). Os segmentos aparecem aos poucos, como ao ouvir."""
        if self.busy:
            return
        self._file_session = session
        self._file_stop = False
        self.file_state.emit(session.id, True)
        self._file_thread = threading.Thread(target=self._file_job, args=(session, source), daemon=True)
        self._file_thread.start()

    def stop_file(self):
        self._file_stop = True

    def _file_job(self, session: Session, source: str | None):
        sid = session.id
        try:
            if source:
                self._attach(session, source)
            if self._file_stop:
                return
            model = self._get_model()
            self._warm_translator()
            audio = read_wav(session.audio_path)
            self._transcribe_audio(model, session, audio)
        except Exception as e:
            log.exception("transcrição de arquivo")
            self.error.emit(t("Falha ao processar o arquivo:\n{msg}", msg=e))
        finally:
            session.compact()
            self._file_session = None
            self.stats.emit(sid, session.duration, session.words)
            self.file_state.emit(sid, False)

    def _attach(self, session: Session, source: str):
        from pathlib import Path
        from .audio.decode import decode_file
        src = Path(source)
        meta = {"source_name": src.name}
        if session.kind == "video":
            self.file_progress.emit(session.id, -1, t("Copiando o vídeo para a sessão…"))
            dst = session.path / ("video" + src.suffix.lower())
            shutil.copyfile(src, dst)
            meta["video_file"] = dst.name
        self.file_progress.emit(session.id, -1, t("Extraindo o áudio…"))
        audio = decode_file(str(src), lambda f: self.file_progress.emit(
            session.id, f, t("Extraindo o áudio… {pct}%", pct=int(f * 100))))
        if len(audio) == 0:
            raise RuntimeError(t("O arquivo não tem áudio."))
        session.write_full_audio(audio.astype(np.float32))
        session.set_meta(**meta, transcribed_to=0.0, transcription_done=False)
        self.stats.emit(session.id, session.duration, session.words)

    @staticmethod
    def _speech_chunks(audio: np.ndarray, start_s: float) -> list[tuple[int, int]]:
        """Divide o áudio em trechos de até FILE_CHUNK_S para o Whisper, cortando no meio das pausas
        que o detector de voz (VAD) encontra. Os trechos cobrem o áudio inteiro, sem buracos: o VAD só
        escolhe onde cortar, não o que descartar — ele às vezes não reconhece fala (voz de desenho,
        música ao fundo) e a frase sumia ou começava pela metade ("[3]歳から" → "関西から").
        Silêncio de verdade o próprio Whisper ignora."""
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        first = int(start_s * SAMPLE_RATE)
        n = len(audio)
        step = int(FILE_CHUNK_S * SAMPLE_RATE)
        if n - first <= 0:
            return []
        regions = [(r["start"] + first, r["end"] + first) for r in get_speech_timestamps(
            Engine._gain(audio[first:]), VadOptions(threshold=0.35, min_silence_duration_ms=300, speech_pad_ms=200))]
        if not regions:
            return [(a, min(n, a + step)) for a in range(first, n, step)]
        # cada fala vai do meio da pausa anterior ao meio da pausa seguinte
        spans = []
        for i, (a, b) in enumerate(regions):
            left = first if i == 0 else (regions[i - 1][1] + a) // 2
            right = n if i == len(regions) - 1 else (b + regions[i + 1][0]) // 2
            spans.append([left, right])
        chunks: list[list[int]] = []
        for left, right in spans:
            if chunks and right - chunks[-1][0] <= step:
                chunks[-1][1] = right
            else:
                chunks.append([left, right])
        out = []
        for a, b in chunks:     # fala (ou pausa) muito longa: corta em pedaços
            while b - a > step * 1.5:
                out.append((a, a + step))
                a += step
            out.append((a, b))
        return out

    def _transcribe_audio(self, model, session: Session, audio: np.ndarray):
        total = len(audio) / SAMPLE_RATE
        start_s = session.transcribed_to
        self.file_progress.emit(session.id, -1, t("Procurando trechos com fala…"))
        chunks = self._speech_chunks(audio, start_s)
        prompt = session.segments[-1]["text"][-60:] if session.segments else ""
        for a, b in chunks:
            if self._file_stop:
                self.file_progress.emit(session.id, start_s / max(total, 1e-6), t("Transcrição pausada."))
                return
            self.file_progress.emit(session.id, a / SAMPLE_RATE / max(total, 1e-6),
                                    t("Transcrevendo… {pos} de {total}", pos=_mmss(a / SAMPLE_RATE),
                                      total=_mmss(total)))
            # arquivos: sem o filtro de voz interno do Whisper — ele também corta fala que não reconhece
            # (voz de desenho com música: "しんちゃんすごい!泳げるんだ!" sumia); silêncio o Whisper já ignora
            segs = self._transcribe_final(model, audio[a:b], a / SAMPLE_RATE, prompt, vad=False)
            for seg in segs:
                seg = session.add_segment(seg)
                prompt = seg["text"][-60:]
                self.segment_added.emit(session.id, seg)
                self._tr_q.put((session, seg))
            start_s = b / SAMPLE_RATE
            session.set_meta(transcribed_to=start_s)
            self.stats.emit(session.id, session.duration, session.words)
        session.set_meta(transcribed_to=total, transcription_done=True)
        self.file_progress.emit(session.id, 1.0, t("Transcrição concluída."))
        self.status.emit(t("Transcrição concluída."))

    # ------------------------------------------------------------------ ASR
    def _asr_loop(self, model, session: Session, offset: float, q: queue.Queue):
        buf = np.zeros(0, dtype=np.float32)
        buf_start = offset          # tempo (s) na gravação onde `buf` começa
        timeline = offset           # tempo atual da gravação
        had_speech = False
        silence = 0.0
        last_partial = 0.0
        pending = np.zeros(0, dtype=np.float32)
        last_stats = 0.0
        prompt = ""
        started = time.monotonic()
        received = 0.0          # segundos de áudio recebidos
        loud_total = 0.0        # segundos com som
        peak = 0.0
        warned = None
        last_early = 0.0
        speech_level = 0.0      # volume típico da fala (média móvel), para o limite de silêncio
        noise_floor = -1.0      # ruído de fundo medido (desce rápido, sobe devagar)
        last_text = ""          # texto provisório mais recente do trecho atual
        pause_checked = False   # já conferimos se a frase está completa nesta pausa?

        def commit(segs):
            nonlocal prompt
            for seg in segs:
                seg = session.add_segment(seg)
                prompt = seg["text"][-60:]
                self.segment_added.emit(session.id, seg)
                self._tr_q.put((session, seg))

        def finalize(keep_tail=False):
            """Transcreve o buffer. Com keep_tail, confirma só as frases completas e mantém a última
            (que pode continuar) no buffer — assim o texto aparece sem esperar uma pausa."""
            nonlocal buf, buf_start, had_speech, silence, last_text, pause_checked
            segs = self._transcribe_final(model, buf, buf_start, prompt) if (
                had_speech and len(buf) > SAMPLE_RATE * 0.3) else []
            if keep_tail and len(segs) >= 2:
                commit(segs[:-1])
                cut = int((segs[-1]["start"] - 0.2 - buf_start) * SAMPLE_RATE)
                cut = max(0, min(cut, len(buf)))
                buf = buf[cut:]
                buf_start += cut / SAMPLE_RATE
                return
            if keep_tail and len(buf) < SAMPLE_RATE * MAX_SEGMENT_S:
                return  # uma frase só, ainda em andamento
            commit(segs)
            self._set_partial(session, "", [])
            buf = np.zeros(0, dtype=np.float32)
            buf_start = timeline
            had_speech = False
            silence = 0.0
            last_text = ""
            pause_checked = False

        while True:
            try:
                item = q.get(timeout=1.0)
            except queue.Empty:
                item = np.zeros(0, dtype=np.float32)
            if item is None:
                finalize()
                break
            received += len(item) / SAMPLE_RATE
            pending = np.concatenate([pending, item])
            # processa em blocos de 100 ms
            while len(pending) >= SAMPLE_RATE // 10:
                chunk, pending = pending[:SAMPLE_RATE // 10], pending[SAMPLE_RATE // 10:]
                rms = float(np.sqrt(np.mean(chunk * chunk)))
                peak = max(peak, rms)
                # limite de silêncio adaptativo, baseado no ruído de fundo e no volume da fala:
                # áudio inteiro baixo ainda é detectado; ruído constante continua sendo silêncio
                if noise_floor < 0 or rms < noise_floor:
                    noise_floor = rms
                else:
                    noise_floor += (rms - noise_floor) * 0.002
                threshold = min(SOUND_RMS, max(MIN_SOUND_RMS, noise_floor * NOISE_FACTOR))
                if speech_level > 0:
                    threshold = min(threshold, max(MIN_SOUND_RMS, speech_level * 0.25,
                                                   noise_floor * NOISE_FACTOR))
                loud = rms > threshold
                dt = len(chunk) / SAMPLE_RATE
                if loud:
                    loud_total += dt
                    silence = 0.0
                    had_speech = True
                    pause_checked = False
                    speech_level = rms if speech_level <= 0 else speech_level * 0.97 + rms * 0.03
                else:
                    silence += dt
                # grava, descartando silêncios longos (o buffer sempre termina em `timeline`)
                record = loud or silence <= KEEP_SILENCE_S
                if record:
                    timeline = session.append_audio(chunk)
                    buf = np.concatenate([buf, chunk])
                    if not had_speech:
                        buf = buf[-int(SAMPLE_RATE * 0.3):]
                    buf_start = timeline - len(buf) / SAMPLE_RATE
                if had_speech and silence >= END_SILENCE_S:
                    # numa pausa, confere se a frase terminou; se parece cortada (…一瞬に), espera mais
                    if not pause_checked:
                        pause_checked = True
                        try:
                            last_text = self._transcribe_partial(model, buf, prompt)
                        except Exception:
                            last_text = ""
                    waiting = (japanese.looks_incomplete(last_text) and silence < INCOMPLETE_SILENCE_S
                               and len(buf) < SAMPLE_RATE * MAX_SEGMENT_S)
                    if not waiting:
                        finalize()
                elif record and had_speech and len(buf) >= SAMPLE_RATE * MAX_SEGMENT_S:
                    finalize(keep_tail=True)

            now = time.monotonic()
            if now - last_stats > 0.2:
                last_stats = now
                self.stats.emit(session.id, session.duration, session.words)
                self.level.emit(min(1.0, peak * 4) if self._running else 0.0)
                peak = 0.0
                # diagnóstico: avisa se nada chega ou se só chega silêncio
                elapsed = now - started
                if elapsed > 4 and received < 0.5 and warned != "none":
                    warned = "none"
                    log.warning("nenhum áudio recebido em %.0fs", elapsed)
                    self.status.emit(t("⚠ Nenhum áudio está chegando da captura. Verifique a permissão de "
                                       "gravação de tela/áudio do sistema (veja o log)."))
                elif elapsed > 8 and received > 2 and loud_total < 0.2 and warned != "silent":
                    warned = "silent"
                    log.warning("recebendo %.1fs de áudio, mas só silêncio", received)
                    self.status.emit(t("⚠ Recebendo áudio, mas só silêncio. O som está tocando? "
                                       "(No Mac, sem a permissão o áudio chega mudo.)"))
                elif loud_total >= 0.2 and warned in ("none", "silent"):
                    warned = "ok"
                    self.status.emit(t("Ouvindo — áudio chegando."))
            # texto provisório enquanto a frase não termina
            if (self.settings.show_partial and had_speech and len(buf) > SAMPLE_RATE * 0.8
                    and now - last_partial > PARTIAL_EVERY_S and q.qsize() < 5):
                last_partial = now
                try:
                    text = self._transcribe_partial(model, buf, prompt)
                    last_text = text
                    # já há uma frase completa seguida de mais fala? confirma sem esperar a pausa
                    if (len(buf) > SAMPLE_RATE * EARLY_COMMIT_S and now - last_early > 1.5
                            and re.search(r"[。！？!?].+", text)):
                        last_early = now
                        finalize(keep_tail=True)
                        text = self._transcribe_partial(model, buf, prompt) if had_speech else ""
                    self._set_partial(session, text, self._analyze_partial(text))
                except Exception:
                    log.exception("parcial")

        session.stop_recording()
        self.level.emit(0.0)        # medidor volta a zero ao terminar
        self.stats.emit(session.id, session.duration, session.words)
        if self._session is session:
            self._session = None

    def _analyze_partial(self, text: str) -> list:
        if not text:
            return []
        return japanese.analyze(text)

    def _set_partial(self, session: Session, text: str, tokens: list):
        self.partial.emit(session.id, text, tokens)
        with self._partial_lock:
            self._partial_slot = (session, text) if text else None

    @staticmethod
    def _bad_text(text: str) -> bool:
        t = text.strip()
        if not t:
            return True
        if len(re.sub(r"[\s。、！？!?,.…ー〜]", "", t)) <= 1:   # "ん", "あ": ruído, não uma frase
            return True
        if any(h in t for h in HALLUCINATIONS) and len(t) < 30:
            return True
        if re.search(r"(.{1,6})\1{5,}", t):  # repetição em loop
            return True
        return False

    @staticmethod
    def _gain(audio: np.ndarray) -> np.ndarray:
        """Amplifica áudio baixo (até MAX_GAIN×) para o Whisper e o filtro de voz não o descartarem."""
        if len(audio) == 0:
            return audio
        peak = float(np.percentile(np.abs(audio), 99.9))
        if peak < 1e-4 or peak >= 0.3:
            return audio
        return np.clip(audio * min(MAX_GAIN, 0.5 / peak), -1.0, 1.0).astype(np.float32)

    def _transcribe_partial(self, model, audio, prompt) -> str:
        audio = self._gain(audio)
        text = ""
        # 1ª tentativa com o texto de contexto (ajuda a escrever com kanji); se o Whisper só
        # repetir o contexto ou alucinar (comum com áudio baixo), tenta de novo sem ele
        for initial in (PROMPT_PREFIX + prompt, None):
            segs, _ = model.transcribe(audio, language="ja", beam_size=1, without_timestamps=True,
                                       condition_on_previous_text=False, vad_filter=False,
                                       initial_prompt=initial)
            text = "".join(s.text for s in segs).strip()
            if not self._bad_text(text):
                return text
        return ""

    def _whisper_words(self, model, audio, start, initial_prompt, vad: bool = True):
        segs, _ = model.transcribe(
            audio, language="ja", beam_size=max(1, int(self.settings.beam_size)),
            word_timestamps=True, condition_on_previous_text=False, vad_filter=vad,
            vad_parameters={"min_silence_duration_ms": 300, "threshold": 0.35},
            initial_prompt=initial_prompt, no_speech_threshold=0.6,
        )
        words = []
        breaks = set()     # fins de segmento do Whisper = fins de frase prováveis
        for s in segs:
            if s.no_speech_prob > 0.8 and s.avg_logprob < -1.0:
                continue
            for w in (s.words or []):
                words.append((w.word, start + w.start, start + w.end))
            if words:
                breaks.add(len(words) - 1)
        # pausa clara entre duas palavras também é fim de frase provável: o Whisper às vezes devolve
        # vários diálogos seguidos sem pontuação nem quebra ("かっこ悪い僕なんか…ほいほいいいか…")
        # Sem o filtro de voz, o Whisper "estica" a palavra que vem depois de uma pausa para cobri-la
        # (僕 com 0,96 s, ほ com 1,54 s): palavra curta muito longa = começo de outra fala.
        for i in range(len(words) - 1):
            nxt = words[i + 1]
            n = max(1, len(nxt[0].strip()))
            if nxt[1] - words[i][2] >= WORD_GAP_BREAK_S or (nxt[2] - nxt[1]) / n >= STRETCHED_CHAR_S:
                breaks.add(i)
        return words, breaks

    def _transcribe_final(self, model, audio, start, prompt, vad: bool = True) -> list[dict]:
        audio = self._gain(audio)
        try:
            words, breaks = self._whisper_words(model, audio, start, PROMPT_PREFIX + prompt, vad)
            first = "".join(w[0] for w in words)
            if self._bad_text(first):
                # só repetiu o texto de contexto ou alucinou (áudio baixo): tenta sem o contexto
                log.info("transcrição descartada (%r); tentando sem o texto de contexto", first)
                words, breaks = self._whisper_words(model, audio, start, None, vad)
        except Exception:
            log.exception("falha na transcrição")
            return []
        text_raw = "".join(w[0] for w in words)
        log.info("transcrito [%.1f–%.1fs]: %s", start, start + len(audio) / SAMPLE_RATE, text_raw)
        if self._bad_text(text_raw):
            return []
        char_times = []
        break_chars = set()
        for wi, (w, a, b) in enumerate(words):
            for _ in w:
                char_times.append((a, b))
            if wi in breaks:
                break_chars.add(len(char_times) - 1)
        # remove espaços nas bordas mantendo o alinhamento
        lead = len(text_raw) - len(text_raw.lstrip())
        text = text_raw.strip()
        char_times = char_times[lead:lead + len(text)]
        break_chars = {c - lead for c in break_chars}
        tokens = japanese.analyze(text, char_times)
        # marca tokens que terminam num fim de segmento do Whisper
        pos = 0
        for t in tokens:
            pos += len(t.get("o", t["s"]))
            if pos - 1 in break_chars:
                t["_br"] = True
        # divide em frases (。！？) para facilitar a leitura e a tradução
        groups, cur = [], []
        for n, t in enumerate(tokens):
            cur.append(t)
            nxt = tokens[n + 1] if n + 1 < len(tokens) else None
            brk = t.pop("_br", False) and not (nxt and nxt.get("p") in japanese.PUNCT_POS)
            if t["s"] in SENTENCE_END or brk:
                # não divide no meio de uma frase ("そんな山奥で。" + "同窓会なんて…"): o Whisper
                # põe "。" e quebra segmentos em qualquer pausa; ？！ sempre encerram
                if (nxt is not None and t["s"] not in ("？", "！", "?", "!")
                        and japanese.looks_incomplete("".join(x["s"] for x in cur))):
                    if t["s"] in ("。", "."):        # "そんな山奥で。同窓会…" → "そんな山奥で、同窓会…"
                        t["s"] = t["k"] = t["r"] = "、" if t["s"] == "。" else ","
                    continue
                groups.append(cur)
                cur = []
        if cur:
            if groups and all(t.get("p") in japanese.PUNCT_POS for t in cur):
                groups[-1].extend(cur)
            else:
                groups.append(cur)
        out = []
        for g in groups:
            times = [(t["t0"], t["t1"]) for t in g if "t0" in t]
            if not times or all(t.get("p") in japanese.PUNCT_POS for t in g):
                continue        # frase vazia ("。" solto)
            out.append({
                "start": times[0][0],
                "end": times[-1][1],
                "text": "".join(t["s"] for t in g),
                "tokens": g,
                "translations": {},
            })
        return out

    # ------------------------------------------------------------------ tradução
    def _translate_loop(self):
        """Traduz frases confirmadas (em lote, por prioridade) e, quando ocioso, a frase provisória."""
        last_partial = None
        while True:
            try:
                first = self._tr_q.get(timeout=0.15)
            except queue.Empty:
                first = None
            if first is not None:
                items = [first]
                while not self._tr_q.empty():
                    items.append(self._tr_q.get_nowait())
                for lang in self.settings.live_translation_langs():
                    if not self.translator.is_available(lang):
                        continue
                    try:
                        t0 = time.monotonic()
                        by = self.translator.engine_id(lang)
                        outs = self.translator.translate_batch([seg["text"] for _, seg in items], lang,
                                                               context=_context_before(*items[0], lang, by))
                        log.info("traduzido %d frase(s) → %s (%s) em %.2fs", len(items), lang, by,
                                 time.monotonic() - t0)
                    except Exception:
                        log.exception("tradução")
                        continue
                    for (session, seg), out in zip(items, outs):
                        session.update_segment(seg["id"], {"translations": {lang: out}, "tr_by": {lang: by}})
                        self.segment_updated.emit(session.id, seg)
                continue
            # ocioso: tradução provisória da frase em andamento
            with self._partial_lock:
                slot = self._partial_slot
            if slot and slot[1] != last_partial:
                langs = [l for l in self.settings.live_translation_langs() if self.translator.is_available(l)]
                if langs:
                    session, text = slot
                    try:
                        out = self.translator.translate_batch([text], langs[0], quick=True)[0]
                        self.partial_translation.emit(session.id, text, langs[0], out)
                    except Exception:
                        log.exception("tradução provisória")
                last_partial = slot[1]

    def translate_segments(self, session: Session, jobs: list[tuple[str, list[dict]]]) -> bool:
        """Traduz sob demanda segmentos sem tradução: jobs = [(idioma, segmentos)]. É uma tarefa pesada
        (com o LLM, minutos): só começa se o app estiver livre, e pode ser cancelada (cancel_task)."""
        if not self._begin_task("translate", session.id):
            return False
        total = sum(len(segs) for _, segs in jobs)

        def run():
            done = 0
            try:
                for lang, segs in jobs:
                    for seg in segs:
                        if self._task_cancel.is_set():
                            return
                        done += 1
                        self.task_progress.emit(session.id, lang, done, total)
                        if not self.translator.needs_translation(seg, lang):
                            continue
                        by = self.translator.engine_id(lang)
                        ctx = _context_before(session, seg, lang, by)
                        tr = self.translator.translate(seg["text"], lang, context=ctx)
                        session.update_segment(seg["id"], {"translations": {lang: tr}, "tr_by": {lang: by}})
                        self.segment_updated.emit(session.id, seg)
            except Exception:
                log.exception("tradução da sessão")
            finally:
                self._end_task()
        threading.Thread(target=run, daemon=True).start()
        return True

    # ------------------------------------------------------------------ tarefas pesadas (uma por vez)
    # Ouvir, transcrever arquivo, reprocessar e traduzir uma sessão disputam o processador/GPU: só uma
    # roda por vez (a interface trava as outras ações enquanto isso).
    def _begin_task(self, kind: str, sid: str) -> bool:
        with self._task_lock:
            if self.busy:
                return False
            self._task, self._task_sid = kind, sid
            self._task_cancel.clear()
        self.task_changed.emit()
        return True

    def _end_task(self):
        with self._task_lock:
            self._task, self._task_sid = None, None
        self.task_changed.emit()

    @property
    def task(self) -> tuple[str, str] | None:
        """Tarefa pesada em andamento: (tipo, id da sessão); tipo = listen, file, reprocess ou translate."""
        if self._running and self._session is not None:
            return "listen", self._session.id
        if self._file_session is not None:
            return "file", self._file_session.id
        if self._task:
            return self._task, self._task_sid
        return None

    def cancel_task(self):
        """Cancela a tradução em andamento (a frase sendo traduzida termina antes)."""
        self._task_cancel.set()

    # ------------------------------------------------------------------ reprocessar
    def reprocess_session(self, session: Session):
        """Refaz a análise (palavras, kana, romaji) dos segmentos de uma sessão a partir do texto original
        do Whisper e apaga as traduções para que sejam refeitas com o tradutor atual. Usa os tempos já salvos."""
        if not self._begin_task("reprocess", session.id):
            return False

        def run():
            try:
                words = 0
                for seg in list(session.segments):
                    old = seg.get("tokens", [])
                    text = "".join(tk.get("o", tk["s"]) for tk in old) or seg.get("text", "")
                    char_times = []
                    for tk in old:
                        for _ in tk.get("o", tk["s"]):
                            char_times.append((tk.get("t0", seg["start"]), tk.get("t1", seg["end"])))
                    tokens = japanese.analyze(text, char_times if len(char_times) == len(text) else None)
                    new_text = "".join(tk["s"] for tk in tokens)
                    session.update_segment(seg["id"], {"tokens": tokens, "text": new_text, "translations": {}, "tr_by": {}},
                                           replace=True)
                    words += japanese.count_words(tokens)
                session.meta["words"] = words
                session.compact()
                session.rename(session.name)  # salva meta
                self.status.emit(t("Sessão reprocessada."))
            except Exception:
                log.exception("reprocessar")
                self.error.emit(t("Falha ao reprocessar a sessão (veja o log)."))
            self._end_task()
            self.reprocessed.emit(session.id)       # depois de liberar: em seguida vem a tradução
        threading.Thread(target=run, daemon=True).start()
        return True
