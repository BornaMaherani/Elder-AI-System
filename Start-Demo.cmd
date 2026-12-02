@echo off
setlocal
set "DEMO_PYTHON=%~dp0backend\.venv\Scripts\python.exe"
if not exist "%DEMO_PYTHON%" (
    echo Demo dependencies are missing. See docs\kan-31.md for the one-time setup.
    pause
    exit /b 1
)
"%DEMO_PYTHON%" "%~dp0scripts\start_demo.py" %*
set "DEMO_EXIT=%ERRORLEVEL%"
if not "%DEMO_EXIT%"=="0" pause
exit /b %DEMO_EXIT%
