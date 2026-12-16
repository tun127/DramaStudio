import tempfile,unittest
from pathlib import Path
from PIL import ImageFont
from subtitles import segment,wrap,schedule,timestamp,write_srt

class Captions(unittest.TestCase):
    def test_cjk(self):
        font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',36)
        text='灯塔的光在海上划过一道金线。海面渐渐恢复平静，小船也回到了岸边。'*3
        cues=segment(text,font)
        self.assertEqual(''.join(cues),text)
        self.assertTrue(all(1<=len(wrap(c,font))<=2 for c in cues))
        self.assertEqual(segment('甲\n乙',font),['甲','乙'])
        silent=schedule(cues,120)
        self.assertEqual(silent[0][0],0)
        self.assertEqual(silent[-1][1],120)
    def test_samples(self):
        cues=schedule(['甲','乙'],96,[range(24000),range(36000)])
        self.assertEqual(cues,[(3,27,'甲'),(27,63,'乙')])
        self.assertEqual(timestamp(86401),'01:00:00,042')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'out.srt'
            write_srt(path,cues)
            self.assertIn('00:00:01,125 --> 00:00:02,625\n乙',path.read_text(encoding='utf-8-sig'))
    def test_silent(self):
        self.assertEqual(schedule([],72,[]),[])
        self.assertEqual(schedule(['甲'],24),[(0,24,'甲')])
if __name__=='__main__':unittest.main()
