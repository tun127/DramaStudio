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

if __name__=='__main__': unittest.main()
