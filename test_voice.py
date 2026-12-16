"""Run with VIDEO_PY on Windows with a Chinese SAPI voice."""
from pathlib import Path
import tempfile, shutil, av, numpy as np
from render import render
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    shutil.copy('web/rain0.png',root/'test.png')
    shots=[dict(file='test.png',line=line,duration=1) for line in ['雨夜里，远处传来一阵轻轻的敲门声。','','请进。']]
    result=render(root,'out.mp4',shots,True)
    assert result['chapters'][1]['start']>1 and result['chapters'][2]['start']==result['chapters'][1]['start']+1
    with av.open(str(root/'out.mp4')) as c:
        assert c.streams.audio[0].codec.name=='aac'
        frames=sum(1 for _ in c.decode(video=0))
    with av.open(str(root/'out.mp4')) as c:
        audio=np.concatenate([f.to_ndarray().ravel() for f in c.decode(audio=0)])
        assert abs(len(audio)/24000-frames/24)<.1
        assert frames>72 and np.max(abs(audio))>.01
        print('PASS narration',frames,len(audio))
