@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0python\python.exe"
if not exist "%PY%" (
  echo [提示] 便携 Python 缺失，正在从官方渠道自动安装...
  call "%~dp0安装依赖.bat" /auto /lang=zh
  if errorlevel 1 exit /b 1
)
echo [提示] 检测当前电脑显卡与驱动依赖...
"%PY%" "%~dp0gpu_setup.py" --check --lang zh
set "OPT="
if /i "%~1"=="--install-driver" set "OPT=--install-driver"
"%PY%" "%~dp0gpu_setup.py" --install %OPT% --lang zh
if errorlevel 1 (
  echo [错误] GPU 依赖安装失败，请检查网络/代理或显卡驱动版本。
) else (
  echo [完成] 可在复核台顶部选择「GPU 模式」或「CPU 模式」。
)
pause
