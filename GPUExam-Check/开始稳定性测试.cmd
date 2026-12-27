@echo off
setlocal
chcp 65001 >nul
set "GPU_EXAM_BATCH=1"
set "ROOT=%~dp0.."
if exist "%~dp0run.cmd" set "ROOT=%~dp0."
if not "%~2"=="" set "ROOT=%~2"
if not exist "%ROOT%\tools\selfcheck.py" (
  echo 请把整个 GPUExam-Check 文件夹放在有 run.cmd 的 GPUExam 目录中，再双击本文件。
  pause
  exit /b 2
)
cd /d "%ROOT%" || exit /b 2
if not exist "temp" mkdir "temp"
set "TEMP=%CD%\temp"
set "TMP=%TEMP%"
set "TMPDIR=%TEMP%"
set "MODE=%~1"
if not defined MODE set "MODE=choose"
call ".\run.cmd" "%~dp0stability.py" --root . --mode "%MODE%"
set "RC=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %RC%
