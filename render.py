"""Mix 24 fps Wan clips and stills on the storyboard timeline."""
import sys,json,av
from PIL import Image,ImageOps,ImageDraw,ImageFont
from pathlib import Path

def timeline(folder,shot):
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
    for _ in range(remaining):
        yield last.copy()

def render(folder,name,shots):
    temp=folder/(name+'.part')
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',32)
    with av.open(str(temp),'w',format='mp4',options={'movflags':'+faststart'}) as container:
        stream=container.add_stream('libx264',rate=24)
        stream.width,stream.height=720,1280
        stream.pix_fmt='yuv420p'
        stream.options={'crf':'18','preset':'veryfast'}
        for shot in shots:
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
            for im in timeline(folder,shot):
                im.paste(overlay,mask=overlay)
                frame=av.VideoFrame.from_image(im)
                for packet in stream.encode(frame): container.mux(packet)
        for packet in stream.encode(): container.mux(packet)
    temp.replace(folder/name)
if __name__=='__main__':
    render(Path(sys.argv[1]),sys.argv[2],json.loads(sys.stdin.buffer.read()))

