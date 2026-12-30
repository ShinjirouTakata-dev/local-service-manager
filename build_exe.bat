@echo off
cd /d %~dp0

set "PYCMD="
py -3 --version >nul 2>&1 && set "PYCMD=py -3"
if not defined PYCMD (
  python --version >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD goto :no_python

%PYCMD% -m pip install --upgrade pyinstaller pystray Pillow
if errorlevel 1 goto :failed
%PYCMD% -m PyInstaller --onefile --windowed --name LocalServiceManager service_manager.py
if errorlevel 1 goto :failed
echo.
echo Built: dist\LocalServiceManager.exe
pause
exit /b 0

:failed
echo.
echo Build failed. Check the error above.
pause
exit /b 1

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
