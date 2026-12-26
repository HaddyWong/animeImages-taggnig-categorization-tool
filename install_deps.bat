@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived models\pixai-tagger-v1.0) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
set "PYDIR=%~dp0python"
set "PYPI=https://pypi.org/simple"
set "TORCH_INDEX=https://download.pytorch.org/whl/cpu"

echo ============================================================
echo  ComfyUI Tagger - Dependency Installer (Official Sources)
echo  PyPI       : %PYPI%
echo  PyTorch    : %TORCH_INDEX%
echo  Python.org : https://www.python.org/ftp/python/3.12.10/
echo  PyPA       : https://bootstrap.pypa.io/get-pip.py
echo ============================================================
echo.
echo [Tip] If downloads are slow or blocked, enable your proxy before running.
echo.

if not exist "%PY%" (
  echo [1/4] Portable Python not found - downloading official embeddable package...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile '%~dp0_pyembed.zip'" || goto :fail
  powershell -NoProfile -Command "Expand-Archive -LiteralPath '%~dp0_pyembed.zip' -DestinationPath '%PYDIR%' -Force" || goto :fail
  del /q "%~dp0_pyembed.zip" >nul 2>&1
) else (
  echo [1/4] Portable Python found: %PY%
)
if not exist "%PYDIR%\Lib\site-packages" mkdir "%PYDIR%\Lib\site-packages"
powershell -NoProfile -Command "Set-Content -LiteralPath '%PYDIR%\python312._pth' -Value @('python312.zip','.','Lib\site-packages','import site') -Encoding Ascii" || goto :fail

"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
  echo [2/4] Bootstrapping pip from PyPA official get-pip.py...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%~dp0_get-pip.py'" || goto :fail
  "%PY%" "%~dp0_get-pip.py" --index-url %PYPI% --disable-pip-version-check --no-warn-script-location || goto :fail
  del /q "%~dp0_get-pip.py" >nul 2>&1
) else (
  echo [2/4] pip already available.
)

echo [3/4] Installing PyTorch CPU wheels from %TORCH_INDEX% ...
"%PY%" -m pip install --disable-pip-version-check --no-warn-script-location --index-url %TORCH_INDEX% -r "%~dp0requirements_torch.txt" || goto :fail

echo [4/4] Installing remaining dependencies from %PYPI% ...
"%PY%" -m pip install --disable-pip-version-check --no-warn-script-location --index-url %PYPI% -r "%~dp0requirements.txt" || goto :fail

echo.
echo [CHECK] Verifying imports...
"%PY%" -c "import torch, torchvision, transformers, timm, PIL, pillow_heif, huggingface_hub; print('OK torch', torch.__version__, 'transformers', transformers.__version__, 'PIL', PIL.__version__)" || goto :fail

echo.
echo [CHECK] Detecting GPU and driver dependencies...
"%PY%" "%~dp0gpu_setup.py" --check --lang en
echo.
echo [DONE] Dependencies ready. Double-click "start_review.bat" or "tag_images.bat".
echo         For GPU acceleration, run "install_gpu_deps.bat" (downloads matching driver dependencies).
if /i not "%~1"=="/auto" pause
exit /b 0

:fail
echo.
echo [FAILED] Installation did not complete. Check your network / proxy and run again.
if /i not "%~1"=="/auto" pause
exit /b 1
