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
    def test_per_shot_policy(self):
        self.shots[0].update(take='hold',clip='unused.mp4')
        self.shots[1].update(take='pan',file='')
        self.shots[2].update(take='wan')
        p=client.post('/api/save',json=dict(name='test',shots=self.shots,people=[],places=[],style='',comicMode='quick')).json()
        self.url='/api/jobs/'+p['id']
        self.assertEqual(self.submit('episode').json(),3)
        jobs=self.jobs()
        self.assertEqual([(j['kind'],j['shot']) for j in jobs],[('image','1'),('wan','2'),('video','')])
        saved=client.get('/api/projects/'+p['id']).json()
        self.assertEqual(saved['shots'][0]['clip'],'unused.mp4')
        client.post('/api/batches/'+p['id']+'/'+jobs[0]['args']['batch']+'/cancel')

    def test_atomic(self):
        self.shots[-1]['prompt']=''
        self.create()
        self.assertEqual(self.submit().status_code,400)
        self.assertFalse(self.jobs())

    def test_episode_snapshot(self):
        self.shots[0].update(file='',files=[])
        self.shots[2]['locked']=True
        self.create()
        self.assertEqual(self.submit('episode').json(),4)
        jobs=self.jobs()
        self.assertEqual([j['kind'] for j in jobs],['image','wan','wan','video'])
        self.assertEqual(len({j['args']['batch'] for j in jobs}),1)
        def clip(args,key,*unused):
            self.assertTrue((m.MEDIA/args['file']).exists())
            (m.MEDIA/(key+'.mp4')).touch()
            return key+'.mp4'
        with patch.object(m.ai,'draw',return_value=Path('web/rain0.png').read_bytes()),patch.object(m.wan,'execute',clip):
            for _ in range(3): self.assertTrue(m.step())
        with patch.object(m.subprocess,'run') as run:
            run.return_value.returncode=0
            run.return_value.stdout=b'{"seconds":6,"frames":144}'
            self.assertTrue(m.step())
            final=self.jobs()[-1]
            self.assertEqual(final['state'],'done',final['error'])
            self.assertEqual(final['report']['frames'],144)
            shots=m.json.loads(run.call_args.kwargs['input'])
        self.assertEqual(shots[0]['file'],jobs[0]['id']+'.png')
        self.assertEqual(shots[1]['clip'],jobs[2]['id']+'.mp4')
        self.assertNotIn('clip',shots[2])
        p=client.get(self.url.replace('/jobs/','/projects/')).json()
        p['shots']=shots
        client.post('/api/save',json=p).raise_for_status()
        self.assertEqual(client.post(self.url,json=dict(kind='episode',rev=2)).json(),1)
        client.post('/api/change/'+self.jobs()[-1]['id'],json=dict(action='cancel'))

    def test_missing_locked(self):
        self.shots[-1].update(locked=True,file='')
        self.create()
        self.assertEqual(self.submit('episode').status_code,400)
        self.assertFalse(self.jobs())

    def test_failed_image_blocks_dependents(self):
        self.shots=self.shots[:1]
        self.shots[0].update(file='',files=[])
        self.create()
        self.assertEqual(self.submit('episode').json(),3)
        with patch.object(m.ai,'draw',side_effect=ValueError('failed')),patch.object(m.wan,'execute') as wan,patch.object(m.subprocess,'run') as render:
            while m.step(): pass
            wan.assert_not_called()
            render.assert_not_called()
        self.assertEqual([j['state'] for j in self.jobs()],['failed']*3)

if __name__=='__main__': unittest.main()
