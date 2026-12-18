"""Server-authoritative classroom games. No AI or extra dependencies required."""
import math
import secrets
import threading
import time
import random

LOCK = threading.RLock()
ROOMS = {}
TEAMS = ['Yashil', 'Binafsha', 'Ko‘k', 'Oltin']
MODES = ('classic', 'race', 'territory')
TTL = 4 * 3600


def questions(raw):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 60:
        raise ValueError('1–60 ta savol kiriting.')
    out = []
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f'{i+1}-savol: noto‘g‘ri format.')
        q = str(item.get('q') or item.get('question') or '').strip()
        opts = item.get('options')
        a = item.get('answer', item.get('correct_index'))
        if not q or len(q) > 1000 or not isinstance(opts, list) or not 2 <= len(opts) <= 8:
            raise ValueError(f'{i+1}-savol: savol va 2–8 ta variant kerak.')
        opts = [str(x).strip() for x in opts]
        if any(not x or len(x)>300 for x in opts) or len({x.casefold() for x in opts})!=len(opts):
            raise ValueError(f'{i+1}-savol: variantlar bo‘sh yoki takroriy.')
        if isinstance(a, str):
            a = a.strip()
            if a.upper() in tuple('ABCDEFGH'): a = ord(a.upper())-65
            elif a in opts: a = opts.index(a)
            elif a.isdigit(): a = int(a)
        if type(a) is not int or not 0<=a<len(opts):
            raise ValueError(f'{i+1}-savol: javob variantlarga mos emas.')
        order = list(range(len(opts))); random.SystemRandom().shuffle(order)
        out.append(dict(q=q, options=[opts[j] for j in order], answer=order.index(a)))
    return out


def clean_rooms(now):
    for code in list(ROOMS):
        if now-ROOMS[code]['touched']>TTL: del ROOMS[code]


def create(b):
    qs=questions(b.get('questions'))
    mode=b.get('mode','classic')
    if mode not in MODES: raise ValueError('O‘yin rejimi noto‘g‘ri.')
    seconds=b.get('seconds',20); count=b.get('teams',4)
    if type(seconds) is not int or not 10<=seconds<=90: raise ValueError('Vaqt 10–90 soniya.')
    if type(count) is not int or not 2<=count<=4: raise ValueError('2–4 ta jamoa tanlang.')
    if mode=='territory' and len(qs)<3: raise ValueError('Hududlar uchun kamida 3 ta savol kerak.')
    now=time.monotonic(); clean_rooms(now)
    if len(ROOMS)>=100: raise ValueError('Server band, keyinroq urining.')
    code=str(secrets.randbelow(900000)+100000)
    while code in ROOMS: code=str(secrets.randbelow(900000)+100000)
    token=secrets.token_urlsafe(32)
    ROOMS[code]=dict(code=code,host=token,topic=str(b.get('topic') or 'Guruh viktorinasi')[:120],mode=mode,
        seconds=seconds,teams=count,qs=qs,players={},phase='lobby',round=-1,start=0,end=0,
        touched=now,tiles=[-1]*16,team_score=[0]*count,claim=None,round_scores=[0]*count,
        automatic=b.get('automatic') is True,review_until=0)
    return dict(code=code,token=token)


def get_room(b):
    clean_rooms(time.monotonic())
    r=ROOMS.get(str(b.get('code','')))
    if not r: raise ValueError('Xona topilmadi yoki server qayta ishga tushgan.')
    return r


def is_host(r,b): return secrets.compare_digest(str(b.get('token','')),r['host'])


def player(r,b):
    p=r['players'].get(str(b.get('token','')))
    if p is None: raise PermissionError('Avval xonaga qo‘shiling.')
    return p


def start_round(r,now):
    if r['round']+1>=len(r['qs']):
        r['phase']='finished'; return
    r['round']+=1; r['phase']='question'; r['start']=now; r['end']=now+r['seconds']; r['claim']=None


def valid_tiles(r,team):
    free=[i for i,x in enumerate(r['tiles']) if x==-1]
    owned=[i for i,x in enumerate(r['tiles']) if x==team]
    adjacent=[i for i in free if any(abs(i//4-j//4)+abs(i%4-j%4)==1 for j in owned)]
    return adjacent or free


def close_round(r,now):
    if r['phase']!='question': return
    k=r['round']; r['phase']='review'; r['review_until']=now+8
    if r['mode']=='classic': return
    averages=[]
    for t in range(r['teams']):
        members=[p for p in r['players'].values() if p['team']==t]
        pts=sum(p['answers'].get(k,{}).get('points',0) for p in members)
        avg=round(pts/len(members)) if members else 0
        averages.append(avg); r['team_score'][t]+=avg
    r['round_scores']=averages
    if r['mode']=='territory' and max(averages)>0 and -1 in r['tiles']:
        # Highest average earns the right to choose a tile; ties rotate by round.
        best=max(range(r['teams']),key=lambda t:(averages[t],-((t-k)%r['teams'])))
        r['claim']=best; r['review_until']=now+15


def claim_tile(r,tile):
    t=r['claim']
    if t is None or type(tile) is not int or tile not in valid_tiles(r,t):
        raise ValueError('Bu hududni egallab bo‘lmaydi.')
    r['tiles'][tile]=t; r['claim']=None; r['review_until']=time.monotonic()+5


def tick(r,now):
    if r['phase']=='question' and now>=r['end']: close_round(r,now)
    if r['phase']=='review' and now>=r['review_until']:
        if r['claim'] is not None: claim_tile(r,valid_tiles(r,r['claim'])[0])
        elif r['automatic']: start_round(r,now)


def view(r,b):
    host=is_host(r,b); p=None if host else player(r,b)
    now=time.monotonic(); tick(r,now); k=r['round']; phase=r['phase']
    data=dict(code=r['code'],topic=r['topic'],mode=r['mode'],phase=phase,round=k,total=len(r['qs']),seconds=r['seconds'],
        remaining=max(0,math.ceil(r['end']-now)) if phase=='question' else max(0,math.ceil(r['review_until']-now)) if phase=='review' else 0,
        host=host,players=[dict(name=x['name'],team=x['team']) for x in r['players'].values()],
        answered=sum(k in x['answers'] for x in r['players'].values()),automatic=r['automatic'])
    if k>=0:
        q=r['qs'][k]; data['question']={key:q[key] for key in ('q','options')}
        if phase in ('review','finished'): data['correct']=q['answer']
    if p is not None:
        data['me']=dict(name=p['name'],team=p['team'],score=p['score'],answered=k in p['answers'])
        if phase in ('review','finished'): data['me']['last']=p['answers'].get(k)
        if phase=='question': data['me']['score']=p['score']-p['answers'].get(k,{}).get('points',0)
    if phase!='question':
        data['board']=sorted([dict(name=x['name'],score=x['score'],correct=x['correct'],team=x['team']) for x in r['players'].values()],key=lambda x:-x['score'])
    if r['mode']!='classic':
        data['teams']=[dict(name=TEAMS[t],score=r['team_score'][t],round_score=r['round_scores'][t],tiles=r['tiles'].count(t)) for t in range(r['teams'])]
    if r['mode']=='territory':
        data['tiles']=r['tiles'][:]; data['claim']=r['claim']
        if phase=='review' and r['claim'] is not None and (host or p is not None and p['team']==r['claim']):
            data['choices']=valid_tiles(r,r['claim'])
    return data


def dispatch(action,b):
    if not isinstance(b,dict): raise ValueError('JSON obyekt kerak.')
    with LOCK:
        if action=='create': return create(b)
        r=get_room(b); now=time.monotonic()
        if action=='join':
            if r['phase']!='lobby': raise ValueError('O‘yin boshlangan.')
            name=' '.join(str(b.get('name','')).split())[:32]
            if not name or len(r['players'])>=100 or any(p['name'].casefold()==name.casefold() for p in r['players'].values()): raise ValueError('Ism bo‘sh, band yoki xona to‘lgan.')
            token=secrets.token_urlsafe(32)
            team=min(range(r['teams']),key=lambda t:sum(p['team']==t for p in r['players'].values())) if r['mode']!='classic' else -1
            r['players'][token]=dict(name=name,team=team,score=0,correct=0,answers={}); r['touched']=now
            return dict(token=token,code=r['code'])
        host=is_host(r,b); p=None if host else player(r,b)
        r['touched']=now; tick(r,now)
        if action=='state': return view(r,b)
        if b.get('round')!=r['round']: raise ValueError('Savol o‘zgargan. Yangilab qayta urining.')
        if action=='answer':
            if host or r['phase']!='question': raise ValueError('Javob qabul qilish yopilgan.')
            k=r['round']; choice=b.get('choice')
            if type(choice) is not int or not 0<=choice<len(r['qs'][k]['options']): raise ValueError('Variant noto‘g‘ri.')
            if k not in p['answers']:
                correct=choice==r['qs'][k]['answer']; pts=round(100+100*max(0,1-(now-r['start'])/r['seconds'])) if correct else 0
                p['answers'][k]=dict(choice=choice,points=pts,correct=correct); p['score']+=pts; p['correct']+=int(correct)
            if all(k in x['answers'] for x in r['players'].values()): close_round(r,now)
            return dict(received=True)
        if action=='claim':
            if r['phase']!='review' or r['claim'] is None or not(host or p['team']==r['claim']): raise PermissionError('Bu jamoaning navbati emas.')
            claim_tile(r,b.get('tile')); return dict(ok=True)
        if not host: raise PermissionError('Faqat boshlovchi boshqaradi.')
        if action=='next':
            if r['phase'] not in ('lobby','review') or r['claim'] is not None: raise ValueError('Avval raundni yakunlang va hududni tanlang.')
            if not r['players']: raise ValueError('Avval ishtirokchilar qo‘shilsin.')
            if r['mode']!='classic' and len(r['players'])<2: raise ValueError('Jamoaviy o‘yin uchun kamida 2 ishtirokchi.')
            start_round(r,now)
        elif action=='reveal' and r['phase']=='question': close_round(r,now)
        elif action=='finish' and r['phase'] in ('lobby','review','question'):
            if r['phase']=='question': close_round(r,now)
            if r['claim'] is not None: claim_tile(r,valid_tiles(r,r['claim'])[0])
            r['phase']='finished'
        else: raise ValueError('Amal mavjud emas.')
        return dict(ok=True)
