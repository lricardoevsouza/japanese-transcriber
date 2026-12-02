@echo off
REM Gera dist\JapaneseTranscriber\JapaneseTranscriber.exe (e um .zip com "build_windows.bat zip").
REM Requer Python 3.10 a 3.12: algumas dependencias ainda nao tem pacotes prontos para 3.13+ no Windows.
setlocal EnableDelayedExpansion
cd /d "%~dp0\.."

if exist .venv goto :have_venv

set "PY="
REM 1) o "python" do PATH (no GitHub Actions e o configurado pelo workflow), se for 3.10-3.12
python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)" >nul 2>&1 && set "PY=python"
REM 2) o lancador "py" pedindo uma versao compativel
if not defined PY for %%v in (3.12 3.11 3.10) do (
  if not defined PY py -%%v -c "import sys" >nul 2>&1 && set "PY=py -%%v"
)
if not defined PY (
  echo Python 3.10, 3.11 ou 3.12 nao encontrado.
  echo Instale o Python 3.12 em https://www.python.org/downloads/ e rode de novo.
  exit /b 1
)
echo Criando ambiente com: !PY!
!PY! -m venv .venv || goto :error

:have_venv
call .venv\Scripts\activate.bat
python --version
python -m pip install --upgrade pip || goto :error
python -m pip install -r requirements.txt pyinstaller || goto :error

if not exist assets\icon.ico python scripts\make_icons.py

if exist dist\JapaneseTranscriber rmdir /s /q dist\JapaneseTranscriber
python -m PyInstaller --noconfirm --clean --log-level WARN jtranscriber.spec || goto :error

REM app de janela: "start /wait" espera terminar; o resultado fica em selftest.log
set "JT_DATA_DIR=%CD%\build\selftest-data"
start "" /wait dist\JapaneseTranscriber\JapaneseTranscriber.exe --selftest
set "RC=!ERRORLEVEL!"
type "%JT_DATA_DIR%\logs\selftest.log"
set "JT_DATA_DIR="
if exist build rmdir /s /q build
if not "!RC!"=="0" goto :error

if /i "%~1"=="zip" (
  powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\JapaneseTranscriber' -DestinationPath 'dist\JapaneseTranscriber-Windows.zip'" || goto :error
  echo Zip: dist\JapaneseTranscriber-Windows.zip
)
echo.
echo Pronto: dist\JapaneseTranscriber\JapaneseTranscriber.exe
goto :eof

:error
echo Falha no build.
exit /b 1
