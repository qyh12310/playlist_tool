@echo off
setlocal
cd /d "%~dp0"
title 打包 exe

set "PY=C://Users//qiyuhao//AppData//Local//Programs//Python//Python313//python.exe"
if not exist "%PY%" set "PY=python"

"%PY%" -m PyInstaller --onefile --console --noconfirm --clean --name "HiFi播放列表工具" playlist_tool.py
if errorlevel 1 goto FAIL

echo.
echo   OK  ->  dist\HiFi播放列表工具.exe
echo   如果之前有 cache 目录，想让它开箱带索引，把 cache 一起复制到 dist\ 下。
echo.
pause
exit /b 0

:FAIL
echo.
echo   打包失败，看上面的报错。常见原因：PyInstaller 没装（pip install pyinstaller）。
pause
exit /b 1
