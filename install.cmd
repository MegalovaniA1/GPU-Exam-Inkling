@echo off
setlocal DisableDelayedExpansion
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0install.ps1" %*
set "rc=%ERRORLEVEL%"
if not "%rc%"=="0" if "%~1"=="" if not defined CI if not defined GPU_EXAM_BATCH pause
exit /b %rc%
