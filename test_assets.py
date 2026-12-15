import unittest
from engines import Script, reconcile_assets

class AssetTests(unittest.TestCase):
    def test_missing_and_repeated_references(self):
        shot=dict(scene=' 门口 ',cast=[' Lin ','lin','小林','小林',' '],view='中景',prompt='等车',line='',duration=3)
        obj=Script(script='雨天',people=[dict(name='Lin',look='蓝衣')],places=[],
                   shots=[shot,shot,{**shot,'scene':''}])
        data=reconcile_assets(obj)
        self.assertEqual(data['shots'][0]['cast'],['Lin','小林'])
        self.assertEqual(data['people'],[dict(name='Lin',look='蓝衣'),dict(name='小林',look='')])
        self.assertEqual(data['places'],[dict(name='门口',look='')])
        self.assertEqual(len(data['warnings']),3)
        self.assertEqual(len(data['shots']),3)

    def test_exact_names(self):
        obj=Script(script='夜景',people=[],places=[dict(name='街道',look='雨夜')],
                   shots=[dict(scene='街道',cast=[],view='远景',prompt='街道',line='',duration=3)])
        expected=obj.model_dump()
        self.assertEqual(reconcile_assets(obj),expected)

if __name__=='__main__': unittest.main()
