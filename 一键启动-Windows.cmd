@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
if not exist ".\install.cmd" goto missing
call ".\install.cmd" --offline --preload %*
set "rc=%errorlevel%"
goto finish
:missing
echo Please put this launcher next to install.cmd in the extracted GPU-Exam-Inkling folder.
set "rc=1"
:finish
popd
if not "%rc%"=="0" (
    echo First use: run install.cmd with Internet access to prepare the models.
    if not defined GPU_EXAM_BATCH if not defined CI pause
)
exit /b %rc%
