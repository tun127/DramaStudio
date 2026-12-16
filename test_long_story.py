import json, unittest
from unittest.mock import patch
import comic
from comic import split_story,storyboard

class LongStory(unittest.TestCase):
    def test_contiguous(self):
        for text in ['雨落下。海风吹过。小船靠岸。','123','一'*4500,'一'*1501+'！'+'二'*1499+'？'+'三'*1498]:
            for parts in (1,2,3):
                chunks=split_story(text,parts)
                self.assertEqual(len(chunks),parts)
                self.assertEqual(''.join(chunks),text)
                self.assertTrue(all(chunks))

    def test_serial_context(self):
        calls=[]
        def respond(url,payload=None,timeout=0):
            if url.endswith('/queue'):return dict(queue_running=[],queue_pending=[])
            self.assertTrue(url.endswith('/api/chat'))
            n=len(calls)
            calls.append(payload)
            out={}
            for key in payload['format']['required']:
                if key=='anchor':
                    out[key]='红船'
                else:
                    idx=0 if n==1 else n
                    out[key]=dict(scene='港口',picture=f'红船{idx}{key}',narration=f'旁白{idx}{key}',motion='起伏')
            return dict(message=dict(content=json.dumps(out)))
        with patch.dict('os.environ',DRAMA_OWN_COMFY='0'),patch.object(comic.ai,'call',respond):
            r=storyboard(dict(text='初见。启航。归来。',visualGuide='浓雾夜景',count=12,style='ink',mode='quick',model='test'))
        self.assertEqual(len(calls),4)
        self.assertEqual(r['visualGuide'],'浓雾夜景')
        self.assertTrue(all('浓雾夜景' in a['messages'][0]['content'] for a in calls))
        self.assertIn('旁白0开场',calls[-1]['messages'][0]['content'])
        self.assertNotIn('anchor',calls[-1]['format']['required'])
        self.assertEqual(len(r['shots']),12)
        self.assertEqual(len(set(s['line'] for s in r['shots'])),12)
        self.assertEqual(len(set(s['id'] for s in r['shots'])),12)
        self.assertEqual(len(set(s['seed'] for s in r['shots'])),1)
        self.assertTrue(all(s['prompt'].startswith('红船') for s in r['shots']))

    def test_normalized_duplicates(self):
        self.assertEqual(comic.signature('雨，夜Ａ！'),comic.signature(' 雨夜a '))

if __name__=='__main__': unittest.main()
