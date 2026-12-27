@echo off
setlocal
chcp 65001 >nul
set "APP=%~1"
if not defined APP set "APP=%~dp0.."
if not exist "%APP%\run.cmd" goto :missing
if not exist "%APP%\tools\selfcheck.py" goto :missing
if not exist "%APP%\bench\run.py" goto :missing
if not exist "%~dp0开始稳定性测试.cmd" goto :missing
if not exist "%~dp0stability.py" goto :missing
for %%I in ("%APP%") do set "APP=%%~fI"
echo 程序目录 "%APP%"
echo [1/2] 快速检查，每档五题。请保持插电，不要关闭窗口。
call "%~dp0开始稳定性测试.cmd" quick "%APP%"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
echo [2/2] 考纲 C 卷，4K 和 8K 各五十题。会重新自检，请等待完成。
call "%~dp0开始稳定性测试.cmd" full "%APP%"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" goto :failed
echo 两轮执行完成。请查看本次的两份报告，分别核对实际窗口、完整输出、资源和得分。
goto :done
:missing
echo 找不到程序或测试工具。请传入含 run.cmd 的安装目录，或把整个 GPUExam-Check 文件夹放进安装目录。
set "RC=2"
goto :exit
:failed
echo 本次测试未完整通过，保留已完成的记录。请查看上方错误，不要自动重跑。
:done
echo 报告目录 "%APP%\temp" ，文件名以 stability_ 开头。
:exit
if "%~1"=="" pause
exit /b %RC%
