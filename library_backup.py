"""Verified offline library backup. Restoration only creates a new data directory."""
import argparse,hashlib,json,os,re,shutil,sqlite3,tempfile,time,zipfile
from pathlib import Path
from uuid import uuid4

MEDIA=re.compile(r'media/[0-9a-f]{32}\.(?:mp4|png|srt)')
FORMAT='dramastudio-backup-1'
BUFFER=1024*1024

def transfer(source,sink=None):
    h=hashlib.sha256()
    while block:=source.read(BUFFER):
        h.update(block)
        if sink: sink.write(block)
    return h.hexdigest()

def inspection(file):
    import contextlib
    with contextlib.closing(sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        if c.execute('pragma integrity_check').fetchone()!=('ok',):
            raise ValueError('数据库完整性检查失败')
        return dict(projects=c.execute('select count(*) from projects').fetchone()[0],
                    jobs=c.execute('select count(*) from jobs').fetchone()[0])

def check(archive,destination=None):
    with zipfile.ZipFile(archive,'r') as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or 'manifest.json' not in names or 'studio.sqlite' not in names:
            raise ValueError('备份内容重复或不完整')
        if z.getinfo('manifest.json').file_size>32*1024**2:
            raise ValueError('清单过大')
        info=json.loads(z.read('manifest.json'))
        if info.get('format')!=FORMAT or set(names)!=(set(info['sha256'])|{'manifest.json'}):
            raise ValueError('备份清单与内容不匹配')
        if destination:
            required=sum(entry.file_size for entry in z.infolist())
            if shutil.disk_usage(destination).free<required+128*1024**2: raise ValueError('恢复空间不足')
        for name,digest in info['sha256'].items():
            if name!='studio.sqlite' and not MEDIA.fullmatch(name):
                raise ValueError('备份含无效路径')
            with z.open(name) as src:
                if destination:
                    with (destination/name).open('xb') as f: actual=transfer(src,f)
                else: actual=transfer(src)
            if actual!=digest:raise ValueError('校验失败 '+name)
        return info

def backup(data):
    data=data.resolve()
    directory=data.parent/'backups'
    directory.mkdir(exist_ok=True)
    stamp=time.strftime('%Y%m%d-%H%M%S')
    dest=directory/('DramaStudio-'+stamp+'-'+uuid4().hex[:6]+'.zip')
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        snap=Path(tmp)/'studio.sqlite'
        archive=Path(tmp)/'pending.zip'
        src=sqlite3.connect((data/'studio.sqlite').as_uri()+'?mode=ro',uri=True)
        dst=sqlite3.connect(snap)
        try:
            if src.execute("select 1 from jobs where state='running'").fetchone():
                raise ValueError('请等待当前任务完成后再备份，可先暂停排队')
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        info=inspection(snap)
        root=data/'media'
        media=[f for f in root.iterdir() if MEDIA.fullmatch('media/'+f.name) and f.is_file()]
        if root.is_symlink() or root.resolve()!=root or any(f.is_symlink() or f.resolve().parent!=root for f in media):
            raise ValueError('媒体目录存在外部链接，请检查后重试')
        required=snap.stat().st_size+sum(f.stat().st_size for f in media)
        if shutil.disk_usage(directory).free<required+128*1024**2:
            raise ValueError('可用空间不足，无法生成完整备份')
        digest={}
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_STORED) as z:
            for f in [snap,*media]:
                name='studio.sqlite' if f==snap else 'media/'+f.name
                with f.open('rb') as inp,z.open(name,'w',force_zip64=True) as out:
                    digest[name]=transfer(inp,out)
            info.update(format=FORMAT,created=stamp,media=len(media),sha256=digest)
            z.writestr('manifest.json',json.dumps(info,indent=2))
        check(archive)
        archive.rename(dest)
    return dict(path=str(dest),size=dest.stat().st_size,projects=info['projects'],media=len(media))

def restore(archive,target):
    if target.exists():raise ValueError('请选择不存在的新目录，现有目录不能覆盖')
    target.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage=Path(tmp)/'data'
        (stage/'media').mkdir(parents=True)
        info=check(archive,stage)
        counts=inspection(stage/'studio.sqlite')
        if any(counts[k]!=info[k] for k in counts): raise ValueError('数据库内容与备份清单不符')
        if target.exists():raise ValueError('恢复目标已存在')
        stage.rename(target)
    return counts

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='只恢复可信的本机备份，选择新的数据目录')
    parser.add_argument('archive',type=Path)
    parser.add_argument('--restore-to',type=Path)
    args=parser.parse_args()
    if args.restore_to:
        print(restore(args.archive,args.restore_to))
    else:
        print({k:v for k,v in check(args.archive).items() if k!='sha256'})
