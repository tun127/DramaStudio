"""Single export only. Do not include job arguments or project data."""
from pathlib import Path
import tempfile,zipfile

def build(media:Path,job_id:str,report:dict):
    movie=media/(job_id+'.mp4')
    srt=movie.with_suffix('.srt')
    if not movie.is_file() or movie.resolve().parent!=media or movie.is_symlink():
        raise FileNotFoundError()
    has_srt=srt.is_file() and srt.resolve().parent==media and not srt.is_symlink()
    if report.get('cues') and not has_srt:raise FileNotFoundError()
    target=tempfile.TemporaryFile()
    try:
        with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_STORED) as archive:
            archive.write(movie,'episode.mp4')
            if has_srt:archive.write(srt,'episode.srt')
            if report.get('chapters'):
                lines=[]
                for i,chapter in enumerate(report['chapters'],1):
                    minutes,sec=divmod(int(chapter['start']),60)
                    hour,minute=divmod(minutes,60)
                    label=' '.join(chapter['label'].splitlines())
                    lines.append(f'{hour:02}:{minute:02}:{sec:02}  {i:02}  {label}')
                archive.writestr('chapters.txt',('\n'.join(lines)+'\n').encode('utf-8-sig'))
        return target
    except BaseException:
        target.close()
        raise

def chunks(archive):
    with archive:
        while block:=archive.read(1024*1024):
            yield block
