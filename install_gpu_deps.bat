@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0python\python.exe"
if not exist "%PY%" (
  echo [INFO] Portable Python missing; running dependency installer first...
  call "%~dp0install_deps.bat" /auto /lang=en
  if errorlevel 1 exit /b 1
)
echo [INFO] Detecting GPU and driver dependencies...
"%PY%" "%~dp0gpu_setup.py" --check --lang en
set "OPT="
if /i "%~1"=="--install-driver" set "OPT=--install-driver"
"%PY%" "%~dp0gpu_setup.py" --install %OPT% --lang en
if errorlevel 1 (
  echo [ERROR] GPU dependency installation failed. Check network / proxy and driver version.
) else (
  echo [DONE] Select 'GPU mode' or 'CPU mode' in the workbench header.
)
pause
