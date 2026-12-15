@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
set "PY=D:\CondaEnvs\edu_agent\python.exe"
if exist ".venv\Scripts\python.exe" set "PY=%CD%\.venv\Scripts\python.exe"
if not exist "%PY%" set PY=python
"%PY%" launch.py
pause
