@echo off
cd /d "%~dp0"
set "C=D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI"
set PYTHONDONTWRITEBYTECODE=1
"%C%\.venv\Scripts\python.exe" "%C%\main.py" --base-directory "%CD%\runtime\comfy" --models-directory "D:\Comfy-Desktop\ComfyUI-Shared\models" --reserve-vram 1.3 --disable-all-custom-nodes --disable-auto-launch --port 8188
pause
