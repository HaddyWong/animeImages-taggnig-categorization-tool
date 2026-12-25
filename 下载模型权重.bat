@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived models\pixai-tagger-v1.0) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
if not exist "%PY%" (
  echo [提示] 便携 Python 缺失，正在从官方渠道自动安装...
  call "%~dp0安装依赖.bat" /auto /lang=zh
  if errorlevel 1 exit /b 1
)
"%PY%" -c "import huggingface_hub" >nul 2>&1
if errorlevel 1 (
  echo [提示] 缺少 huggingface_hub，正在从官方 PyPI 补装...
  "%PY%" -m pip install --index-url https://pypi.org/simple huggingface_hub==2.8.0
  if errorlevel 1 (
    echo [错误] 依赖安装失败，请先运行 安装依赖.bat，或检查网络/代理。
    pause
    exit /b 1
  )
)
echo [提示] 正在从官方 Hugging Face 拉取模型权重 pixai-labs/pixai-tagger-v1.0（约 1.9 GB）...
echo [提示] 网络慢或被阻断可加 --mirror 参数重跑，或提前设置 HF_ENDPOINT 环境变量。
"%PY%" "%~dp0download_models.py" --lang zh %*
if errorlevel 1 (
  echo [错误] 模型权重下载失败，请检查网络/代理后重试。
) else (
  echo [提示] 模型权重已就绪，双击 "一键打标.bat" 或 "启动复核台.bat" 即可使用。
)
pause
