@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived models\pixai-tagger-v1.0) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
if not exist "%PY%" (
  echo [INFO] Portable Python not found; installing from official sources...
  call "%~dp0install_deps.bat" /auto /lang=en
  if errorlevel 1 exit /b 1
)
"%PY%" -c "import huggingface_hub" >nul 2>&1
if errorlevel 1 (
  echo [INFO] huggingface_hub missing; installing from official PyPI...
  "%PY%" -m pip install --index-url https://pypi.org/simple huggingface_hub==2.8.0
  if errorlevel 1 (
    echo [ERROR] Dependency install failed. Run install_deps.bat or check your network/proxy.
    pause
    exit /b 1
  )
)
echo [INFO] Downloading model weights pixai-labs/pixai-tagger-v1.0 (~1.9 GB) from Hugging Face...
echo [INFO] Slow or blocked network? Re-run with --mirror, or set HF_ENDPOINT beforehand.
"%PY%" "%~dp0download_models.py" --lang en %*
if errorlevel 1 (
  echo [ERROR] Model download failed. Check your network/proxy and retry.
) else (
  echo [INFO] Model weights ready. Double-click tag_images.bat or start_review.bat to begin.
)
pause
