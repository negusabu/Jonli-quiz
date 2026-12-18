"""Shared screen arena. The phone multiplayer APIs have separate room stores."""
from copy import deepcopy
from uuid import uuid4
from time import time

BOARD = {"jeopardy", "auction"}
MODES = BOARD | {"millionaire", "bomb", "kahoot", "classic_test"}


def prepare(data, mode):
    """Translate board and list formats without modifying library items."""
    if mode not in MODES or not isinstance(data, dict):
        raise ValueError("O‘yin turi yoki material noto‘g‘ri.")
    groups = data.get("categories") or [{"questions": data.get("questions")}]
    if not isinstance(groups, list):
        raise ValueError("Kategoriya noto‘g‘ri.")
    rows, columns = [], {}
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("questions"), list):
            raise ValueError("Savollar ro‘yxatini tekshiring.")
        for raw in group["questions"]:
            if not isinstance(raw, dict) or not str(raw.get("q") or "").strip():
                raise ValueError("Savol matni yo‘q.")
            q = deepcopy(raw)
            category = str(group.get("title") or q.get("category") or "Umumiy")
            column = columns.setdefault(category, [])
            options, answer = q.get("options"), q.get("answer")
            if options:
                if not isinstance(options, list) or not all(isinstance(x,str) and x.strip() for x in options):
                    raise ValueError("Javob variantlarini tekshiring.")
                if isinstance(answer, str):
                    if answer in options:
                        answer = options.index(answer)
                    elif len(answer)==1 and answer.upper() in ("A","B","C","D"):
                        answer = ord(answer.upper())-65
                if type(answer) is not int or not 0 <= answer < len(options):
                    raise ValueError("To‘g‘ri javobni tekshiring.")
                q["answer"] = answer
            elif not isinstance(answer,str) or not answer.strip():
                raise ValueError("Javob matni yo‘q.")
            else:
                q.pop("options", None)
            if type(q.get("points")) is not int or not 0 < q["points"] <= 10000000:
                q["points"] = 100*(len(column)+1) if mode in BOARD else 100
            q.update(category=category,used=False)
            rows.append(q)
            column.append(q)
    if not rows:
        raise ValueError("Kamida bitta savol kerak.")
    if mode in BOARD:
        return {"categories":[{"title":k,"questions":v} for k,v in columns.items()]}
    return {"questions":rows}


def arm(room):
    active = room["active"]
    active.pop("deadline", None)
    if not room.get("seconds") or active["show_answer"]:
        return
    if room["mode"] in BOARD and active["cat_idx"] is None:
        return
    key, _ = current(room)
    active["deadline"] = room["deadlines"].setdefault(key, time()+room["seconds"])


def start(room, mode, data, topic=None, seconds=0, names=None):
    material = prepare(data, mode)
    if type(seconds) is not int or not 0 <= seconds <= 120:
        raise ValueError("Taymer 0–120 soniya bo‘lishi kerak.")
    if names is not None:
        if not isinstance(names,list) or not names or not all(isinstance(n,str) and n.strip() for n in names):
            raise ValueError("Jamoa nomlarini kiriting.")
        if len({n.strip().casefold() for n in names})!=len(names):
            raise ValueError("Jamoa nomlari turlicha bo‘lsin.")
        room["teams"] = [{"name":n.strip(),"score":0} for n in names]
    room.update(seconds=seconds, deadlines={}, mode=mode, data=material, topic=topic or room["topic"],
                active={"cat_idx":None,"q_idx":None,"q_index":0,"show_answer":False},
                played={}, finished=False, revision=uuid4().hex)
    arm(room)
    for team in room["teams"]:
        team["score"]=0


def current(room):
    a, data = room["active"], room["data"]
    if room["mode"] in BOARD:
        c, i = a["cat_idx"], a["q_idx"]
        if c is None or i is None:
            raise ValueError("Katakni tanlang.")
        return f"{c}:{i}", data["categories"][c]["questions"][i]
    i = a["q_index"]
    return str(i), data["questions"][i]


def apply(room, body):
    act = body.get("action")
    if act == "load_quiz_data":
        start(room, body.get("mode",room["mode"]), body.get("data"), body.get("topic"),
              body.get("seconds",0), body.get("teams"))
        return
    if act == "set_mode":
        mode = body.get("mode")
        if mode != room["mode"] or room.get("finished"):
            start(room,mode,room["data"],seconds=room.get("seconds",0) if room.get("finished") else 0)
        return
    teams = room["teams"]
    if act == "set_teams":
        names = [str(n).strip() for n in body.get("teams",[]) if str(n).strip()]
        if not names:
            raise ValueError("Jamoa nomini kiriting.")
        start(room,room["mode"],room["data"],seconds=room.get("seconds",0),names=names)
        return
    if act == "update_score":
        i, delta = body.get("team_idx"),body.get("delta")
        if type(i) is int and 0 <= i < len(teams) and type(delta) is int:
            teams[i]["score"] += delta
        return
    if room.get("finished"):
        return
    board = room["mode"] in BOARD
    data, a, played = room["data"], room["active"], room["played"]
    if act == "select_jeopardy" and board:
        c, i = body.get("cat_idx"),body.get("q_idx")
        if (type(c) is not int or not 0 <= c < len(data["categories"]) or
                type(i) is not int or not 0 <= i < len(data["categories"][c]["questions"])):
            raise ValueError("Katak noto‘g‘ri.")
        if f"{c}:{i}" not in played and a["cat_idx"] is None:
            a.update(cat_idx=c,q_idx=i,show_answer=False)
            arm(room)
        return
    if act == "nav_index" and not board:
        i = body.get("index")
        if type(i) is int and 0 <= i < len(data["questions"]):
            a.update(q_index=i,show_answer=str(i) in played)
            arm(room)
        return
    if act == "finish" and not board:
        missing = next((i for i in range(len(data["questions"])) if str(i) not in played),None)
        if missing is None:
            room["finished"]=True
        else:
            a.update(q_index=missing,show_answer=False)
            arm(room)
        return
    key,q = current(room)
    if key not in played and not a["show_answer"] and a.get("deadline") and time() >= a["deadline"]:
        played[key] = {"choice":None,"team":len(played)%len(teams),"points":0,"expired":True}
        a.update(show_answer=True)
    if act == "timeout":
        return
    if act == "close_modal" and board:
        if a["show_answer"] and key not in played:
            played[key] = {"choice":None,"team":None,"points":0}
        q["used"] = key in played
        a.update(cat_idx=None,q_idx=None,show_answer=False)
        a.pop("deadline",None)
        room["finished"] = len(played)==sum(len(g["questions"]) for g in data["categories"])
        return
    if key in played:
        return
    if act == "show_answer":
        a["show_answer"]=True
        return
    team = len(played)%len(teams)
    choice = body.get("choice")
    if act == "answer" and not a["show_answer"]:
        if type(choice) is not int or not 0 <= choice < len(q.get("options",[])):
            raise ValueError("Javobni tekshiring.")
        right = choice == q["answer"]
    elif act == "award" and a["show_answer"]:
        team = body.get("team_idx")
        if team is not None and (type(team) is not int or not 0 <= team < len(teams)):
            raise ValueError("Jamoani tekshiring.")
        choice, right = None, team is not None
    else:
        raise ValueError("Savolni qaytadan oching.")
    points = q["points"] if right else 0
    if points:
        teams[team]["score"] += points
    played[key] = {"choice":choice,"team":team,"points":points}
    a["show_answer"]=True
