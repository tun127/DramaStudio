@echo off
setlocal
set "PYTHONUTF8=1"
set "ROOT=D:\DramaStudio"
if not exist "%ROOT%\download_wan.py" (
  echo Missing D:\DramaStudio\download_wan.py. Restore the complete project.
  pause
  exit /b 2
)
pushd "%ROOT%" || exit /b 2
set "PY=D:\CondaEnvs\edu_agent\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Missing Python environment. Check D:\CondaEnvs\edu_agent.
  popd
  pause
  exit /b 2
)
if /I "%~1"=="--check" (
  "%PY%" -c "import download_wan as d; print(d.__file__, d.DEFAULT, len(d.WEIGHTS))"
  goto checkend
)
"%PY%" -u "%ROOT%\download_wan.py"
set "RC=%ERRORLEVEL%"
if "%RC%"=="0" (echo All weights verified.) else (echo Download incomplete. Check errors above and retry to resume.)
popd
pause
exit /b %RC%
:checkend
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
