"""Smoke and regression suites. Never invokes GPU work or reads the project database."""
import argparse,os,shutil,subprocess,sys,tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
CORE="assets batch comic controls draft long_story recovery versions backup preflight library".split()
RENDER="motion score subtitles voice".split()
FRONT="adopt estimate review".split()

def run(core):
    env=dict(os.environ,PYTHONUTF8='1')
    with tempfile.TemporaryDirectory() as data:
        env['DRAMA_DATA']=data
        suites=[(sys.executable,'test_'+case+'.py') for case in CORE]
        if not core:
            default=Path(r'D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\standalone-env\python.exe')
            video=env.get('VIDEO_PY') or (str(default) if default.is_file() else sys.executable)
            suites.append((sys.executable,'test_studio.py'))
            suites.extend((video,'test_'+case+'.py') for case in RENDER)
            suites.extend((shutil.which('node') or 'node','test_'+case+'.cjs') for case in FRONT)
        failed=[]
        for exe,script in suites:
            print('Running',script,flush=True)
            try:
                proc=subprocess.run([exe,script],cwd=ROOT,env=env,timeout=180)
                if proc.returncode: failed.append(script)
            except (OSError,subprocess.TimeoutExpired) as exc:
                print(exc)
                failed.append(script)
        print(len(suites)-len(failed),'/',len(suites),'suites passed')
        if failed:
            print('Failed:',', '.join(failed))
            return 1
        return 0

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core',action='store_true',help='Skip Windows render and JavaScript tests')
    sys.exit(run(parser.parse_args().core))
