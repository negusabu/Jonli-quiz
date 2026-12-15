import copy
import json
import unittest
from collections import Counter
from unittest.mock import patch
import ai_engine
from quiz_quality import validate_quiz, quiz_prompt


def question(i):
    return {'q': f'{i} soniga 2 qo‘shilsa nechchi bo‘ladi?', 'options': [str(i+2), str(i+3), str(i+4), str(i+5)], 'answer': 0, 'explanation': f'{i} + 2 = {i+2}.'}


def data(n):
    return {'questions': [question(i) for i in range(1,n+1)]}


class QuizTests(unittest.TestCase):
    def test_balanced_all_sizes(self):
        for n in range(5,26):
            for _ in range(20):
                qs=validate_quiz(data(n),'classic_test',n)['questions']
                positions=[q['answer'] for q in qs]
                counts=Counter(positions)
                self.assertLessEqual(max(counts.values())-min(counts.values()),1)
                self.assertFalse(any(a==b==c for a,b,c in zip(positions,positions[1:],positions[2:])))
                self.assertEqual([q['options'][q['answer']] for q in qs],[str(i+2) for i in range(1,n+1)])
    def test_categories(self):
        src={'categories':[{'title':f'{i+1}-kategoriya','questions':[question(j) for j in range(i*5+1,i*5+6)]} for i in range(4)]}
        for mode in ('jeopardy','auction'):
            out=validate_quiz(src,mode,20)
            qs=[q for c in out['categories'] for q in c['questions']]
            self.assertEqual(Counter(q['options'].index(q['answer']) for q in qs),{0:5,1:5,2:5,3:5})
            self.assertEqual([q['points'] for q in out['categories'][0]['questions']],[100,200,300,400,500])
            self.assertEqual([q['answer'] for q in qs],[str(i+2) for i in range(1,21)])
    def test_other_modes(self):
        for mode in ('millionaire','kahoot','classic_test'):
            out=validate_quiz(data(10),mode,10)['questions']
            self.assertEqual(len(out),10)
            if mode=='millionaire': self.assertEqual(out[-1]['level'],10)
        qs=[{'q':f'{i} ga 1 qo‘shing','answer':str(i+1)} for i in range(6)]
        self.assertEqual(validate_quiz({'questions':qs},'bomb',6)['questions'],qs)
    def test_bad_inputs(self):
        changes=[('answer',99),('answer',True),('answer','no match'),('options',['a','a','b','c']),('options',['a','b','c']),('q',''),('q','Октябрь savol'),('explanation',''),('q','Koreys 어 matni')]
        for field,value in changes:
            x=data(5);x['questions'][0][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError): validate_quiz(x,'classic_test',5)
        with self.assertRaises(ValueError): validate_quiz(data(4),'classic_test',5)
        x=data(5);x['questions'][1]['q']=x['questions'][0]['q']+'!'
        with self.assertRaises(ValueError): validate_quiz(x,'classic_test',5)
    def test_legacy_numeric_text(self):
        x=data(5);x['questions'][0]['answer']='3'
        q=validate_quiz(x,'classic_test',5)['questions'][0]
        self.assertEqual(q['options'][q['answer']],'3')
    def test_prompt_source(self):
        prompt,system=quiz_prompt('classic_test','Tarix',10,'oson','uz','Manba matni')
        self.assertIn('Manba matni',prompt)
        self.assertIn('only facts supported',system)
    def test_provider_fallback(self):
        calls=[]
        def mock_post(url,payload,headers,timeout):
            calls.append(url)
            if 'googleapis' in url:
                return {'candidates':[{'content':{'parts':[{'text':json.dumps(data(4))}]}}]}
            return {'choices':[{'message':{'content':json.dumps(data(5))}}]}
        with patch.object(ai_engine,'get_settings',return_value={'primary_ai':'auto','gemini_model':ai_engine.ACTIVE_GEMINI_DEFAULT}),patch.object(ai_engine,'_get_api_key',side_effect=lambda key,*args: 'mock' if key!='GROQ_API_KEY' else ''),patch.object(ai_engine,'_post_json',side_effect=mock_post):
            result,provider,err=ai_engine.generate_quiz_content('classic_test','Matematika',5)
        self.assertEqual(err,'');self.assertIn('OpenRouter',provider);self.assertEqual(len(result['questions']),5);self.assertEqual(len(calls),2)
    def test_all_bad(self):
        with patch.object(ai_engine,'get_settings',return_value={'primary_ai':'auto'}),patch.object(ai_engine,'_get_api_key',return_value='mock'),patch.object(ai_engine,'_post_json',return_value={'choices':[{'message':{'content':'{}'}}]}):
            result,provider,err=ai_engine.generate_quiz_content('classic_test','Matematika',5)
        self.assertIsNone(result);self.assertTrue(err)

if __name__=='__main__': unittest.main(verbosity=2)
