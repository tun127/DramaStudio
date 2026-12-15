"""Windows launcher for this computer. Only starts missing local services."""
import os,sys,subprocess,shutil,webbrowser,time,threading
from pathlib import Path
import httpx
from main import app,ROOT
from engines import OLLAMA,COMFY
import uvicorn
def online(url):
    try: return httpx.get(url,timeout=1,trust_env=False).is_success
    except Exception: return False
def services():
    ollama=shutil.which('ollama') or Path(os.getenv('LOCALAPPDATA',''))/'Programs/Ollama/ollama.exe'
    if not online(OLLAMA+'/api/tags') and Path(ollama).is_file():
        env=os.environ.copy()
        env['OLLAMA_HOST']='127.0.0.1:11434'
        if Path('D:/Ollama/manifests').exists(): env['OLLAMA_MODELS']='D:/Ollama'
        subprocess.Popen([str(ollama),'serve'],env=env)
    if not online(COMFY+'/system_stats') and COMFY.endswith(':8188'):
        base=Path('D:/Comfy-Desktop/ComfyUI-Installs/ComfyUI/ComfyUI')
        python=base/'.venv/Scripts/python.exe'
        if python.exists():
            subprocess.Popen([str(python),str(base/'main.py'),'--base-directory',str(ROOT/'runtime/comfy'),
                '--models-directory','D:/Comfy-Desktop/ComfyUI-Shared/models','--reserve-vram','1.3',
                '--disable-all-custom-nodes','--disable-auto-launch','--port','8188'],
                env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
            os.environ['DRAMA_OWN_COMFY']='1'
def browser():
    for _ in range(45):
        if online('http://127.0.0.1:8765/api/projects'):
            webbrowser.open('http://127.0.0.1:8765')
            return
        time.sleep(.4)
if __name__=='__main__':
    if online('http://127.0.0.1:8765/api/projects'):
        browser()
    else:
        threading.Thread(target=services,daemon=True).start()
        threading.Thread(target=browser,daemon=True).start()
        uvicorn.run(app,host='127.0.0.1',port=8765)

