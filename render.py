"""Mix 24 fps Wan clips and stills on the storyboard timeline."""
import sys,json,av
from PIL import Image,ImageOps,ImageDraw,ImageFont
from pathlib import Path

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
    if voice:
        from narration import narrate, RATE
        import numpy as np
        from fractions import Fraction
        speech=narrate(shots)
        cursor=0
    temp=folder/(name+'.part')
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',32)
    with av.open(str(temp),'w',format='mp4',options={'movflags':'+faststart'}) as container:
        stream=container.add_stream('libx264',rate=24)
        stream.width,stream.height=720,1280
        stream.pix_fmt='yuv420p'
        stream.options={'crf':'18','preset':'veryfast'}
        if voice:
            audio=container.add_stream('aac',rate=RATE)
            audio.layout='mono'
        for index,shot in enumerate(shots):
            if voice:
                samples=next(speech)
                # Align each line to its shot, leaving time to breathe.
                seconds=max(shot['duration'],int(np.ceil(len(samples)/RATE+0.35)))
                shot=dict(shot,duration=seconds)
                sound=np.zeros(seconds*RATE,dtype='float32')
                start=RATE//8
                sound[start:start+len(samples)]=samples
            overlay=Image.new('RGBA',(720,1280))
            draw=ImageDraw.Draw(overlay)
            lines=['']
            for char in shot.get('line','').strip():
                if char=='\n' or draw.textlength(lines[-1]+char,font=font)>650:
                    lines.append('')
                if char!='\n': lines[-1]+=char
            if len(lines)>8: raise ValueError('Split long subtitles into shorter shots')
            for n,line in enumerate(reversed(lines)):
                draw.text((360,1130-n*46),line,anchor='mm',font=font,fill='white',stroke_width=3,stroke_fill='black')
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
                im.paste(overlay,mask=overlay)
                frame=av.VideoFrame.from_image(im)
                for packet in stream.encode(frame): container.mux(packet)
        if voice:
            for packet in audio.encode(): container.mux(packet)
        for packet in stream.encode(): container.mux(packet)
    temp.replace(folder/name)
if __name__=='__main__':
    render(Path(sys.argv[1]),sys.argv[2],json.loads(sys.stdin.buffer.read()),'--voice' in sys.argv,'--pan' in sys.argv)

