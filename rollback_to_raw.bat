@echo off
chcp 65001 >nul
cd /d "%~dp0"
for %%D in (data\raw data\tagged data\review data\thumbs data\archived) do if not exist "%%D" mkdir "%%D"
set "PY=%~dp0python\python.exe"
if not exist "%PY%" (
  echo [INFO] Portable Python not found - run "install_deps.bat" first.
  pause
  exit /b 1
)
echo [INFO] Moving archived images that need manual tagging back to data\raw
echo [INFO] Auto-accepted images stay archived. Files are moved, never deleted.
echo.
"%PY%" "%~dp0rollback_to_raw.py" --apply --scope review --lang en
echo.
pause
