@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived models\pixai-tagger-v1.0) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
"%PY%" -c "import torch, torchvision, transformers, timm, PIL, pillow_heif, huggingface_hub" >nul 2>&1
if errorlevel 1 (
  echo [INFO] Portable Python / dependencies missing - installing from official sources...
  call "%~dp0install_deps.bat" /auto
  if errorlevel 1 exit /b 1
)
set "INDIR=%~dp0data\raw"
if not "%~1"=="" set "INDIR=%~1"
if not exist "%INDIR%" (
  echo [INFO] Input folder not found: %INDIR%
  echo         Put images into data\raw, or drag a folder onto this .bat file.
  pause
  exit /b 1
)
echo [INFO] Tagging folder: %INDIR%
"%PY%" "%~dp0tagger_filter.py" --input "%INDIR%" --device cpu --lang en
if errorlevel 1 (
  echo [ERROR] Tagging failed; no usable CSV was produced.
  exit /b 1
)
echo.
echo [INFO] CSV saved under: %~dp0data\tagged\
echo [INFO] Double-click "start_review.bat" to review and export.
pause
