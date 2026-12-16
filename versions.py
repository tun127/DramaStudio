"""Project versions share immutable media files with the working project."""
import json, time
from fastapi import HTTPException

SCHEMA="""
CREATE TABLE IF NOT EXISTS project_versions(
 project TEXT NOT NULL, rev INTEGER NOT NULL, body TEXT NOT NULL,
 saved REAL NOT NULL, label TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(project,rev)
);
"""

def capture(c,key,label=''):
    c.execute("""INSERT INTO project_versions(project,rev,body,saved,label)
                 SELECT id,rev,body,?,? FROM projects WHERE id=?
                 ON CONFLICT(project,rev) DO UPDATE SET label=excluded.label
                 WHERE excluded.label!='' AND project_versions.label=''""",(time.time(),label,key))
    # Retention applies only to the automatic copies created here.
    c.execute("""DELETE FROM project_versions WHERE project=? AND label='' AND rev IN
                (SELECT rev FROM project_versions WHERE project=? AND label=''
                 ORDER BY rev DESC LIMIT -1 OFFSET 50)""",(key,key))

def overview(c,key):
    results=[]
    for row in c.execute('select * from project_versions where project=? order by rev desc',(key,)):
        p=json.loads(row['body'])
        shots=p.get('shots',[])
        results.append(dict(rev=row['rev'],saved=row['saved'],label=row['label'],name=p['name'],
            preview=(p.get('script') or p.get('text') or '')[:110],shots=len(shots),
            images=sum(bool(s.get('file')) for s in shots),clips=sum(bool(s.get('clip')) for s in shots)))
    return results

def restore(c,key,rev):
    row=c.execute('select body from project_versions where project=? and rev=?',(key,rev)).fetchone()
    if not row: raise HTTPException(404,'未找到该项目版本')
    if c.execute("select 1 from jobs where project=? and state in ('queued','running','paused')",(key,)).fetchone():
        raise HTTPException(409,'请先完成或停止本项目任务再恢复历史版本')
    p=json.loads(row['body'])
    # Keep subsequent renders as candidates. Do not immediately re-adopt them on polling.
    shots={s['id']:s for s in p.get('shots',[])}
    for job in c.execute("""select id,shot,kind,result from jobs where project=? and state='done'
                            and kind in ('image','wan') order by rowid""",(key,)):
        shot=shots.get(job['shot'])
        if not shot or not job['result']:continue
        if job['kind']=='wan':
            arr=shot.setdefault('reviewedClips',[])
            value=job['id']
        else:
            arr=shot.setdefault('files',[])
            value=json.loads(job['result'])
        if value not in arr:arr.append(value)
    capture(c,key,'恢复前备份')
    c.execute('update projects set body=?,rev=rev+1,updated=? where id=?',
              (json.dumps(p,ensure_ascii=False),time.time(),key))
