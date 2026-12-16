import unittest
from unittest.mock import patch
import preflight,engines,wan

class Preflight(unittest.TestCase):
    def test_skip_dependencies(self):
        with patch.object(engines,'call',side_effect=AssertionError('unexpected call')):
            self.assertEqual(preflight.check('absent',False,False,False,False),[])

    def test_missing_only_required(self):
        def info(url):
            node=url.split('/')[-1]
            return {node:{'input':{'required':{k:[[]] for k in ['clip_name','vae_name','unet_name']}}}}
        with patch.object(engines,'call',side_effect=info) as fetch:
            self.assertEqual(len(preflight.missing(True,True)),6)
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(set(preflight.missing(False,True)),{w[1] for w in wan.WEIGHTS})
            self.assertNotIn(wan.WEIGHTS[0][1],preflight.missing(True,False))

    def test_missing_runtime(self):
        self.assertTrue(preflight.check('missing-env.exe',False,False,True,False))

if __name__=='__main__':unittest.main()
