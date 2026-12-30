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
  echo トレイ常駐用の部品をインストールします...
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
echo  Python が見つかりませんでした。
echo ============================================================
echo  このソフトの exe 化 / 実行には Python 3.10 以上が必要です。
echo.
where winget >nul 2>&1
if errorlevel 1 goto :manual
echo  winget で Python 3.12 を自動インストールできます。
set /p ANSWER="今すぐインストールしますか？ [Y/n] "
if /i "%ANSWER%"=="n" goto :manual
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo  インストールが終わったら、この窓を閉じて
echo  もう一度この bat を実行してください。
echo  （PATH を読み直すため、窓の開き直しが必要です）
pause
exit /b 1

:manual
echo  手動で入れる場合:
echo    1. https://www.python.org/downloads/ を開く
echo    2. 最新の Python 3.x をダウンロードして実行
echo    3. 最初の画面で「Add python.exe to PATH」に必ずチェック
echo    4. インストール後、この bat をもう一度実行
echo.
echo  ※ Microsoft Store の python が開いてしまう場合は、
echo     設定 ^> アプリ ^> アプリ実行エイリアス で
echo     python.exe / python3.exe を OFF にしてください。
pause
exit /b 1
