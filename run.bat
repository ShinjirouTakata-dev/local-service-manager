@echo off
cd /d %~dp0

set "PYCMD="
py -3 --version >nul 2>&1 && set "PYCMD=py -3"
if not defined PYCMD (
  python --version >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD goto :no_python

%PYCMD% -c "import pystray, PIL" >nul 2>&1
if errorlevel 1 (
  echo Installing tray components...
  %PYCMD% -m pip install pystray Pillow
)
for /f "delims=" %%P in ('%PYCMD% -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set "PYW=%%P"
if exist "%PYW%" (
  start "" "%PYW%" service_manager.py
) else (
  start "" %PYCMD% service_manager.py
)
exit /b 0

:no_python
echo ============================================================
echo  Python was not found.
echo ============================================================
echo  This tool needs Python 3.10 or later to build/run.
echo.
where winget >nul 2>&1
if errorlevel 1 goto :manual
echo  Python 3.12 can be installed automatically via winget.
set /p ANSWER="Install now? [Y/n] "
if /i "%ANSWER%"=="n" goto :manual
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo  When the install finishes, CLOSE this window and
echo  run this bat file again.
echo  (A new window is needed to reload PATH.)
pause
exit /b 1

:manual
echo  Manual install:
echo    1. Open https://www.python.org/downloads/
echo    2. Download and run the latest Python 3.x installer
echo    3. Check "Add python.exe to PATH" on the first screen
echo    4. Run this bat file again
echo.
echo  If the Microsoft Store opens instead, turn OFF
echo  python.exe / python3.exe in Settings - Apps -
echo  Advanced app settings - App execution aliases.
pause
exit /b 1
