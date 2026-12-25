@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0python\python.exe"
"%PY%" -c "import torch, torchvision, transformers, timm, PIL, huggingface_hub" >nul 2>&1
if errorlevel 1 (
  echo [INFO] Portable Python / dependencies missing - installing from official sources...
  call "%~dp0install_deps.bat" /auto
  if errorlevel 1 exit /b 1
)
echo [INFO] Starting review workbench (English UI), opening browser...
"%~dp0python\python.exe" "%~dp0review_gui.py" --port 8765 --lang en
pause
