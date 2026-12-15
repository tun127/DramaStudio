"""Download only official Comfy-Org files, resume partial transfers and verify SHA256."""
import argparse,hashlib,shutil,sys,os,urllib.request,time
from pathlib import Path
from wan import WEIGHTS
DEFAULT=Path(r'D:\Comfy-Desktop\ComfyUI-Shared\models')
def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def fetch(root,entry,base='https://huggingface.co/Comfy-Org/Wan-2.2/resolve/main/split_files'):
    folder,name,expected=entry
    target=root/folder/name
    part=target.with_suffix('.part')
    if target.exists():
        if digest(target)==expected:
            print('Verified:',name)
            return
        raise ValueError('Existing file has a different checksum. Preserved: '+str(target))
    offset=part.stat().st_size if part.exists() else 0
    if offset and digest(part)==expected:
        part.rename(target)
        return
    req=urllib.request.Request(f'{base}/{folder}/{name}',headers={'Range':f'bytes={offset}-'} if offset else {})
    print('Requesting',name,'from byte',offset,flush=True)
    with urllib.request.urlopen(req,timeout=60) as response:
        if offset and (response.status!=206 or not response.headers.get('Content-Range','').startswith(f'bytes {offset}-')):
            raise RuntimeError('Server did not resume. Partial file preserved: '+str(part))
        target.parent.mkdir(parents=True,exist_ok=True)
        if shutil.disk_usage(root).free < int(response.headers.get('Content-Length',0))+2*1024**3:
            raise OSError('Insufficient space')
        last=time.monotonic()
        with part.open('ab') as f:
            while chunk:=response.read(4*1024**2):
                f.write(chunk)
                if time.monotonic()-last>3:
                    print(name,round(f.tell()/1024**3,2),'GiB',flush=True)
                    last=time.monotonic()
    if digest(part)!=expected:
        raise ValueError('SHA256 mismatch. Partial file preserved: '+str(part))
    part.rename(target)
    print('Verified:',name)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=DEFAULT)
    args=parser.parse_args()
    failed=0
    for entry in WEIGHTS:
        try: fetch(args.root,entry)
        except Exception as e:
            print(type(e).__name__,str(e)[:200])
            failed+=1
    sys.exit(int(failed>0))

