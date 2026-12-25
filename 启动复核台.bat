@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived models\pixai-tagger-v1.0) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
"%PY%" -c "import torch, torchvision, transformers, timm, PIL, pillow_heif, huggingface_hub" >nul 2>&1
if errorlevel 1 (
  echo [提示] 便携 Python 或依赖缺失，正在从官方渠道自动安装...
  call "%~dp0安装依赖.bat" /auto /lang=zh
  if errorlevel 1 exit /b 1
)
echo [提示] 正在启动复核台（中文界面），浏览器将自动打开...
"%~dp0python\python.exe" "%~dp0review_gui.py" --port 8765 --lang zh
pause
