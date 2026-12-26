@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived models\pixai-tagger-v1.0) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
set "PYDIR=%~dp0python"
set "PYPI=https://pypi.org/simple"
set "TORCH_INDEX=https://download.pytorch.org/whl/cpu"

echo ============================================================
echo  ComfyUI Tagger - 依赖安装器（全部官方渠道）
echo  PyPI       : %PYPI%
echo  PyTorch    : %TORCH_INDEX%
echo  Python.org : https://www.python.org/ftp/python/3.12.10/
echo  PyPA       : https://bootstrap.pypa.io/get-pip.py
echo ============================================================
echo.
echo [提示] 若下载缓慢或被阻断，请先开启代理再运行。
echo.

if not exist "%PY%" (
  echo [1/4] 未找到便携 Python，正在从 python.org 下载官方嵌入式包...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip' -OutFile '%~dp0_pyembed.zip'" || goto :fail
  powershell -NoProfile -Command "Expand-Archive -LiteralPath '%~dp0_pyembed.zip' -DestinationPath '%PYDIR%' -Force" || goto :fail
  del /q "%~dp0_pyembed.zip" >nul 2>&1
) else (
  echo [1/4] 已找到便携 Python：%PY%
)
if not exist "%PYDIR%\Lib\site-packages" mkdir "%PYDIR%\Lib\site-packages"
powershell -NoProfile -Command "Set-Content -LiteralPath '%PYDIR%\python312._pth' -Value @('python312.zip','.','Lib\site-packages','import site') -Encoding Ascii" || goto :fail

"%PY%" -m pip --version >nul 2>&1
if errorlevel 1 (
  echo [2/4] pip 不可用，正在从 PyPA 官方 get-pip.py 引导安装...
  powershell -NoProfile -Command "Invoke-WebRequest -Uri 'https://bootstrap.pypa.io/get-pip.py' -OutFile '%~dp0_get-pip.py'" || goto :fail
  "%PY%" "%~dp0_get-pip.py" --index-url %PYPI% --disable-pip-version-check --no-warn-script-location || goto :fail
  del /q "%~dp0_get-pip.py" >nul 2>&1
) else (
  echo [2/4] pip 已就绪。
)

echo [3/4] 正在从 %TORCH_INDEX% 安装 CPU 版 PyTorch...
"%PY%" -m pip install --disable-pip-version-check --no-warn-script-location --index-url %TORCH_INDEX% -r "%~dp0requirements_torch.txt" || goto :fail

echo [4/4] 正在从 %PYPI% 安装其余依赖...
"%PY%" -m pip install --disable-pip-version-check --no-warn-script-location --index-url %PYPI% -r "%~dp0requirements.txt" || goto :fail

echo.
echo [检查] 验证依赖导入...
"%PY%" -c "import torch, torchvision, transformers, timm, PIL, pillow_heif, huggingface_hub; print('OK torch', torch.__version__, 'transformers', transformers.__version__, 'PIL', PIL.__version__)" || goto :fail

echo.
echo [检查] 检测本机显卡与 GPU 驱动依赖...
"%PY%" "%~dp0gpu_setup.py" --check --lang zh
echo.
echo [完成] 依赖已就绪，双击 "启动复核台.bat" 或 "一键打标.bat" 即可使用。
echo         如需 GPU 加速，双击 "安装GPU依赖.bat"（会自动下载对应驱动依赖）。
if /i not "%~1"=="/auto" pause
exit /b 0

:fail
echo.
echo [失败] 安装未完成，请检查网络或代理后重试。
if /i not "%~1"=="/auto" pause
exit /b 1
