import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import ai_engine
from slide_turbo import validate_deck
from slide_resilience import make_cache_key
from slide_engine import presentation_planner as planner


def deck(n=8):
    return {'slides': [{'title': f'Mavzu qismi {i+1}', 'subtitle': 'Qisqa tushuntirish',
                        'definition': 'Mavzuning mazmuni aniq tushuntiriladi.',
                        'points': [{'title':'Birinchi fikr','text':'Birinchi mexanizm izohlanadi.'},
                                   {'title':'Ikkinchi fikr','text':'Ikkinchi mexanizm izohlanadi.'}],
                        'example':'Aniq misol orqali tushuntirish.',
                        'conclusion':'Asosiy tushunchani umumlashtirish.'} for i in range(n)]}


class SlideTurboTests(unittest.TestCase):
    def test_counts(self):
        for n in (3, 8, 20):
            slides = validate_deck(deck(n), n)['slides']
            self.assertEqual([s['slide_num'] for s in slides], list(range(1,n+1)))
            self.assertTrue(all(s['visual_policy'] == 'local' for s in slides))

    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):
            validate_deck(deck(7), 8)

    def test_reject_duplicate(self):
        d=deck(); d['slides'][1]['title']=d['slides'][0]['title']
        with self.assertRaises(ValueError):
            validate_deck(d,8)

    def test_reject_invalid_points(self):
        d=deck(); d['slides'][0]['points']=[]
        with self.assertRaises(ValueError):
            validate_deck(d,8)

    def test_single_generation_call_and_modes(self):
        def fake(*args, **kw):
            return kw['validator'](deck()), 'Mock', ''
        with patch.object(ai_engine, 'call_ai_json', side_effect=fake) as call, patch.object(ai_engine,'fetch_wiki_image',side_effect=AssertionError('network image search')):
            for mode, budget in [('fast',45),('pro',75)]:
                call.reset_mock()
                data,provider,err = ai_engine.generate_slides_content('Test topic',generation_mode=mode)
                self.assertFalse(err); self.assertEqual(len(data['slides']),8)
                call.assert_called_once()
                self.assertEqual(call.call_args.kwargs['time_budget'],budget)

    def test_error_no_second_generation(self):
        with patch.object(ai_engine,'call_ai_json',return_value=(None,'','Test timeout')) as call:
            self.assertEqual(ai_engine.generate_slides_content('Test topic')[2],'Test timeout')
            call.assert_called_once()

    def test_cache_modes_and_source(self):
        keys=[make_cache_key('test',8,'uz','talabalar','maruza',src,generation_mode=mode) for src,mode in [('','fast'),('','pro'),('source','fast')]]
        self.assertEqual(len(set(keys)),3)

    def test_planner_local_images_no_network(self):
        slides=validate_deck(deck(),8)['slides']
        with tempfile.TemporaryDirectory() as tmp, patch.object(planner,'IMG_CACHE_DIR',Path(tmp)), patch.object(planner.urllib.request,'urlopen',side_effect=AssertionError('network access')), patch.object(ai_engine,'fetch_wiki_image',side_effect=AssertionError('network access')):
            planned=planner.plan_slide_slots(slides,topic='Test')
            self.assertEqual(len(planned),8)
            for s in planned:
                self.assertTrue(Path(s['IMAGE_PATH']).is_file())

if __name__=='__main__': unittest.main()
