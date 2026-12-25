@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
if not exist "%PY%" (
  echo [提示] 未找到便携 Python，请先双击 "安装依赖.bat"。
  pause
  exit /b 1
)
echo [提示] 将把归档目录中「需人工复核 / 打标不完全」的图片移回 data\raw
echo [提示] 已自动打标通过的归档图片不会被移动，磁盘图片仅移动、不删除。
echo.
"%PY%" "%~dp0rollback_to_raw.py" --apply --scope review --lang zh
echo.
pause
