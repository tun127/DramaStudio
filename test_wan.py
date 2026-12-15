"""Integration test. Uses a temporary database, local ComfyUI and a static 49-frame MP4."""
import tempfile,os,subprocess,hashlib
from unittest.mock import patch
from pathlib import Path
from io import BytesIO
tmp=tempfile.TemporaryDirectory()
os.environ['DRAMA_DATA']=tmp.name
import main as m,wan,download_wan
from fastapi.testclient import TestClient
c=TestClient(m.app)
def post(url,body):
    r=c.post('/api/'+url,json=body)
    assert r.is_success,r.text
    return r.json()
def check_download():
    root=Path(tmp.name)
    f=root/'stub'
    f.mkdir()
    (f/'test.part').write_bytes(b'abc')
    entry=('stub','test.safetensors',hashlib.sha256(b'abcdef').hexdigest())
    def response(req,timeout):
        assert req.get_header('Range')=='bytes=3-'
        r=BytesIO(b'def')
        r.status=206
        r.headers={'Content-Range':'bytes 3-5/6','Content-Length':'3'}
        return r
    with patch('urllib.request.urlopen',response):
        download_wan.fetch(root,entry)
        download_wan.fetch(root,entry)
        assert (f/entry[1]).read_bytes()==b'abcdef'
check_download()
file=c.post('/api/upload',content=(m.ROOT/'web/rain1.png').read_bytes()).json()
p=post('save',{'name':'test','shots':[dict(id='a',file=file,seed=123,prompt='Raindrops on a window.')]})
url='jobs/'+p['id']
def test(kind):
    b=dict(rev=p['rev'],ids=['a'],kind=kind)
    assert post(url,b)==1 and post(url,b)==0
    assert m.step()
    return c.get('/api/'+url).json()[0]
j=test('probe')
assert j['state']=='done',j
r=c.get('/media/'+j['result'])
assert r.status_code==200 and r.content[4:8]==b'ftyp'
print('probe',j['external'],len(r.content))
subprocess.run([m.VIDEO,'-c',"import av,sys;c=av.open(sys.argv[1]);v=c.streams.video[0];n=sum(1 for f in c.decode(video=0));print(v.codec.name,v.width,v.height,n,v.average_rate);assert (n,v.width,v.height,v.average_rate)==(49,432,768,24)",str(m.MEDIA/j['result'])],check=True)
graph=wan.workflow('input.png','rain',123,'test')
assert graph['55']['inputs']['start_image']==['56',0]
if wan.missing():
    j=test('wan')
    assert j['state']=='failed' and not j['external'] and '缺少权重' in j['error'],j
    print('Missing weights correctly blocked')
print('PASS')

