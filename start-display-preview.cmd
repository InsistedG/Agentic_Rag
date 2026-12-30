@echo off
setlocal
py -3.12 -I -B -X utf8 "%~dp0knowledge\test\query\preview_launcher.py" --live-display %*
if errorlevel 1 (
    if "%~1"=="" pause
    exit /b 1
)
exit /b 0
