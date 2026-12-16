"""Run separately with the studio Python."""
import os,tempfile,unittest,json
from fastapi.testclient import TestClient
tmp=tempfile.TemporaryDirectory()
os.environ['DRAMA_DATA']=tmp.name
import main as m
client=TestClient(m.app)

class Versions(unittest.TestCase):
    def setUp(self):
        self.p=client.post('/api/save',json=dict(name='初稿',shots=[dict(id='1',files=[],file='')])).json()
        self.url='/api/versions/'+self.p['id']
    def save(self,label):
        self.p=client.post('/api/save',json=dict(self.p,name=label)).json()
    def restore(self,n):
        return client.post(self.url+'/'+str(n)+'/restore',json={'rev':self.p['rev']})
    def test_retention(self):
        client.post(self.url,json={'rev':1}).raise_for_status()
        for i in range(54): self.save(str(i))
        versions=client.get(self.url).json()
        self.assertEqual((len(versions),versions[-1]['rev'],versions[-1]['label']),(51,1,'手动保存'))
        self.assertEqual(self.restore(2).status_code,404)
        self.p=self.restore(1).json()
        self.assertEqual(self.p['name'],'初稿')
        self.assertEqual(self.p['rev'],56)
        self.assertEqual(self.restore(55).json()['name'],'53')
    def test_conflicts(self):
        self.save('第二版')
        self.assertEqual(client.post(self.url+'/1/restore',json={'rev':1}).status_code,409)
        self.assertEqual(client.post('/api/save',json=dict(self.p,rev=1)).status_code,409)
        self.assertEqual(len(client.get(self.url).json()),1)
        with m.db() as c:
            c.execute("insert into jobs(id,project,shot,kind,state,args) values(?,?,'1','image','paused','{}')",(m.uid(),self.p['id']))
        self.assertEqual(self.restore(1).status_code,409)
    def test_restore_not_readopted(self):
        self.save('出图后')
        with m.db() as c:
            c.executemany("insert into jobs(id,project,shot,kind,state,args,result) values(?,?,'1',?,'done','{}',?)",
                [('a',self.p['id'],'image',json.dumps('a.png')),('b',self.p['id'],'wan',json.dumps('b.mp4'))])
        shot=self.restore(1).json()['shots'][0]
        self.assertEqual(shot,dict(id='1',files=['a.png'],file='',reviewedClips=['b']))

if __name__=='__main__':unittest.main()
