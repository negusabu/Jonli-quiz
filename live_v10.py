"""Independent, in-memory live quiz engine for Jeo Quiz v10."""
import random
import re
import secrets
import threading
import time

_LOCK = threading.RLock()
_ROOMS = {}


def _clean_questions(data):
    if not isinstance(data, dict):
        return []
    raw = data.get('questions') or []
    if not isinstance(raw, list):
        return []
    result = []
    for q in raw[:100]:
        if not isinstance(q, dict):
            continue
        options = q.get('options')
        if not isinstance(options, list) or len(options) != 4:
            continue
        options = [str(x).strip()[:300] for x in options]
        if not all(options):
            continue
        a = q.get('answer')
        if isinstance(a, str):
            a = a.strip()
            if a.upper() in ('A', 'B', 'C', 'D'):
                a = ord(a.upper()) - 65
            elif a in options:
                a = options.index(a)
            elif a.isdigit():
                a = int(a)
        if isinstance(a, bool) or not isinstance(a, int) or not 0 <= a < 4:
            continue
        prompt = str(q.get('q') or q.get('question') or '').strip()[:1000]
        if prompt:
            result.append({'q': prompt, 'options': options, 'answer': a})
    return result


def create(topic, questions, seconds=20):
    items = _clean_questions({'questions': questions})
    if not items:
        raise ValueError('Kamida bitta to‘g‘ri formatdagi savol kerak.')
    try:
        seconds = int(seconds)
    except (TypeError, ValueError):
        seconds = 20
    seconds = max(10, min(60, seconds))
    with _LOCK:
        for _ in range(30):
            code = str(secrets.randbelow(900000) + 100000)
            if code not in _ROOMS:
                break
        else:
            raise ValueError('Xona kodi yaratilmadi.')
        host = secrets.token_urlsafe(32)
        _ROOMS[code] = {'code': code, 'host': host, 'topic': str(topic or 'Jonli viktorina')[:120],
                        'questions': items, 'seconds': seconds, 'players': {}, 'status': 'lobby',
                        'idx': -1, 'deadline': 0, 'started_at': 0, 'created_at': time.time()}
        return {'code': code, 'host_token': host}


def _get(code):
    code = str(code or '')
    room = _ROOMS.get(code)
    if not room:
        raise ValueError('Xona topilmadi.')
    return room


def _advance_status(room):
    if room['status'] == 'question' and time.time() >= room['deadline']:
        room['status'] = 'review'


def join(code, name):
    name = re.sub(r'\s+', ' ', str(name or '').strip())[:36]
    if not name:
        raise ValueError('Ismingizni kiriting.')
    with _LOCK:
        room = _get(code)
        if room['status'] != 'lobby':
            raise ValueError('O‘yin boshlangan. Yangi ishtirokchi qo‘shilmaydi.')
        if len(room['players']) >= 100:
            raise ValueError('Xona to‘lgan.')
        if any(p['name'].casefold() == name.casefold() for p in room['players'].values()):
            raise ValueError('Bu ism band. Boshqa ism kiriting.')
        token = secrets.token_urlsafe(32)
        room['players'][token] = {'name': name, 'score': 0, 'correct': 0, 'answers': {}}
        return {'player_token': token}


def control(code, token, action):
    with _LOCK:
        room = _get(code)
        if not secrets.compare_digest(str(token or ''), room['host']):
            raise PermissionError('O‘qituvchi ruxsati kerak.')
        _advance_status(room)
        if action == 'next':
            if room['status'] not in ('lobby', 'review'):
                raise ValueError('Avval savol vaqti tugashini kuting.')
            if room['idx'] + 1 >= len(room['questions']):
                room['status'] = 'finished'
            else:
                room['idx'] += 1
                room['status'] = 'question'
                room['started_at'] = time.time()
                room['deadline'] = room['started_at'] + room['seconds']
        elif action == 'reveal':
            if room['status'] != 'question':
                raise ValueError('Hozir ochiq savol yo‘q.')
            room['status'] = 'review'
        elif action == 'finish':
            room['status'] = 'finished'
        else:
            raise ValueError('Noma’lum amal.')
        return {'ok': True}


def answer(code, token, choice):
    with _LOCK:
        room = _get(code)
        _advance_status(room)
        player = room['players'].get(str(token or ''))
        if not player:
            raise PermissionError('Avval o‘yinga qo‘shiling.')
        if room['status'] != 'question':
            raise ValueError('Javob qabul qilish yopilgan.')
        idx = room['idx']
        if idx in player['answers']:
            raise ValueError('Bu savolga javob berilgansiz.')
        if isinstance(choice, bool) or not isinstance(choice, int) or not 0 <= choice < 4:
            raise ValueError('Javob A, B, C yoki D bo‘lishi kerak.')
        correct = choice == room['questions'][idx]['answer']
        elapsed = max(0, time.time() - room['started_at'])
        points = (100 + round(100 * max(0, 1 - elapsed / room['seconds']))) if correct else 0
        player['answers'][idx] = choice
        player['score'] += points
        player['correct'] += int(correct)
        return {'ok': True, 'received': True}  # Do not reveal correctness while question open.


def state(code, token=None):
    with _LOCK:
        room = _get(code)
        _advance_status(room)
        is_host = bool(token) and secrets.compare_digest(str(token), room['host'])
        player = room['players'].get(str(token or ''))
        if not (is_host or player):
            raise PermissionError('Xonaga kirish kerak.')
        idx = room['idx']
        q = room['questions'][idx] if idx >= 0 else None
        result = {'ok': True, 'code': room['code'], 'topic': room['topic'], 'status': room['status'],
                  'index': idx, 'total': len(room['questions']), 'seconds': room['seconds'],
                  'remaining': max(0, round(room['deadline'] - time.time(), 1)) if room['status'] == 'question' else 0,
                  'players_count': len(room['players']), 'is_host': is_host}
        if q:
            result['question'] = {'q': q['q'], 'options': q['options']}
            if room['status'] in ('review', 'finished'):
                result['correct_answer'] = q['answer']
        if player:
            result['me'] = {'name': player['name'], 'score': player['score'], 'correct': player['correct'],
                            'answered': idx in player['answers']}
        if is_host:
            result['answered_count'] = sum(idx in p['answers'] for p in room['players'].values())
        if room['status'] in ('review', 'finished') or is_host:
            result['leaderboard'] = sorted(
                ({'name': p['name'], 'score': p['score'], 'correct': p['correct']} for p in room['players'].values()),
                key=lambda p: (-p['score'], -p['correct'], p['name'].casefold()))
        return result
