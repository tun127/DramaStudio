"""Mix 24 fps Wan clips and stills on the storyboard timeline."""
import sys,json,av
from PIL import Image,ImageOps,ImageFont
from pathlib import Path
from subtitles import caption,segment,schedule,write_srt

def timeline(folder,shot,pan=False,index=0):
    remaining=shot['duration']*24
    last=None
    if shot.get('clip'):
        with av.open(str(folder/shot['clip'])) as source:
            for frame in source.decode(video=0):
                last=ImageOps.fit(frame.to_image(),(720,1280))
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

def render(folder,name,shots,voice=False,pan=False):
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',36)
    lines=[segment(s.get('line',''),font) for s in shots]
    plan=[]
    start_frame=0
    if voice:
        from narration import narrate, RATE
        import numpy as np
        from fractions import Fraction
        speech=narrate([{'line':cue} for group in lines for cue in group])
        if not any(lines): raise ValueError('请至少为一个镜头填写旁白')
        cursor=0
    temp=folder/(name+'.part')
    with av.open(str(temp),'w',format='mp4',options={'movflags':'+faststart'}) as container:
        stream=container.add_stream('libx264',rate=24)
        stream.width,stream.height=720,1280
        stream.pix_fmt='yuv420p'
        stream.options={'crf':'18','preset':'veryfast'}
        if voice:
            audio=container.add_stream('aac',rate=RATE)
            audio.layout='mono'
        for index,shot in enumerate(shots):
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
            cues=schedule(lines[index],shot['duration']*24,parts)
            plan.extend((start_frame+a,start_frame+b,line) for a,b,line in cues)
            start_frame+=shot['duration']*24
            cues=iter(cues)
            active=next(cues,None)
            overlay=None
            for i,im in enumerate(timeline(folder,shot,pan,index)):
                if voice:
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
        if voice:
            for packet in audio.encode(): container.mux(packet)
        for packet in stream.encode(): container.mux(packet)
    write_srt((folder/name).with_suffix('.srt'),plan)
    temp.replace(folder/name)
if __name__=='__main__':
    render(Path(sys.argv[1]),sys.argv[2],json.loads(sys.stdin.buffer.read()),'--voice' in sys.argv,'--pan' in sys.argv)

