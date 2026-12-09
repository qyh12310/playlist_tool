@echo off
setlocal
cd /d "%~dp0"
title HiFi 播放列表工具

where python >nul 2>nul
if errorlevel 1 goto TRY_PY
set "PY=python"
goto RUN

:TRY_PY
where py >nul 2>nul
if errorlevel 1 goto NOPY
set "PY=py -3"
goto RUN

:NOPY
echo.
echo   没有找到 Python。请安装 Python 3，安装时勾选 Add python.exe to PATH。
echo.
pause
exit /b 1

:RUN
%PY% playlist_tool.py
if errorlevel 1 (
  echo.
  echo   [启动失败] 最常见原因是 8765 端口已被占用，也就是已经开过一次了。
  echo   那就直接打开浏览器访问 http://127.0.0.1:8765 即可。
  echo.
  pause
)
