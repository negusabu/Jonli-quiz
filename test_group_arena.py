import unittest
from concurrent.futures import ThreadPoolExecutor
import group_arena as g

Q=[dict(q=f'Savol {i}',options=['1','2','3','4'],answer='B') for i in range(5)]
class GroupTests(unittest.TestCase):
    def setUp(self): g.ROOMS.clear()
    def room(self,mode='classic',n=2,automatic=False):
        h=g.dispatch('create',dict(questions=Q,mode=mode,seconds=20,teams=2,automatic=automatic)); code=h['code']
        ps=[g.dispatch('join',dict(code=code,name=f'Talaba {i}')) for i in range(n)]
        return h,ps
    def state(self,who): return g.dispatch('state',who)
    def action(self,a,who,**kw): return g.dispatch(a,{**who,'round':self.state(who)['round'],**kw})
    def test_forty_students(self):
        h,ps=self.room('race',40); self.assertEqual([p['team'] for p in self.state(h)['players']].count(0),20)
        self.action('next',h); self.assertNotIn('correct',self.state(ps[0])); self.assertNotIn('board',self.state(h))
        idx=g.ROOMS[h['code']]['qs'][0]['answer']
        with ThreadPoolExecutor(max_workers=20) as ex: list(ex.map(lambda p:g.dispatch('answer',{**p,'round':0,'choice':idx}),ps))
        s=self.state(h); self.assertEqual(s['phase'],'review');self.assertEqual(s['answered'],40);self.assertTrue(all(p['correct']==1 for p in s['board'])); self.assertTrue(all(t['score']>0 for t in s['teams']))
    def test_duplicate_and_stale(self):
        h,ps=self.room();self.action('next',h);idx=g.ROOMS[h['code']]['qs'][0]['answer'];self.action('answer',ps[0],choice=idx);self.action('answer',ps[0],choice=idx); self.assertEqual(g.ROOMS[h['code']]['players'][ps[0]['token']]['correct'],1)
        self.action('reveal',h);self.action('next',h)
        with self.assertRaises(ValueError):g.dispatch('answer',{**ps[1],'round':0,'choice':idx})
    def test_host_permission(self):
        h,ps=self.room()
        with self.assertRaises(PermissionError):self.action('next',ps[0])
        with self.assertRaises(PermissionError):g.dispatch('state',dict(code=h['code'],token='bad'))
    def test_territory(self):
        h,ps=self.room('territory');self.action('next',h);idx=g.ROOMS[h['code']]['qs'][0]['answer'];self.action('answer',ps[0],choice=idx);self.action('answer',ps[1],choice=(idx+1)%4);self.assertEqual(self.state(ps[0])['claim'],0)
        with self.assertRaises(PermissionError):self.action('claim',ps[1],tile=5)
        self.action('claim',ps[0],tile=5);self.assertEqual(self.state(h)['tiles'][5],0);self.action('next',h);idx=g.ROOMS[h['code']]['qs'][1]['answer'];self.action('answer',ps[0],choice=idx);self.action('answer',ps[1],choice=(idx+1)%4);self.assertEqual(set(self.state(ps[0])['choices']),{1,4,6,9})
    def test_timer(self):
        h,ps=self.room(automatic=True);self.action('next',h);r=g.ROOMS[h['code']];r['end']=0;self.assertEqual(self.state(h)['phase'],'review');r['review_until']=0;self.assertEqual(self.state(h)['round'],1)
    def test_input(self):
        with self.assertRaises(ValueError):g.dispatch('create',dict(questions=[dict(q='x',options=['a']*4,answer=0)]))
        with self.assertRaises(ValueError):g.dispatch('create',dict(questions=Q,seconds=0))
    def test_finish(self):
        h,ps=self.room();self.action('next',h);self.action('finish',h);self.assertEqual(self.state(ps[0])['phase'],'finished')
    def test_no_late_join(self):
        h,ps=self.room();self.action('next',h)
        with self.assertRaises(ValueError):g.dispatch('join',dict(code=h['code'],name='new'))
if __name__=='__main__':unittest.main()
