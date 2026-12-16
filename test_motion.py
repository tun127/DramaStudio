import tempfile,unittest
from pathlib import Path
import av
from PIL import Image
from render import timeline

class Timing(unittest.TestCase):
    def test_preserve_original_clip(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            Image.linear_gradient('L').convert('RGB').save(root/'a.png')
            shot=dict(duration=1,file='a.png',clip='unused.mp4',take='hold')
            static=[f.getpixel((60,60)) for f in timeline(root,shot,pan=True)]
            self.assertEqual(len(set(static)),1)
            shot['take']='pan'
            moving=[f.getpixel((60,60)) for f in timeline(root,shot)]
            self.assertGreater(len(set(moving)),1)
            self.assertEqual(shot['clip'],'unused.mp4')

    def test_rate(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with av.open(str(root/'test.mp4'),'w') as out:
                st=out.add_stream('libx264',rate=24)
                st.width=st.height=64
                for n in range(49):
                    frame=av.VideoFrame.from_image(Image.new('RGB',(64,64),(n*5,)*3))
                    for packet in st.encode(frame):out.mux(packet)
                for packet in st.encode():out.mux(packet)
            def frames(seconds,fit):
                return [f.getpixel((10,10))[0] for f in timeline(root,
                        dict(duration=seconds,clip='test.mp4'),fit_motion=fit)]
            normal=frames(3,False)
            slow=frames(3,True)
            self.assertEqual(len(slow),72)
            self.assertEqual(normal[48:],normal[-1:]*24)
            self.assertEqual(slow[-1],normal[-1])
            self.assertLess(slow[48],normal[48])
            self.assertEqual(frames(1,True),normal[:24])
            long=frames(5,True)
            self.assertEqual(len(long),120)
            self.assertEqual(long[:98:2],normal[:49])
            self.assertEqual(long[98:],normal[-1:]*22)

if __name__=='__main__':unittest.main()
