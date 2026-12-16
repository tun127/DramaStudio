import json,sqlite3,tempfile,unittest,zipfile
from pathlib import Path
import library_backup as lib

class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.data=self.root/'data'
        (self.data/'media').mkdir(parents=True)
        self.db=self.data/'studio.sqlite'
        c=sqlite3.connect(self.db)
        c.executescript("""create table projects(id text);
                         insert into projects values('demo');
                         create table jobs(state text);
                         insert into jobs values('done');""")
        c.close()
        self.picture='media/'+'f'*32+'.png'
        (self.data/self.picture).write_bytes(b'example')
        (self.data/'media'/'skip.part').write_bytes(b'temporary')
    def test_roundtrip(self):
        report=lib.backup(self.data)
        self.assertEqual(report['media'],1)
        copy=self.root/'restored'
        self.assertEqual(lib.restore(report['path'],copy),dict(projects=1,jobs=1))
        self.assertEqual((copy/self.picture).read_bytes(),b'example')
        self.assertFalse((copy/'media'/'skip.part').exists())
        with self.assertRaises(ValueError):
            lib.restore(report['path'],self.data)
    def test_incomplete(self):
        c=sqlite3.connect(self.db)
        c.execute("update jobs set state='running'")
        c.commit()
        c.close()
        with self.assertRaises(ValueError):lib.backup(self.data)
    def test_malformed(self):
        report=lib.backup(self.data)
        for name in ('../other','media/'+'d'*32+'.png'):
            corrupt=self.root/'bad.zip'
            with zipfile.ZipFile(report['path']) as src,zipfile.ZipFile(corrupt,'w') as out:
                manifest=json.loads(src.read('manifest.json'))
                manifest['sha256'][name]=manifest['sha256'].pop(self.picture)
                out.writestr('studio.sqlite',src.read('studio.sqlite'))
                out.writestr(name,b'altered')
                out.writestr('manifest.json',json.dumps(manifest))
            with self.assertRaises(ValueError):lib.restore(corrupt,self.root/'bad')
            self.assertFalse((self.root/'bad').exists())
            self.assertFalse((self.root/'other').exists())
if __name__=='__main__':unittest.main()
