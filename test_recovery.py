import unittest
from unittest.mock import patch
import httpx
import engines as ai

class RecoveryTests(unittest.TestCase):
    def simulate(self,queue,finish_at=None):
        now=[0]
        calls=[]
        def respond(url):
            calls.append(url)
            if url.endswith('/queue'): return queue
            if finish_at and len(calls)>=finish_at: return {'abc':{'outputs':{}}}
            return {}
        def advance(seconds): now[0]+=seconds
        with patch.object(ai,'call',respond),patch.object(ai.time,'sleep',advance),patch.object(ai.time,'monotonic',lambda:now[0]):
            return ai.wait_history('abc',40)
    def test_pending(self):
        self.assertEqual(self.simulate(dict(queue_pending=[[1,'abc']],queue_running=[]),11),{'outputs':{}})
    def test_timeout_preserves_id(self):
        with self.assertRaisesRegex(RuntimeError,'原任务编号'):
            self.simulate(dict(queue_pending=[],queue_running=[[1,'abc']]))
    def test_disappeared(self):
        with self.assertRaises(ai.LostPrompt):
            self.simulate(dict(queue_pending=[[1,'other']],queue_running=[]))
    def test_race(self):
        self.assertEqual(self.simulate(dict(queue_pending=[],queue_running=[]),9),{'outputs':{}})
    def test_network(self):
        with patch.object(ai,'call',side_effect=httpx.ConnectError('offline')),patch.object(ai,'wait_for_service',return_value=False):
            with self.assertRaisesRegex(RuntimeError,'原编号'):
                ai.wait_history('abc',10)
if __name__=='__main__':unittest.main()
