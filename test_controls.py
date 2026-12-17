import asyncio
from test_batch import BatchTests,m,client,patch
import unittest

class QueueTests(unittest.TestCase):
    setUp=BatchTests.setUp
    create=BatchTests.create
    submit=BatchTests.submit
    jobs=BatchTests.jobs
    def action(self,action):
        ref=self.jobs()[0]['args']['batch']
        return client.post(self.url.replace('/jobs/','/batches/')+'/'+ref+'/'+action)
    def test_pause_during_current(self):
        self.create()
        self.submit()
        def running(*args):
            self.assertEqual(self.action('pause').json(),2)
            return 'result'
        with patch.object(m,'execute',running):
            self.assertTrue(m.step())
        self.assertFalse(m.step())
        self.assertEqual([j['state'] for j in self.jobs()],['done','paused','paused'])
        async def restart():
            async with m.lifespan(m.app):
                self.assertEqual(self.jobs()[1]['state'],'paused')
        asyncio.run(restart())
        self.assertEqual(self.submit().status_code,409)
        self.assertEqual(self.action('resume').json(),2)
        self.assertEqual(self.action('pause').json(),2)
        self.assertEqual(self.action('cancel').json(),2)
        self.assertEqual(self.action('resume').json(),0)
    def test_retry_only_failed(self):
        self.create()
        self.submit()
        client.post('/api/change/'+self.jobs()[2]['id'],json={'action':'cancel'})
        with patch.object(m,'execute',side_effect=['done',ValueError('test')]):
            while m.step(): pass
        self.assertEqual(self.action('retry').json(),1)
        self.assertEqual(self.action('retry').json(),0)
        self.assertEqual([j['state'] for j in self.jobs()],['done','queued','cancelled'])
        self.assertEqual(self.action('pause').json(),1)
        self.assertEqual(client.post('/api/change/'+self.jobs()[2]['id'],json={'action':'retry'}).status_code,409)
        self.action('cancel')
    def test_continue_cancelled(self):
        self.create()
        self.submit()
        with patch.object(m,'execute',side_effect=['kept',ValueError('offline')]):
            self.assertTrue(m.step())
            self.assertTrue(m.step())
        self.assertEqual(self.action('continue').status_code,409)
        self.assertEqual(self.action('cancel').json(),1)
        original=self.jobs()
        self.assertEqual(self.action('continue').json(),2)
        restored=self.jobs()
        self.assertEqual([j['state'] for j in restored],['done','queued','queued'])
        self.assertEqual(restored[0]['result'],'kept')
        self.assertEqual([(j['id'],j['args']) for j in original],[(j['id'],j['args']) for j in restored])
        self.assertEqual(self.action('continue').status_code,409)
        self.action('cancel')

    def test_bad_action(self):
        self.create()
        self.submit()
        self.assertEqual(self.action('unknown').status_code,400)
        self.assertEqual(client.post('/api/change/'+self.jobs()[0]['id'],json={'action':'oops'}).status_code,400)
        self.action('cancel')

if __name__=='__main__':unittest.main()
