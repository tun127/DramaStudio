"""Run using VIDEO_PY. Does not require a network or GPU."""
import tempfile,unittest,shutil
from pathlib import Path
import av
import numpy as np
from render import render
from score import score,mix,SCORES,RATE

class MusicTests(unittest.TestCase):
    def test_cut_continuity(self):
        for key in SCORES:
            a=score(key,0,10*RATE)
            b=np.concatenate([score(key,0,4*RATE),score(key,4*RATE,6*RATE)])
            np.testing.assert_allclose(a,b,atol=1e-6)
            self.assertTrue(np.max(np.abs(a))<.5)
    def test_duck_and_fade(self):
        bed=np.full(5*RATE,.05,dtype=np.float32)
        speech=np.zeros_like(bed)
        speech[2*RATE:3*RATE]=.4
        out=mix(speech,bed,0,True)
        self.assertAlmostEqual(out[-1],0)
        self.assertAlmostEqual(out[0],0)
        self.assertLess(out[2*RATE]-.4,out[RATE]*.4)
        self.assertAlmostEqual(out[RATE],.05)
    def test_music_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            shutil.copy('web/rain1.png',root/'rain.png')
            render(root,'cut.mp4',[dict(file='rain.png',line='',duration=2)],music='dusk')
            with av.open(str(root/'cut.mp4')) as c:
                pcm=np.concatenate([a.to_ndarray().flatten() for a in c.decode(audio=0)])
                self.assertGreater(np.max(np.abs(pcm)),.01)
                self.assertLess(abs(len(pcm)/RATE-2),.1)
            self.assertFalse((root/'cut.srt').exists())

if __name__=='__main__':unittest.main()
