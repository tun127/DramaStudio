"""Offline queue tests. Run as a separate process."""
import tempfile,os,unittest
from unittest.mock import patch
from pathlib import Path
from fastapi.testclient import TestClient
temp=tempfile.TemporaryDirectory()
os.environ['DRAMA_DATA']=temp.name
import main as m
client=TestClient(m.app)

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.file=client.post('/api/upload',content=Path('web/rain1.png').read_bytes()).json()
        self.shots=[dict(id=str(i),file=self.file,files=[self.file],seed=i,view='近景',cast=[],scene='',duration=2,prompt='信封') for i in range(3)]
    def create(self):
        p=client.post('/api/save',json=dict(name='test',shots=self.shots,people=[],places=[],style='写实')).json()
        self.url='/api/jobs/'+p['id']
    def submit(self,kind='batch'):
        return client.post(self.url,json=dict(kind=kind,rev=1))
    def jobs(self):
        return client.get(self.url).json()[::-1]
    def test_filter_and_stop(self):
        self.shots[0]['locked']=True
        self.shots.extend([dict(self.shots[1],id='3',file=''),dict(self.shots[1],id='4',clip='kept')])
        self.create()
        self.assertEqual(self.submit().json(),2)
        self.assertEqual(self.submit().status_code,409)
        jobs=self.jobs()
        self.assertEqual([j['shot'] for j in jobs],['1','2'])
        batch=jobs[0]['args']['batch']
        url=self.url.replace('/jobs/','/batches/')+'/'+batch+'/cancel'
        self.assertEqual(client.post(url).json(),2)
        self.assertFalse(m.step())
    def test_atomic(self):
        self.shots[-1]['prompt']=''
        self.create()
        self.assertEqual(self.submit().status_code,400)
        self.assertFalse(self.jobs())

if __name__=='__main__': unittest.main()
