@echo off
setlocal
cd /d "%~dp0" || exit /b 2
if not exist "run.cmd" if exist "..\run.cmd" cd /d ".."
if not exist "run.cmd" (
  echo Please run install_ocr.py first in the downloaded repository.
  pause
  exit /b 2
)
if not exist "temp" mkdir "temp"
set "TEMP=%CD%\temp"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
call ".\run.cmd" "CUDA-OCR\ocr_app.py" --ctx 8192
exit /b %ERRORLEVEL%
