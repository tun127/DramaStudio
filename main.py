from pathlib import Path
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import FileResponse,StreamingResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager,contextmanager
from uuid import uuid4
from PIL import Image,ImageOps
from io import BytesIO
import engines as ai
import wan,comic,versions,library_backup
import sqlite3,json,os,threading,time,subprocess,sys,re

ROOT=Path(__file__).resolve().parent
DATA=Path(os.getenv('DRAMA_DATA',ROOT/'data')).resolve()
MEDIA=DATA/'media'
MEDIA.mkdir(parents=True,exist_ok=True)
DEFAULT_VIDEO=Path(r'D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\standalone-env\python.exe')
VIDEO=os.getenv('VIDEO_PY') or (str(DEFAULT_VIDEO) if DEFAULT_VIDEO.is_file() else sys.executable)
def uid(): return uuid4().hex
def dump(x): return json.dumps(x,ensure_ascii=False)

@contextmanager
def db():
    c=sqlite3.connect(DATA/'studio.sqlite',timeout=10)
    c.row_factory=sqlite3.Row
    try:
        with c:
            c.execute('BEGIN IMMEDIATE')
            yield c
    finally: c.close()

with db() as c:
    c.executescript(versions.SCHEMA)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS export_reports(job TEXT PRIMARY KEY,report TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS job_times(job TEXT PRIMARY KEY,started INTEGER,finished INTEGER);
    CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,rev INTEGER,body TEXT,updated REAL);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,project TEXT,shot TEXT,kind TEXT,
        state TEXT,args TEXT,external TEXT DEFAULT '',result TEXT DEFAULT '',error TEXT DEFAULT '');
    CREATE INDEX IF NOT EXISTS jobs_project ON jobs(project);
    CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state);
    CREATE TRIGGER IF NOT EXISTS jobs_timer_start AFTER UPDATE OF state ON jobs
    WHEN NEW.state='running' AND OLD.state!='running'
    BEGIN
        INSERT OR REPLACE INTO job_times(job,started,finished) VALUES(NEW.id,unixepoch(),NULL);
    END;
    CREATE TRIGGER IF NOT EXISTS jobs_timer_stop AFTER UPDATE OF state ON jobs
    WHEN OLD.state='running' AND NEW.state IN ('done','failed')
    BEGIN
        UPDATE job_times SET finished=unixepoch() WHERE job=NEW.id;
    END;
    """)

def image(data,key):
    with Image.open(BytesIO(data)) as im:
        if im.width*im.height>25000000: raise ValueError('图片过大')
        ImageOps.exif_transpose(im).convert('RGB').save(MEDIA/(key+'.png'))
    return key+'.png'

def mix_settings(p):
    music=p.get('music','off')
    level=p.get('musicLevel',28)
    if music not in ('off','tide','dusk','drift') or type(level) is not int or not 0<=level<=100:
        raise HTTPException(400,'配乐或音量无效')
    return dict(music=music,musicLevel=level,fitMotion=p.get("fitMotion") is True,burnCaptions=p.get("burnCaptions") is not False)

def execute(j):
    args=json.loads(j['args'])
    key=j['id']
    if j['kind'] in ('wan','probe'):
        if args.get('batch') and not (MEDIA/args['file']).is_file():
            raise RuntimeError('前置关键帧未完成，请检查出图任务后重新生成整集')
        def record_clip(ext):
            with db() as c: c.execute('update jobs set external=? where id=?',(ext,key))
        return wan.execute(args,key,j['external'],record_clip,MEDIA,j['kind']=='probe')
    if j['kind']=='comic': return comic.storyboard(args)
    if j['kind']=='script':
        return ai.write_script(args)
    if j['kind']=='image':
        def record(ext):
            with db() as c: c.execute('update jobs set external=? where id=?',(ext,key))
        return image(ai.draw(args,key,j['external'],record),key)
    pan=isinstance(args,dict) and args.get("pan")
    mix=mix_settings(args) if isinstance(args,dict) else mix_settings({})
    voice=isinstance(args,dict) and args.get("voice")
    if isinstance(args,dict):
        args=args['shots']
        with db() as c:
            for i,s in enumerate(args,1):
                if not (MEDIA/s['file']).is_file():
                    raise RuntimeError(f'镜头 {i} 缺图，请补齐后重新生成整集')
                try: validate_shot(c,j['project'],s)
                except HTTPException as exc:
                    raise RuntimeError(f'镜头 {i} 片段未完成，请检查任务后重新生成整集') from exc
    out=key+'.mp4'
    p=subprocess.run([VIDEO,str(ROOT/'render.py'),str(MEDIA),out,'--music',mix['music'],'--level',str(mix['musicLevel'])]+(['--fit-motion'] if mix['fitMotion'] else [])+([] if mix['burnCaptions'] else ['--clean'])+(["--voice"] if voice else [])+(['--pan'] if pan else []),input=dump(args).encode(),
                     capture_output=True,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[-550:])
    report=json.loads(p.stdout)
    with db() as c:
        c.execute('insert or replace into export_reports values(?,?)',(key,dump(report)))
    return out

# Serialize backup creation with task pickup without holding SQLite during file I/O.
picking=threading.Lock()

def step():
    with picking,db() as c:
        j=c.execute("select * from jobs where state='queued' order by rowid limit 1").fetchone()
        if not j: return False
        c.execute("update jobs set state='running' where id=?",(j['id'],))
    try:
        output=execute(j)
        if j['kind']=='comic':
            with db() as c:
                args=json.loads(j['args'])
                child=uid()
                project=dict(output,name=args['name'],text=args['text'],model=args['model'],
                             voice=True,comicMode=args['mode'],id=child,**mix_settings(args))
                c.execute('insert into projects values(?,1,?,?)',(child,dump(project),time.time()))
                review=args.get('review',False)
                if not review: queue_batch(c,project,args['mode'])
                c.execute("update jobs set state='done',result=?,error='' where id=?",
                          (dump(dict(project=child,name=project['name'],review=review)),j['id']))
            return True
        result=dump(output)
        state,error='done',''
    except ai.LostPrompt as e:
        with db() as c:
            c.execute("update jobs set state='failed',external='',error=? where id=?",(str(e),j['id']))
        return True
    except Exception as e:
        state,error,result='failed',str(e)[:600],''
    with db() as c:
        c.execute('update jobs set state=?,error=?,result=? where id=?',(state,error,result,j['id']))
    return True

def worker(stop):
    while not stop.is_set():
        if not step(): stop.wait(.6)

@asynccontextmanager
async def lifespan(app):
    with db() as c:
        c.execute("update jobs set state='queued' where state='running' and external!=''")
        c.execute("update jobs set state='failed',error='上次执行中断，请核对结果后重试' where state='running'")
    stop=threading.Event()
    threading.Thread(target=worker,args=(stop,),daemon=True).start()
    yield
    stop.set()

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None)
@app.middleware('http')
async def local(request:Request,call_next):
    host=request.headers.get('host','')
    if host.split(':')[0] not in ('localhost','127.0.0.1','testserver') or request.headers.get('origin','http://'+host)!='http://'+host:
        from fastapi.responses import Response
        return Response(status_code=403)
    return await call_next(request)

@app.post('/api/library/backup')
def backup_library():
    if not picking.acquire(blocking=False):raise HTTPException(409,'备份或任务调度正在进行，请稍后重试')
    try:
        return library_backup.backup(DATA)
    except (OSError,ValueError,sqlite3.Error,library_backup.zipfile.BadZipFile) as exc:
        raise HTTPException(400,'备份失败：'+str(exc)[:220]) from exc
    finally:
        picking.release()

@app.post('/api/preflight')
def check_local(b:dict):
    import preflight
    return dict(errors=preflight.check(VIDEO,*(b.get(k) is True for k in ('images','motion','export','voice'))))

@app.get('/api/status')
def status():
    return {**ai.status(),'video':Path(VIDEO).exists()}

@app.get('/api/projects')
def projects():
    with db() as c:
        return [dict(id=r['id'],name=json.loads(r['body'])['name']) for r in c.execute('select * from projects order by updated desc')]

@app.get('/api/library')
def library():
    """List projects without sending scripts, prompts or job arguments."""
    with db() as c:
        rows=c.execute("select * from projects order by updated desc").fetchall()
        jobs=c.execute("""select project,kind,state,result from jobs
                      where state in ('running','queued','paused') or
                      (kind in ('image','video') and state='done') order by rowid desc""").fetchall()
    lookup={}
    for j in jobs:
        info=lookup.setdefault(j['project'],dict(running=0,queued=0,paused=0))
        if j['state']!='done':
            info[j['state']]+=1
        elif j['kind'] not in info and j['result']:
            name=json.loads(j['result'])
            suffix='png' if j['kind']=='image' else 'mp4'
            if isinstance(name,str) and re.fullmatch(r'[0-9a-f]{32}\.'+suffix,name) and (MEDIA/name).is_file():
                info[j['kind']]=name
    items=[]
    for row in rows:
        data=json.loads(row['body'])
        details=lookup.get(row['id'],dict(running=0,queued=0,paused=0))
        shots=data.get('shots',[])
        cover=next((x['file'] for x in shots if re.fullmatch(r'[0-9a-f]{32}\.png',x.get('file') or '')
                    and (MEDIA/x['file']).is_file()),details.get('image',''))
        video=details.get('video','')
        items.append(dict(id=row['id'],name=data['name'],updated=row['updated'],shots=len(shots),
                          cover=cover,video=video,paused=details['paused'],
                          active=details['running']+details['queued']))
    return items

def fetch(c,key):
    r=c.execute('select * from projects where id=?',(key,)).fetchone()
    if not r: raise HTTPException(404,'项目不存在')
    return {**json.loads(r['body']),'rev':r['rev'],'id':key}

@app.get('/api/projects/{key}')
def project(key:str):
    with db() as c: return fetch(c,key)

@app.get('/api/versions/{key}')
def version_list(key:str):
    with db() as c:
        fetch(c,key)
        return versions.overview(c,key)

@app.post('/api/versions/{key}')
def keep_version(key:str,b:dict):
    with db() as c:
        if fetch(c,key)['rev']!=b.get('rev'): raise HTTPException(409,'项目已更改，请刷新后重试')
        versions.capture(c,key,'手动保存')
        return True

@app.post('/api/versions/{key}/{rev}/restore')
def restore_version(key:str,rev:int,b:dict):
    with db() as c:
        if fetch(c,key)['rev']!=b.get('rev'): raise HTTPException(409,'项目已更改，请刷新后重试')
        versions.restore(c,key,rev)
        return fetch(c,key)

@app.post('/api/save')
def save(p:dict):
    if not isinstance(p.get('visualGuide',''),str) or len(p.get('visualGuide',''))>240:
        raise HTTPException(400,'统一画面设定最多 240 字')
    if not p.get('name','').strip(): raise HTTPException(400,'请填写项目名称')
    key=p.get('id') or uid()
    with db() as c:
        if p.get('id'):
            versions.capture(c,key)
            row=c.execute('update projects set rev=rev+1,body=?,updated=? where id=? and rev=?',
                          (dump(p),time.time(),key,p['rev']))
            if not row.rowcount: raise HTTPException(409,'版本冲突，请先导出 JSON 备份，再刷新页面')
        else: c.execute('insert into projects values(?,1,?,?)',(key,dump(p),time.time()))
        return fetch(c,key)

@app.post('/api/upload')
async def upload(request:Request):
    data=await request.body()
    if len(data)>20_000_000: raise HTTPException(413,'图片请控制在 20 MB 以内')
    try: return image(data,uid())
    except Exception: raise HTTPException(400,'请使用清晰有效的 PNG、JPG 或 WebP 图片')

def compose(p,s):
    actors='，'.join(a['name']+' '+a['look'] for a in p['people'] if a['name'] in s['cast'])
    place='，'.join(a['look'] for a in p['places'] if a['name']==s['scene'])
    return '，'.join(filter(None,[p['style'],p.get('visualGuide','').strip(),s['scene'],place,actors,s['view'],s['prompt']]))

def validate_shot(c,key,s):
    if type(s.get('duration')) is not int or not 1<=s['duration']<=15:
        raise HTTPException(400,'每镜时长应为 1 到 15 整秒')
    if s.get('take') in ('pan','hold'): return
    clip=s.get('clip')
    if clip:
        if not isinstance(clip,str) or not re.fullmatch(r'[0-9a-f]{32}\.mp4',clip):
            raise HTTPException(400,'片段名称无效')
        job=c.execute("select args,result from jobs where id=? and project=? and shot=? and kind='wan' and state='done'",(clip[:-4],key,s['id'])).fetchone()
        if not job or json.loads(job['result'])!=clip or json.loads(job['args'])['file']!=s['file'] or not (MEDIA/clip).is_file():
            raise HTTPException(400,'动态片段与当前镜头不匹配，请重新选择片段或改回静图')

def wan_args(s):
    prompt=s.get('motion','').strip() or s['prompt'].strip()
    if not prompt: raise HTTPException(400,'请填写动作或画面描述')
    return dict(file=s.get('file',''),prompt=prompt,seed=int(s['seed']))

def queue_batch(c,p,mode):
    key=p['id']
    if c.execute("select 1 from jobs where project=? and state in ('queued','running','paused')",(key,)).fetchone():
        raise HTTPException(409,'请先完成或停止本项目正在执行或暂停的批次')
    batch=uid()
    count=0
    def enqueue_job(kind,sid,args):
        nonlocal count
        job=uid()
        args.update(batch=batch,mode=mode)
        c.execute("insert into jobs(id,project,shot,kind,state,args) values(?,?,?,?,'queued',?)",
                  (job,key,sid,kind,dump(args)))
        count+=1
        return job

    episode=mode!='batch'
    targets=[]
    # Job IDs also determine the media filenames. Queue images first to
    # avoid swapping the image and video models for every shot.
    for i,s in enumerate(p['shots'],1):
        skip=s.get('locked') or s.get('clip')
        still=s.get('take') in ('pan','hold')
        if not episode and (skip or still or not s.get('file')): continue
        if episode: validate_shot(c,key,s)
        if s.get('file'):
            if not re.fullmatch(r'[0-9a-f]{32}\.png',s['file']) or not (MEDIA/s['file']).is_file():
                raise HTTPException(400,f'镜头 {i} 的图片已丢失')
        elif skip:
            raise HTTPException(400,f'镜头 {i} 缺图，请先解锁或选图')
        else:
            if not s['prompt'].strip(): raise HTTPException(400,f'镜头 {i} 缺少画面描述')
            image_id=enqueue_job('image',s['id'],dict(prompt=compose(p,s),seed=int(s['seed']),
                size=[576,1024] if p.get('hd') else [432,768]))
            s['file']=image_id+'.png'
        wants_motion=s.get('take')=='wan' or mode not in ('quick','highlight') or (mode=='highlight' and i==1)
        if not skip and not still and wants_motion:
            targets.append(s)
    for s in targets:
        s['clip']=enqueue_job('wan',s['id'],wan_args(s))+'.mp4'
    if episode and p['shots']:
        enqueue_job('video','',dict(shots=p['shots'],voice=bool(p.get('voice')),pan=mode in ('quick','highlight'),**mix_settings(p)))
    if not count: raise HTTPException(400,'没有已选图且待生成的未锁定镜头')
    return count

def retry_job(c,job):
    args=json.loads(job['args'])
    batch=args.get('batch') if isinstance(args,dict) else None
    # Pausing applies to the entire batch, including retries.
    if batch and c.execute("""select 1 from jobs where project=? and state='paused'
                              and json_extract(args,'$.batch')=?""",(job['project'],batch)).fetchone():
        raise HTTPException(409,'请先继续已暂停的批次')
    if c.execute("""select 1 from jobs where project=? and shot=? and kind=?
                    and state in ('queued','running','paused') and id!=?""",
                 (job['project'],job['shot'],job['kind'],job['id'])).fetchone():
        raise HTTPException(409,'已有同类任务正在执行或等待中')
    c.execute("""update jobs set state='queued',
                 external=case when error like '出图失败%' or error like '视频执行失败%' then '' else external end,
                 error='' where id=? and state in ('failed','cancelled')""",(job['id'],))


@app.post('/api/batches/{key}/{batch}/{action}')
def batch_action(key:str,batch:str,action:str):
    with db() as c:
        scope="project=? and json_extract(args,'$.batch')=?"
        if action in ('retry','continue'):
            if action=='continue' and c.execute(
                    "select 1 from jobs where project=? and state in ('running','queued','paused')",
                    (key,)).fetchone():
                raise HTTPException(409,'请先处理当前项目正在执行、排队或暂停的任务')
            states=('failed','cancelled' if action=='continue' else 'failed')
            rows=c.execute("select * from jobs where "+scope+" and state in (?,?) order by rowid",
                           (key,batch,*states)).fetchall()
            for job in rows: retry_job(c,job)
            return len(rows)
        # A running GPU job always finishes. Paused jobs survive process restarts.
        states={'pause':('paused','queued','queued'),
                'resume':('queued','paused','paused'),
                'cancel':('cancelled','queued','paused')}
        if action not in states: raise HTTPException(400,'未知批次操作')
        target,a,b=states[action]
        return c.execute("update jobs set state=? where "+scope+" and state in (?,?)",
                         (target,key,batch,a,b)).rowcount

@app.post('/api/jobs/{key}')
def enqueue(key:str,b:dict):
    with db() as c:
        p=fetch(c,key)
        if p['rev']!=b['rev']: raise HTTPException(409,'请刷新项目')
        kind=b['kind']
        if kind in ('batch','episode'):
            mode=p.get('comicMode') if kind=='episode' else None
            return queue_batch(c,p,mode if mode in ('quick','highlight','full') else kind)
        tasks=[]
        if kind=='comic':
            text=p.get('text','').strip()
            if not text or not p.get('model'): raise HTTPException(400,'请填写故事并选择本机编剧模型')
            count=b.get('count',4)
            if type(count) is not int or count not in (4,8,12): raise HTTPException(400,'请选择 4、8 或 12 镜')
            if len(text)>count*375: raise HTTPException(400,f'{count} 镜最多支持 {count*375} 字，请增加镜头或精简故事')
            if len(text)<count//4: raise HTTPException(400,'请补充故事情节')
            if b.get('style') not in comic.STYLES or b.get('mode') not in ('quick','highlight','full'):
                raise HTTPException(400,'请检查漫剧风格和生成模式')
            if c.execute("select 1 from jobs where state in ('queued','running')").fetchone():
                raise HTTPException(409,'请等待现有队列结束后再生成漫剧')
            tasks=[('',dict(model=p['model'],text=text,visualGuide=p.get('visualGuide','').strip(),count=count,review=b.get('review') is True,**mix_settings(b),mode=b['mode'],style=b['style'],
                            name=p['name'][:60]+time.strftime(' · 漫剧 %m%d-%H%M')))]
        elif kind=='script':
            if not p['model'] or not p['text'].strip(): raise HTTPException(400,'请填写故事并选择在线的本地模型')
            tasks=[('',{k:p[k] for k in ['model','text','style']})]
        elif kind=='image':
            for s in p['shots']:
                if s['id'] in b['ids'] and not s.get('locked'):
                    if not s['prompt'].strip(): raise HTTPException(400,'请先填写镜头描述')
                    tasks.append((s['id'],dict(prompt=compose(p,s),seed=int(s['seed']),size=[576,1024] if p.get('hd') else [432,768])))
        elif kind in ('wan','probe'):
            for s in p['shots']:
                if s['id'] not in b['ids']: continue
                name=s.get('file','')
                if not re.fullmatch('[0-9a-f]{32}\\.png',name) or not (MEDIA/name).is_file():
                    raise HTTPException(400,'请先选择一张关键帧')
                prompt=s.get('motion','').strip() or s['prompt']
                if kind=='wan' and not prompt.strip(): raise HTTPException(400,'请填写动作描述')
                tasks.append((s['id'],dict(file=name,prompt=prompt,seed=int(s['seed']))))
        elif kind=='video':
            for s in p['shots']:
                if not re.fullmatch('[0-9a-f]{32}\\.png',s.get('file','')) or not (MEDIA/s['file']).is_file():
                    raise HTTPException(400,'请先为每个镜头选图或导入图片')
                validate_shot(c,key,s)
            if p['shots']:
                tasks=[('',dict(shots=p['shots'],voice=bool(p.get('voice')),
                                pan=p.get('comicMode') in ('quick','highlight'),**mix_settings(p)))]
        else: raise HTTPException(400,'任务类型错误')
        if not tasks: raise HTTPException(400,'没有可处理的镜头，请检查锁定状态')
        count=0
        for sid,args in tasks:
            if c.execute("select 1 from jobs where project=? and shot=? and kind=? and state in ('queued','running','paused')",(key,sid,kind)).fetchone(): continue
            c.execute('insert into jobs(id,project,shot,kind,state,args) values(?,?,?,?,?,?)',(uid(),key,sid,kind,'queued',dump(args)))
            count+=1
        return count

def job_details(j):
    if j['kind']=='comic': return dict(review=json.loads(j['args']).get('review',False))
    if j['kind'] in ('image','wan'): return json.loads(j['args'])
    if j['kind']=='video' and j['args'].startswith('{'):
        args=json.loads(j['args'])
        return dict(batch=args.get('batch'),mode=args.get('mode'),voice=args.get('voice',False),music=args.get('music','off'))
    return None

@app.get('/api/jobs/{key}')
def jobs(key:str):
    with db() as c:
        return [{**dict(j),'args':job_details(j),'report':json.loads(j['report']) if j['report'] else None,
                'subtitles':j['kind']=='video' and j['state']=='done' and (MEDIA/(j['id']+'.srt')).is_file(),
                'result':json.loads(j['result']) if j['result'] else None} for j in c.execute("""
                    select jobs.*,t.started,t.finished,r.report from jobs left join job_times t on t.job=jobs.id
                    left join export_reports r on r.job=jobs.id
                    where jobs.project=? order by jobs.rowid desc""",(key,))]

@app.post('/api/change/{key}')
def change(key:str,b:dict):
    with db() as c:
        if b.get('action')=='cancel':
            c.execute("update jobs set state='cancelled' where id=? and state in ('queued','paused')",(key,))
        elif b.get('action')=='retry':
            job=c.execute("select * from jobs where id=? and state in ('failed','cancelled')",(key,)).fetchone()
            if job: retry_job(c,job)
        else: raise HTTPException(400,'未知任务操作')
    return True

@app.get('/api/delivery/{job_id}')
def delivery(job_id:str):
    import delivery_pack
    if not re.fullmatch('[a-f0-9]{32}',job_id):raise HTTPException(404,'无效的成片编号')
    with db() as c:
        row=c.execute("""select j.result,r.report from jobs j left join export_reports r on j.id=r.job
                         where j.id=? and j.kind='video' and j.state='done'""",(job_id,)).fetchone()
    if not row or json.loads(row['result'])!=job_id+'.mp4':raise HTTPException(404,'成片不存在')
    report=json.loads(row['report']) if row['report'] else {}
    try:
        archive=delivery_pack.build(MEDIA,job_id,report)
    except FileNotFoundError as e:
        raise HTTPException(404,'成片或字幕文件缺失，请重新导出') from e
    except OSError as e:
        raise HTTPException(500,'无法打包成片，请检查临时目录空间和文件权限') from e
    size=archive.tell()
    archive.seek(0)
    return StreamingResponse(delivery_pack.chunks(archive),media_type='application/zip',headers={
        'Content-Length':str(size),'Cache-Control':'no-store',
        'Content-Disposition':f'attachment; filename="DramaStudio-{job_id[:8]}.zip"'})

@app.get('/')
def index(): return FileResponse(ROOT/'web/index.html')
app.mount('/media',StaticFiles(directory=MEDIA))
app.mount('/web',StaticFiles(directory=ROOT/'web'))
if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8765)

