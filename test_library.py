import os,tempfile,unittest,json
from fastapi.testclient import TestClient
tmp=tempfile.TemporaryDirectory()
os.environ['DRAMA_DATA']=tmp.name
import main as m

class Library(unittest.TestCase):
    def test_summary(self):
        client=TestClient(m.app)
        p=client.post('/api/save',json=dict(name='测试',shots=[],text='private')).json()
        names=[m.uid()+'.mp4' for _ in range(2)]
        (m.MEDIA/names[0]).write_bytes(b'x')
        with m.db() as c:
            for name in names:
                c.execute("insert into jobs(id,project,state,kind,result) values(?,?,'done','video',?)",
                          (m.uid(),p['id'],json.dumps(name)))
            for state in ('running','queued','paused','failed'):
                c.execute("insert into jobs(id,project,state,kind) values(?,?,?,'image')",(m.uid(),p['id'],state))
        rows=client.get('/api/library').json()
        self.assertEqual(rows[0]['video'],names[0])
        self.assertEqual(rows[0]['active'],2)
        self.assertEqual(rows[0]['paused'],1)
        self.assertNotIn('private',str(rows))

if __name__=='__main__':unittest.main()
