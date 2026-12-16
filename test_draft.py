import json
import unittest
from unittest.mock import patch
import engines

class DraftTests(unittest.TestCase):
    def test_loop(self):
        shot=dict(scene='车站',cast=[],view='全景',prompt='雨',line='等车',duration=3)
        shots=[shot,dict(shot,line='出发'),dict(shot,duration=5),dict(shot,prompt='晴')]
        response=dict(script='旅程',people=[],places=[dict(name='车站',look='空旷')],shots=shots*15)
        def reply(url,data,timeout):
            schema=data['format']['properties']['shots']
            self.assertEqual((schema['minItems'],schema['maxItems']),(4,12))
            return {'message':{'content':json.dumps(response)}}
        with patch.dict('os.environ',DRAMA_OWN_COMFY='0'),patch.object(engines,'call',reply):
            result=engines.write_script(dict(text='旅程',style='写实',model='test'))
        self.assertEqual(result['shots'],shots)
        self.assertIn('56',result['warnings'][0])

    def test_short_draft_retries_once(self):
        shot=dict(scene='车站',cast=[],view='全景',prompt='雨',line='等车',duration=3)
        def answer(shots):
            data=dict(script='旅程',people=[],places=[],shots=shots)
            return {'message':{'content':json.dumps(data)}}
        for repeat in [True,False]:
            beats={k:dict(shot,prompt='雨' if repeat else k) for k in ['开场','发展','转折','收尾']}
            with patch.dict('os.environ',DRAMA_OWN_COMFY='0'),patch.object(engines,'call',side_effect=[answer([shot]*4),{'message':{'content':json.dumps(beats)}}]) as call:
                args=dict(text='旅程',style='写实',model='test')
                if repeat:
                    with self.assertRaisesRegex(ValueError,'不足 4'):
                        engines.write_script(args)
                else:
                    result=engines.write_script(args)
                    self.assertEqual([s['prompt'] for s in result['shots']],list(beats))
                self.assertEqual(call.call_count,2)

if __name__=='__main__': unittest.main()
