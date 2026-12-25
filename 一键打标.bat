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
set "INDIR=%~dp0data\raw"
if not "%~1"=="" set "INDIR=%~1"
if not exist "%INDIR%" (
  echo [提示] 未找到输入目录：%INDIR%
  echo         请把图片放进 data\raw，或把图片文件夹拖到本 bat 图标上。
  pause
  exit /b 1
)
echo [提示] 正在打标：%INDIR%
"%PY%" "%~dp0tagger_filter.py" --input "%INDIR%" --device cpu --lang zh
if errorlevel 1 (
  echo [错误] 打标失败，未生成可用 CSV。
  exit /b 1
)
echo.
echo [提示] CSV 已保存到：%~dp0data\tagged\
echo [提示] 双击 "启动复核台.bat" 进行人工复核与导出。
pause
