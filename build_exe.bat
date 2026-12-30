@echo off
cd /d %~dp0
python -m pip install --upgrade pyinstaller pystray Pillow
python -m PyInstaller --onefile --windowed --name LocalServiceManager service_manager.py
echo.
echo Built: dist\LocalServiceManager.exe
pause
