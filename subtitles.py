"""One frame-based subtitle schedule shared by the MP4 and SRT writer."""
from PIL import Image, ImageDraw

FPS=24
PUNCT='，。；！？、：,.!?;:…'
WIDTH=620

def wrap(text,font):
    rows=[]
    for char in text:
        if not rows or font.getlength(rows[-1]+char)>WIDTH:
            rows.append('')
        rows[-1]+=char
    return rows

def segment(text,font):
    """Keep each cue at most two lines; prefer cuts at punctuation."""
    cues=[]
    for line in text.splitlines():
        line=line.strip()
        while line:
            rows=wrap(line[:96],font)
            if len(rows)<=2 and len(line)<=96:
                cues.append(line)
                break
            maximum=sum(map(len,rows[:2]))
            cut=next((i for i in range(maximum,maximum//2,-1) if line[i-1] in PUNCT+' '),maximum)
            cues.append(line[:cut].strip())
            line=line[cut:].strip()
    return [x for x in cues if x]

def schedule(cues,frames,samples=None,rate=24000):
    if not cues:return []
    if len(cues)>frames:
        raise ValueError('字幕过多，请拆分成多个镜头')
    if samples is None:
        lengths=[len(c) for c in cues]
        total=sum(lengths)
        ends=[]
        used=0
        for i,n in enumerate(lengths):
            used+=n
            ends.append(i+1+round(used*(frames-len(cues))/total))
        start=0
    else:
        start=round(FPS/8)
        cursor=rate//8
        ends=[]
        for pcm in samples:
            cursor+=len(pcm)
            ends.append(min(frames,round(cursor*FPS/rate)))
    result=[]
    for cue,end in zip(cues,ends):
        if end<=start: raise ValueError('无有效的字幕时长')
        result.append((start,end,cue))
        start=end
    return result

def caption(text,font):
    overlay=Image.new('RGBA',(720,144))
    draw=ImageDraw.Draw(overlay)
    for i,line in enumerate(reversed(wrap(text,font))):
        draw.text((360,103-i*48),line,font=font,anchor='mm',fill='white',stroke_width=3,stroke_fill='#101419')
    return overlay

def timestamp(frame):
    millis=round(frame*1000/FPS)
    seconds,ms=divmod(millis,1000)
    minutes,seconds=divmod(seconds,60)
    hours,minutes=divmod(minutes,60)
    return f'{hours:02}:{minutes:02}:{seconds:02},{ms:03}'

def write_srt(path,plan):
    if not plan:return
    text=''.join(f'{i}\n{timestamp(start)} --> {timestamp(end)}\n{line}\n\n'
                 for i,(start,end,line) in enumerate(plan,1))
    tmp=path.with_suffix('.srt.part')
    tmp.write_text(text,encoding='utf-8-sig')
    tmp.replace(path)
