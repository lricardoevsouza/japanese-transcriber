#!/usr/bin/env bash
# Japanese Transcriber — ponto central para preparar, rodar, diagnosticar e empacotar (macOS/Linux).
#
#   ./run.sh              prepara o ambiente se necessário e abre o app
#   ./run.sh setup        (re)instala dependências e recompila o ajudante de áudio
#   ./run.sh debug        abre o app com log detalhado no terminal
#   ./run.sh selftest     verifica se todos os componentes estão funcionando
#   ./run.sh log          acompanha o log do app em tempo real
#   ./run.sh build        gera o app (dist/Japanese Transcriber.app)
#   ./run.sh build zip    gera o app e também um .zip para distribuir
#   ./run.sh clean        apaga build/ e dist/
#   ./run.sh reset-env    apaga e recria o ambiente Python (.venv)
#
# Variáveis opcionais: PYTHON=/caminho/python3   JT_DATA_DIR=/outra/pasta/de/dados
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

VENV="$ROOT/.venv"
VPY="$VENV/bin/python"
STAMP="$VENV/.requirements.sha"
HELPER_SRC="$ROOT/native/macos/jt_audiocap.swift"
HELPER_BIN="$ROOT/native/macos/jt_audiocap"
OS="$(uname -s)"

info() { printf '\033[1;34m→\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m✔\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m✖\033[0m %s\n' "$*" >&2; exit 1; }

data_dir() {
  if [ -n "${JT_DATA_DIR:-}" ]; then echo "$JT_DATA_DIR"
  elif [ "$OS" = "Darwin" ]; then echo "$HOME/Library/Application Support/JapaneseTranscriber"
  else echo "${XDG_DATA_HOME:-$HOME/.local/share}/JapaneseTranscriber"; fi
}

# ------------------------------------------------------------------ regras do ambiente
find_python() {
  if [ -n "${PYTHON:-}" ]; then echo "$PYTHON"; return; fi
  for c in python3.13 python3.12 python3.14 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
      echo "$c"; return
    fi
  done
  die "Python 3.10+ não encontrado. Instale em https://www.python.org/downloads/ (ou: brew install python)."
}

req_hash() { shasum -a 256 requirements.txt | cut -d' ' -f1; }

ensure_venv() {
  if [ ! -x "$VPY" ]; then
    local py; py="$(find_python)"
    info "Criando ambiente Python com $py ($("$py" --version 2>&1))…"
    "$py" -m venv "$VENV"
  fi
  if [ ! -f "$STAMP" ] || [ "$(cat "$STAMP")" != "$(req_hash)" ]; then
    info "Instalando dependências (só na primeira vez ou quando requirements.txt muda)…"
    "$VPY" -m pip install -q --upgrade pip
    "$VPY" -m pip install -q -r requirements.txt
    req_hash > "$STAMP"
    ok "Dependências instaladas."
  fi
}

ensure_helper() {
  [ "$OS" = "Darwin" ] || return 0
  if [ ! -x "$HELPER_BIN" ] || [ "$HELPER_SRC" -nt "$HELPER_BIN" ]; then
    command -v swiftc >/dev/null 2>&1 || die "swiftc não encontrado. Instale as ferramentas: xcode-select --install"
    info "Compilando ajudante de captura do áudio do sistema…"
    swiftc -O -target "$(uname -m)-apple-macos13" -o "$HELPER_BIN" "$HELPER_SRC"
    ok "Ajudante compilado."
  fi
}

prepare() { ensure_venv; ensure_helper; }

# ------------------------------------------------------------------ assinatura (macOS)
# O macOS guarda a permissão de "Gravação de Tela e Áudio do Sistema" pela identidade do app.
# Com assinatura ad-hoc, essa identidade é o hash do executável e muda a cada build — a permissão
# antiga deixa de valer. Por isso assinamos com um certificado próprio e FIXO, criado uma única vez
# num chaveiro separado. Não é um certificado da Apple: serve só para builds locais.
SIGN_ID="Japanese Transcriber Local Signing"
SIGN_KC="$HOME/Library/Keychains/jtranscriber-signing.keychain-db"
SIGN_PASS_SERVICE="jtranscriber-signing"

# Executa comandos do "security" lendo-os da entrada padrão (modo -i), para que senhas
# não apareçam na linha de comando (visível a outros processos via "ps").
sec_stdin() { security -i >/dev/null; }

# Senha aleatória por máquina, guardada no Chaveiro de login (nunca no repositório).
signing_pass() {
  local p
  p="$(security find-generic-password -s "$SIGN_PASS_SERVICE" -a "$USER" -w 2>/dev/null || true)"
  if [ -z "$p" ]; then
    p="$(openssl rand -hex 24)"
    printf 'add-generic-password -s %s -a %s -w %s -U\n' "$SIGN_PASS_SERVICE" "$USER" "$p" | sec_stdin
  fi
  printf '%s' "$p"
}

ensure_signing_identity() {
  [ "$OS" = "Darwin" ] || return 0
  SIGN_KC_PASS="$(signing_pass)"
  if [ ! -f "$SIGN_KC" ]; then
    info "Criando certificado local de assinatura (uma única vez)…"
    local tmp; tmp="$(mktemp -d)"
    cat > "$tmp/cert.cnf" <<CNF
[req]
distinguished_name = dn
x509_extensions = ext
prompt = no
[dn]
CN = $SIGN_ID
[ext]
basicConstraints = critical,CA:false
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
CNF
    # senha descartável, aleatória, só para transportar a chave até o chaveiro
    local JT_P12_PASS; JT_P12_PASS="$(openssl rand -hex 16)"; export JT_P12_PASS
    (umask 077
     openssl req -x509 -newkey rsa:2048 -nodes -keyout "$tmp/key.pem" -out "$tmp/cert.pem" \
       -days 36500 -config "$tmp/cert.cnf" 2>/dev/null
     openssl pkcs12 -export -legacy -inkey "$tmp/key.pem" -in "$tmp/cert.pem" -out "$tmp/id.p12" \
       -passout env:JT_P12_PASS 2>/dev/null \
       || openssl pkcs12 -export -inkey "$tmp/key.pem" -in "$tmp/cert.pem" -out "$tmp/id.p12" \
            -passout env:JT_P12_PASS)
    printf '%s\n' \
      "create-keychain -p $SIGN_KC_PASS $SIGN_KC" \
      "set-keychain-settings -l -u -t 300 $SIGN_KC" \
      "unlock-keychain -p $SIGN_KC_PASS $SIGN_KC" \
      "import $tmp/id.p12 -k $SIGN_KC -P $JT_P12_PASS -T /usr/bin/codesign" \
      "set-key-partition-list -S apple-tool:,apple: -s -k $SIGN_KC_PASS $SIGN_KC" | sec_stdin
    rm -rf "$tmp"
    unset JT_P12_PASS
    ok "Certificado criado. Ele será reutilizado em todos os builds."
  fi
  printf 'unlock-keychain -p %s %s\n' "$SIGN_KC_PASS" "$SIGN_KC" | sec_stdin \
    || die "Não foi possível abrir o chaveiro de assinatura ($SIGN_KC). Apague-o e rode o build de novo (a permissão do macOS precisará ser dada mais uma vez)."
}

sign_app() {
  local app="$1"
  if [ -n "${CI:-}" ]; then   # no GitHub Actions não há certificado fixo: ad-hoc
    codesign --force --deep --sign - "$app"
    return
  fi
  ensure_signing_identity
  codesign --force --deep --keychain "$SIGN_KC" --sign "$SIGN_ID" "$app"
  security lock-keychain "$SIGN_KC"   # não deixa o chaveiro de assinatura aberto
  info "Assinado com o certificado local fixo (a permissão do macOS continua valendo após novos builds)."
}

# ------------------------------------------------------------------ comandos
cmd_run() {
  prepare
  if [ "$OS" = "Darwin" ]; then
    info "Se o áudio não for captado: Ajustes do Sistema → Privacidade e Segurança →"
    info "  Gravação de Tela e Áudio do Sistema → habilite o app onde roda este terminal (Terminal/VS Code) e reabra-o."
  fi
  info "Log: $(data_dir)/logs/app.log"
  exec "$VPY" run.py "$@"
}

cmd_debug() { JT_DEBUG=1 cmd_run "$@"; }

cmd_setup() {
  rm -f "$STAMP" "$HELPER_BIN"
  prepare
  ok "Ambiente pronto. Rode ./run.sh para abrir o app."
}

cmd_selftest() { prepare; "$VPY" run.py --selftest; }

cmd_log() {
  local f; f="$(data_dir)/logs/app.log"
  [ -f "$f" ] || die "Ainda não há log em $f — abra o app primeiro."
  tail -n 80 -f "$f"
}

cmd_build() {
  local want_zip="${1:-}"
  prepare
  "$VPY" -m pip install -q pyinstaller
  if [ "$OS" = "Darwin" ] && [ ! -f assets/icon.icns ]; then "$VPY" scripts/make_icons.py; fi
  if [ "$OS" != "Darwin" ] && [ ! -f assets/icon.png ]; then "$VPY" scripts/make_icons.py; fi
  info "Empacotando com PyInstaller…"
  rm -rf "dist/Japanese Transcriber.app" dist/JapaneseTranscriber dist/JapaneseTranscriber-*.zip dist/*.tar.gz
  "$VPY" -m PyInstaller --noconfirm --clean --log-level WARN jtranscriber.spec
  rm -rf build   # pasta de trabalho do PyInstaller
  if [ "$OS" = "Darwin" ]; then
    local app="dist/Japanese Transcriber.app"
    rm -rf dist/JapaneseTranscriber   # etapa intermediária; o .app já contém tudo
    sign_app "$app"
    "$app/Contents/MacOS/JapaneseTranscriber" --selftest | tail -1
    if [ "$want_zip" = "zip" ]; then
      (cd dist && ditto -c -k --keepParent "Japanese Transcriber.app" JapaneseTranscriber-macOS.zip)
      ok "Pronto: $app  +  dist/JapaneseTranscriber-macOS.zip"
    else
      ok "Pronto: $app   (para um .zip de distribuição: ./run.sh build zip)"
    fi
  else
    if [ "$want_zip" = "zip" ]; then
      (cd dist && tar czf JapaneseTranscriber-Linux.tar.gz JapaneseTranscriber)
    fi
    ok "Pronto: dist/JapaneseTranscriber/JapaneseTranscriber"
  fi
}

cmd_clean() { rm -rf build dist; ok "build/ e dist/ removidos."; }

cmd_reset_env() { rm -rf "$VENV"; prepare; ok "Ambiente recriado."; }

case "${1:-run}" in
  run)        shift || true; cmd_run "$@" ;;
  debug)      shift; cmd_debug "$@" ;;
  setup)      cmd_setup ;;
  selftest)   cmd_selftest ;;
  log)        cmd_log ;;
  build)      cmd_build "${2:-}" ;;
  clean)      cmd_clean ;;
  reset-env)  cmd_reset_env ;;
  -h|--help|help) sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//' ;;
  *) die "Comando desconhecido: $1 (use ./run.sh help)" ;;
esac
