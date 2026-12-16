import tempfile,os,sys,json,subprocess
from pathlib import Path
tmp=tempfile.TemporaryDirectory()
os.environ['DRAMA_DATA']=tmp.name
import main as m
from fastapi.testclient import TestClient
c=TestClient(m.app)
def post(url,data):
    r=c.post('/api/'+url,json=data)
    assert r.is_success,r.text
    return r.json()
def get(url): return c.get('/api/'+url).json()
shots=[]
for n in range(3):
    f=c.post('/api/upload',content=Path(f'web/rain{n}.png').read_bytes()).json()
    shots.append(dict(id=str(n),duration=2,line='雨夜来信',file=f,scene='公寓',cast=[],view='特写',prompt='深蓝色雨夜，窗户，桌上一封信，电影静物摄影',seed=777))
p=post('save',dict(name='测试',style='电影',text='故事',people=[],places=[],shots=shots,model='qwen2.5'))
key=p['id']
assert get('projects/'+key)==p
p=post('save',p)
assert c.post('/api/save',json={**p,'rev':1}).status_code==409
url='jobs/'+key
def submit(kind): return post(url,dict(kind=kind,rev=p['rev'],ids=['0']))
assert submit('video')==1 and submit('video')==0
j=get(url)[0]
post('change/'+j['id'],{'action':'cancel'})
assert not m.step()
post('change/'+j['id'],{'action':'retry'})
assert m.step()
video=get(url)[0]
assert video['state']=='done',video
assert video['report']['frames']==144 and video['report']['seconds']==6 and not video['report']['audio']
assert [ch['start'] for ch in video['report']['chapters']]==[0,2,4]
out=m.MEDIA/video['result']
subprocess.run([m.VIDEO,'-c',"import av,sys;c=av.open(sys.argv[1]);v=c.streams.video[0];print(v.codec.name,v.width,v.height,v.frames);assert v.frames==144 and v.width==720 and v.height==1280",str(out)],check=True)
if '--gpu' in sys.argv:
    assert submit('image')
    m.step()
    j=get(url)[0]
    assert j['state']=='done',j
    print('GPU OK',j['external'])
assert submit('script')
m.ai.call=lambda *a,**kw:{'message':{'content':json.dumps(dict(script='第一场',people=[],places=[dict(name='公寓',look='暖灯')],shots=[dict(shots[0],prompt=str(i)) for i in range(4)]))}}
m.step()
assert get(url)[0]['state']=='done',get(url)[0]
print('PASS storage, conflict, queue, cancel/retry, H264, simulated Ollama')

