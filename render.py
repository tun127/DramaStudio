"""Mix 24 fps Wan clips and stills on the storyboard timeline."""
import sys,json,av
from PIL import Image,ImageOps,ImageFont
from pathlib import Path
from subtitles import caption,segment,schedule,write_srt

def timeline(folder,shot,pan=False,index=0,fit_motion=False):
    if shot.get('take') in ('pan','hold'):
        pan=shot['take']=='pan'
        shot=dict(shot,clip='')
    remaining=shot['duration']*24
    last=None
    if shot.get('clip'):
        with av.open(str(folder/shot['clip'])) as source:
            # Wan MP4 is CFR 24 fps. Spread its frames evenly, never below half speed.
            frames=source.streams.video[0].frames or 0
            stretch=fit_motion and 0<frames<remaining
            target=min(remaining,frames*2)
            for k,frame in enumerate(source.decode(video=0)):
                last=ImageOps.fit(frame.to_image(),(720,1280))
                copies=((k+1)*target//frames-k*target//frames) if stretch else 1
                for _ in range(copies):
                    yield last.copy()
                    remaining-=1
                    if not remaining: return
        if last is None: raise ValueError('Empty Wan clip')
    else:
        with Image.open(folder/shot['file']) as raw:
            last=ImageOps.fit(raw.convert('RGB'),(720,1280))
    if pan and not shot.get('clip'):
        import math
        for n in range(remaining):
            t=(1-math.cos(math.pi*n/max(1,remaining-1)))/2
            if index%2: t=1-t
            zoom=1+.09*t
            dx,dy=720*(1-1/zoom),1280*(1-1/zoom)
            x=dx*(.35 if index%2 else .65)
            y=dy*.45
            yield last.resize(last.size,Image.Resampling.BICUBIC,box=(x,y,x+720-dx,y+1280-dy))
        return
    for _ in range(remaining):
        yield last.copy()

def inspect_export(file,expected,with_audio,cues):
    with av.open(str(file)) as container:
        v=container.streams.video[0]
        if (v.width,v.height,v.average_rate,v.frames,v.codec.name)!=(720,1280,24,expected,'h264'):
            raise ValueError('Exported video format or frame count mismatch')
        if bool(container.streams.audio)!=with_audio:
            raise ValueError('Unexpected audio stream count')
        if with_audio:
            a=container.streams.audio[0]
            if a.codec.name!='aac' or abs(float(a.duration*a.time_base)-expected/24)>.1:
                raise ValueError('Exported audio duration mismatch')
        if any(not 0<=start<end<=expected for start,end,_ in cues):
            raise ValueError('Subtitle outside timeline')
        return dict(width=v.width,height=v.height,frames=v.frames,fps=24,
                    seconds=expected/24,audio=with_audio,cues=len(cues),size=file.stat().st_size)

def render(folder,name,shots,voice=False,pan=False,music='off',level=28,fit_motion=False,burn_captions=True):
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',36)
    lines=[segment(s.get('line',''),font) for s in shots]
    plan=[]
    chapters=[]
    start_frame=0
    with_audio=voice or music!='off'
    if with_audio:
        from score import RATE,score,mix
        import numpy as np
        from fractions import Fraction
        cursor=0
    if voice:
        from narration import narrate
        speech=narrate([{'line':cue} for group in lines for cue in group])
        if not any(lines): raise ValueError('请至少为一个镜头填写旁白')
    temp=folder/(name+'.part')
    with av.open(str(temp),'w',format='mp4',options={'movflags':'+faststart'}) as container:
        stream=container.add_stream('libx264',rate=24)
        stream.width,stream.height=720,1280
        stream.pix_fmt='yuv420p'
        stream.options={'crf':'18','preset':'veryfast'}
        if with_audio:
            audio=container.add_stream('aac',rate=RATE)
            audio.layout='mono'
        for index,shot in enumerate(shots):
            chapters.append(dict(start=start_frame/24,label=(shot.get('line') or shot.get('scene') or '')[:36]))
            parts=None
            if voice:
                parts=[next(speech) for _ in lines[index]]
                length=sum(len(piece) for piece in parts)
                seconds=max(shot['duration'],int(np.ceil(length/RATE+0.35)))
                shot=dict(shot,duration=seconds)
                sound=np.zeros(seconds*RATE,dtype='float32')
                start=RATE//8
                for piece in parts:
                    sound[start:start+len(piece)]=piece
                    start+=len(piece)
            if music!='off':
                bed=score(music,cursor,shot['duration']*RATE)*(level/50)
                sound=mix(sound if voice else None,bed,cursor,index==len(shots)-1)
            cues=schedule(lines[index],shot['duration']*24,parts)
            plan.extend((start_frame+a,start_frame+b,line) for a,b,line in cues)
            start_frame+=shot['duration']*24
            cues=iter(cues)
            active=next(cues,None) if burn_captions else None
            overlay=None
            for i,im in enumerate(timeline(folder,shot,pan,index,fit_motion)):
                if with_audio:
                    size=RATE//24
                    chunk=sound[i*size:(i+1)*size]
                    af=av.AudioFrame.from_ndarray(chunk.reshape(1,-1),format='flt',layout='mono')
                    af.sample_rate=RATE
                    af.time_base=Fraction(1,RATE)
                    af.pts=cursor
                    cursor+=len(chunk)
                    for packet in audio.encode(af): container.mux(packet)
                if active and i==active[0]: overlay=caption(active[2],font)
                if overlay is not None:
                    im.paste(overlay,(0,1008),overlay)
                    if i+1==active[1]:
                        active=next(cues,None)
                        overlay=None
                frame=av.VideoFrame.from_image(im)
                for packet in stream.encode(frame): container.mux(packet)
        if with_audio:
            for packet in audio.encode(): container.mux(packet)
        for packet in stream.encode(): container.mux(packet)
    report=inspect_export(temp,start_frame,with_audio,plan)
    report['chapters']=chapters
    report['burnCaptions']=burn_captions
    write_srt((folder/name).with_suffix('.srt'),plan)
    temp.replace(folder/name)
    return report
if __name__=='__main__':
    music=sys.argv[sys.argv.index('--music')+1] if '--music' in sys.argv else 'off'
    level=int(sys.argv[sys.argv.index('--level')+1]) if '--level' in sys.argv else 28
    report=render(Path(sys.argv[1]),sys.argv[2],json.loads(sys.stdin.buffer.read()),'--voice' in sys.argv,'--pan' in sys.argv,music,level,'--fit-motion' in sys.argv,'--clean' not in sys.argv)

    print(json.dumps(report))
