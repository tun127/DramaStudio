"""Queue contract tests. No model or project data required."""
import os,tempfile,unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
tmp=tempfile.TemporaryDirectory()
os.environ['DRAMA_DATA']=tmp.name
import main as m
import comic

class ComicTest(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(m.app)
        self.p=self.client.post('/api/save',json=dict(name='示例',text='故事',model='test',shots=[])).json()
        self.url='/api/jobs/'+self.p['id']
        self.panels=[comic.Panel(scene='海岛',picture='第%d幅'%i,narration='旁白%d'%i,motion='海浪') for i in range(4)]
    def submit(self,mode):
        return self.client.post(self.url,json=dict(rev=1,kind='comic',style='color',mode=mode))
    def test_modes(self):
        for mode,n in [('quick',0),('highlight',1),('full',4)]:
            self.assertEqual(self.submit(mode).json(),1)
            self.assertEqual(self.submit(mode).status_code,409)
            with patch.object(comic,'storyboard',side_effect=lambda args:comic.assemble(args,self.panels,'小船')):
                self.assertTrue(m.step())
            job=self.client.get(self.url).json()[0]
            key=job['result']['project']
            jobs=self.client.get('/api/jobs/'+key).json()[::-1]
            self.assertEqual([j['kind'] for j in jobs],['image']*4+['wan']*n+['video'])
            self.assertTrue(jobs[-1]['args']['voice'])
            self.assertEqual(self.client.get('/api/projects/'+self.p['id']).json(),self.p)
            self.client.post('/api/batches/'+key+'/'+jobs[0]['args']['batch']+'/cancel')
    def test_input_limits(self):
        req=dict(rev=1,kind='comic',style='color',mode='quick')
        for count in (0,5,24,True,'12'):
            self.assertEqual(self.client.post(self.url,json=dict(req,count=count)).status_code,400)
        with m.db() as c:
            c.execute('update projects set body=? where id=?',(m.dump(dict(self.p,text='雨'*1501)),self.p['id']))
        self.assertEqual(self.client.post(self.url,json=req).status_code,400)
        self.assertEqual(self.client.post(self.url,json=dict(req,count=8)).json(),1)
        job=self.client.get(self.url).json()[0]
        self.client.post('/api/change/'+job['id'],json=dict(action='cancel'))

    def test_failure(self):
        self.assertEqual(self.submit('bad').status_code,400)
        self.submit('quick')
        with patch.object(comic,'storyboard',side_effect=ValueError('offline')):
            self.assertTrue(m.step())
        self.assertEqual(self.client.get(self.url).json()[0]['state'],'failed')
        self.assertFalse(m.step())

if __name__=='__main__':unittest.main()
