import random
import inspect
import os
import re
import json
import time
import urllib.request
import urllib.parse
import urllib.error
from storage_manager import get_settings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ACTIVE_GEMINI_DEFAULT = "gemini-2.5-flash"
ACTIVE_GEMINI_FALLBACK = "gemini-2.5-pro"
DEPRECATED_GEMINI_PREFIXES = (
    "gemini-1.0",
    "gemini-1.5",
    "gemini-2.0",
    "gemini-pro",
    "gemini-flash",
    "gemini-exp",
)


def _load_dotenv_file():
    env_path = os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                key = k.strip()
                if key.startswith("export "):
                    key = key[7:].strip()
                val = v.strip().strip('"').strip("'").strip()
                if key and val and not os.environ.get(key):
                    os.environ[key] = val
    except Exception:
        pass


def _get_api_key(primary_name: str, *aliases: str) -> str:
    _load_dotenv_file()
    for name in (primary_name, *aliases):
        val = (os.environ.get(name) or "").strip().strip('"').strip("'")
        if val:
            return val
    return ""


def normalize_gemini_model(model_name: str) -> str:
    m = (model_name or "").strip()
    if m.startswith("models/"):
        m = m[len("models/"):]
    low = m.lower()
    if not low or any(low.startswith(p) for p in DEPRECATED_GEMINI_PREFIXES) or "lite" in low:
        return ACTIVE_GEMINI_DEFAULT
    return m


GEMINI_API_KEY = _get_api_key("GEMINI_API_KEY", "GOOGLE_API_KEY")
OPENROUTER_API_KEY = _get_api_key("OPENROUTER_API_KEY")
GROQ_API_KEY = _get_api_key("GROQ_API_KEY")

AI_USAGE_STATS = {
    "requests": 0,
    "estimated_tokens": 0,
    "last_provider": "Hali ishlatilmadi",
    "last_error": "",
    "last_gemini_error": "",
}

ECON_KEYWORDS = (
    "iqtisod", "moliya", "bank", "kredit", "bozor", "soliq", "byudjet",
    "inflyatsiya", "deflyatsiya", "yalpi", "yaim", "kapital", "foyda",
    "xarajat", "tannarx", "investitsiya", "valyuta", "savdo", "marketing",
    "menejment", "buxgalteriya", "audit", "ekonometrika", "mikroiqtisod",
    "makroiqtisod", "tadbirkor", "biznes", "narx", "talab", "taklif",
    "monopoliya", "raqobat", "fond", "aksiya", "obligatsiya", "lizing",
    "eksport", "import", "yalpi talab", "yalpi taklif", "economics", "finance"
)

ECON_LEAK_RE = re.compile(
    r"\b(?:UX\s*=\s*DX\s*\+\s*O['‘’]?X|Pc\s*=\s*s\s*\+\s*v|Sv\s*=\s*C\s*\+\s*v\s*\+\s*m|"
    r"AD\s*=\s*C\s*\+\s*I\s*\+\s*G\s*\+\s*NX|Yd\s*=\s*C\s*\+\s*I\s*\+\s*G\s*\+\s*NX|"
    r"F_ich|VP\s*=)\b",
    re.IGNORECASE,
)


def is_economics_topic(topic: str) -> bool:
    t = (topic or "").lower()
    return any(k in t for k in ECON_KEYWORDS)


def clean_non_econ_text(text: str, allow_econ: bool) -> str:
    if not text or allow_econ:
        return text
    cleaned = ECON_LEAK_RE.sub("", text)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;:-")
    return cleaned


def sanitize_payload(obj, allow_econ: bool):
    if isinstance(obj, str):
        return clean_non_econ_text(obj, allow_econ)
    if isinstance(obj, list):
        return [sanitize_payload(x, allow_econ) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitize_payload(v, allow_econ) for k, v in obj.items()}
    return obj


def get_ai_status() -> dict:
    gem = _get_api_key("GEMINI_API_KEY", "GOOGLE_API_KEY")
    orr = _get_api_key("OPENROUTER_API_KEY")
    grq = _get_api_key("GROQ_API_KEY")
    return {
        "gemini": bool(gem),
        "openrouter": bool(orr),
        "groq": bool(grq),
        "any_active": bool(gem or orr or grq),
        "gemini_models": [ACTIVE_GEMINI_DEFAULT, ACTIVE_GEMINI_FALLBACK],
        "stats": AI_USAGE_STATS,
    }


def extract_json_block(raw_text: str):
    if not raw_text:
        raise ValueError("AI bo'sh javob qaytardi")
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    start_obj = text.find("{")
    start_arr = text.find("[")
    starts = [i for i in (start_obj, start_arr) if i != -1]
    if not starts:
        raise ValueError("AI javobida JSON tuzilmasi topilmadi")
    start = min(starts)
    end_char = "}" if text[start] == "{" else "]"
    end = text.rfind(end_char)
    if end == -1 or end <= start:
        raise ValueError("AI JSON yakuni noto'g'ri")
    return json.loads(text[start : end + 1])


def _post_json(url: str, payload: dict, headers: dict, timeout: int = 45) -> dict:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as he:
        err_body = ""
        try:
            err_body = he.read().decode("utf-8", errors="replace")[:240]
        except Exception:
            pass
        raise RuntimeError(f"HTTP {he.code}: {err_body or he.reason}") from he


def _extract_gemini_text(res: dict) -> str:
    candidates = res.get("candidates") or []
    if not candidates:
        block = (res.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise ValueError(f"Gemini so'rovni blokladi: {block}")
        return ""
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    # Gemini 2.5 thinking modellarida avval thought=True part kelishi mumkin
    answer_parts = [
        p.get("text", "")
        for p in parts
        if isinstance(p, dict) and not p.get("thought") and p.get("text")
    ]
    if answer_parts:
        return "\n".join(answer_parts).strip()
    all_parts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
    return "\n".join(all_parts).strip()


def _humanize_error(err: Exception) -> str:
    msg = str(err)
    if "429" in msg:
        return "So'rovlar limiti (429) to'ldi, zaxira modelga o'tilmoqda"
    if "401" in msg or "403" in msg or "API_KEY_INVALID" in msg:
        return "API kalit noto'g'ri yoki ruxsat berilmagan"
    if "404" in msg:
        return "Tanlangan model topilmadi (404)"
    if "400" in msg:
        return f"So'rov formati xatosi (400): {msg[:90]}"
    if "503" in msg or "502" in msg:
        return "AI serveri vaqtincha band (503)"
    if "timed out" in msg.lower():
        return "AI javob berish vaqti tugadi"
    return msg[:140]


def call_ai_json(prompt, system_prompt="", max_tokens=4096, temperature=None, **kwargs):
    """
    Returns (parsed_json, provider_label, friendly_error)
    """
    settings = get_settings()
    primary = settings.get("primary_ai", "auto")
    full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
    temp_val = 0.4 if temperature is None else float(temperature)
    max_tok = max(2048, min(8192, int(max_tokens or 4096)))

    gemini_key = _get_api_key("GEMINI_API_KEY", "GOOGLE_API_KEY")
    openrouter_key = _get_api_key("OPENROUTER_API_KEY")
    groq_key = _get_api_key("GROQ_API_KEY")

    providers_order = ["gemini", "openrouter", "groq"]
    if primary in providers_order:
        providers_order.remove(primary)
        providers_order.insert(0, primary)

    errors = []

    for prov in providers_order:
        if prov == "gemini" and gemini_key:
            cfg_model = normalize_gemini_model(settings.get("gemini_model") or "")
            models = list(dict.fromkeys([cfg_model, ACTIVE_GEMINI_DEFAULT, ACTIVE_GEMINI_FALLBACK]))
            gemini_errs = []
            for model in models:
                try:
                    url = (
                        f"https://generativelanguage.googleapis.com/v1beta/models/"
                        f"{urllib.parse.quote(model, safe='-.')}:generateContent?key={urllib.parse.quote(gemini_key)}"
                    )
                    payload = {
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": temp_val,
                            "maxOutputTokens": max_tok,
                            "responseMimeType": "application/json",
                        },
                    }
                    if system_prompt:
                        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
                    res = _post_json(url, payload, {"Content-Type": "application/json"}, timeout=50)
                    text = _extract_gemini_text(res)
                    parsed = extract_json_block(text)
                    AI_USAGE_STATS["requests"] += 1
                    AI_USAGE_STATS["estimated_tokens"] += (len(full_prompt) + len(text)) // 4
                    AI_USAGE_STATS["last_provider"] = f"Gemini ({model})"
                    AI_USAGE_STATS["last_error"] = ""
                    AI_USAGE_STATS["last_gemini_error"] = ""
                    return parsed, f"Gemini ({model})", ""
                except Exception as e:
                    h_err = _humanize_error(e)
                    gemini_errs.append(f"{model}: {h_err}")
                    errors.append(f"Gemini/{model}: {h_err}")
            if gemini_errs:
                AI_USAGE_STATS["last_gemini_error"] = " | ".join(gemini_errs)

        elif prov == "openrouter" and openrouter_key:
            models = [
                settings.get("openrouter_model") or "openai/gpt-4o-mini",
                "openrouter/free",
            ]
            for model in dict.fromkeys(models):
                try:
                    url = "https://openrouter.ai/api/v1/chat/completions"
                    msgs = []
                    if system_prompt:
                        msgs.append({"role": "system", "content": system_prompt})
                    msgs.append({"role": "user", "content": prompt})
                    payload = {
                        "model": model,
                        "messages": msgs,
                        "temperature": temp_val,
                        "max_tokens": max_tok,
                    }
                    headers = {
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {openrouter_key}",
                        "HTTP-Referer": "https://jeopardy-viym.onrender.com",
                        "X-Title": "Jeo Quiz EdTech",
                    }
                    res = _post_json(url, payload, headers, timeout=45)
                    text = res["choices"][0]["message"]["content"]
                    parsed = extract_json_block(text)
                    AI_USAGE_STATS["requests"] += 1
                    AI_USAGE_STATS["estimated_tokens"] += (len(full_prompt) + len(text)) // 4
                    AI_USAGE_STATS["last_provider"] = f"OpenRouter ({model})"
                    AI_USAGE_STATS["last_error"] = ""
                    return parsed, f"OpenRouter ({model})", ""
                except Exception as e:
                    errors.append(f"OpenRouter/{model}: {_humanize_error(e)}")

        elif prov == "groq" and groq_key:
            models = [
                settings.get("groq_model") or "llama-3.3-70b-versatile",
                "llama-3.1-8b-instant",
            ]
            for model in dict.fromkeys(models):
                try:
                    url = "https://api.groq.com/openai/v1/chat/completions"
                    msgs = []
                    if system_prompt:
                        msgs.append({"role": "system", "content": system_prompt})
                    msgs.append({"role": "user", "content": prompt})
                    payload = {
                        "model": model,
                        "messages": msgs,
                        "temperature": temp_val,
                        "max_tokens": max_tok,
                    }
                    headers = {
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {groq_key}",
                        "User-Agent": "JeoQuizEdTech/2.0",
                    }
                    res = _post_json(url, payload, headers, timeout=45)
                    text = res["choices"][0]["message"]["content"]
                    parsed = extract_json_block(text)
                    AI_USAGE_STATS["requests"] += 1
                    AI_USAGE_STATS["estimated_tokens"] += (len(full_prompt) + len(text)) // 4
                    AI_USAGE_STATS["last_provider"] = f"Groq ({model})"
                    AI_USAGE_STATS["last_error"] = ""
                    return parsed, f"Groq ({model})", ""
                except Exception as e:
                    errors.append(f"Groq/{model}: {_humanize_error(e)}")

    if not (gemini_key or openrouter_key or groq_key):
        err_msg = "Serverda hech qanday AI kalit (GEMINI_API_KEY, OPENROUTER_API_KEY yoki GROQ_API_KEY) topilmadi."
    else:
        err_msg = "Barcha AI modellar band yoki xato qaytardi: " + " | ".join(errors[-3:])

    AI_USAGE_STATS["last_error"] = err_msg
    return None, "", err_msg


def fetch_wiki_image(query: str) -> str:
    if not query:
        return ""
    clean_q = re.sub(r"[^\w\s\-]", "", query).strip()
    if not clean_q:
        return ""
    for lang in ("en", "uz"):
        try:
            url = (
                f"https://{lang}.wikipedia.org/w/api.php?action=query&format=json"
                f"&generator=search&gsrsearch={urllib.parse.quote(clean_q)}&gsrlimit=1"
                f"&prop=pageimages&pithumbsize=800"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "JeoQuizEdTech/2.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            pages = data.get("query", {}).get("pages", {})
            for p in pages.values():
                src = p.get("thumbnail", {}).get("source", "")
                if src:
                    return src
        except Exception:
            continue
    return ""


LANG_LABELS = {
    "uz": "O'zbek tilida (lotin alifbosida)",
    "en": "Ingliz tilida (English)",
    "ru": "Rus tilida (Русский язык)",
}

DIFF_LABELS = {
    "oson": "Oson (boshlang'ich va maktab darajasi)",
    "orta": "O'rta (universitet va umumiy bilim darajasi)",
    "qiyin": "Qiyin (chuqurlashtirilgan akademik va mantiqiy daraja)",
}

AUDIENCE_LABELS = {
    "oquvchilar": "Maktab o'quvchilari uchun sodda, ravon va tushunarli tilda",
    "maktab": "Maktab o'quvchilari uchun sodda, ravon va tushunarli tilda",
    "talabalar": "Oliy ta'lim talabalari uchun akademik ma'ruza uslubida",
    "talaba": "Oliy ta'lim talabalari uchun akademik ma'ruza uslubida",
    "mutaxassislar": "Mutaxassislar va ilmiy seminar uchun tahliliy va professional uslubda",
    "mutaxassis": "Mutaxassislar va ilmiy seminar uchun tahliliy va professional uslubda",
}

PURPOSE_LABELS = {
    "maruza": "O'quv ma'ruzasi va mavzuni tushuntirish",
    "himoya": "Kurs ishi / diplom ishi / ilmiy loyiha himoyasi",
    "seminar": "Ilmiy seminar, muhokama va amaliy tahlil",
    "pitch": "Taqdimot, startap yoki amaliy loyiha taqdimoti",
}


def generate_quiz_content(
    mode: str,
    topic: str,
    count: int = 8,
    difficulty: str = "orta",
    language: str = "uz",
) -> tuple:
    allow_econ = is_economics_topic(topic)
    lang_txt = LANG_LABELS.get(language, LANG_LABELS["uz"])
    diff_txt = DIFF_LABELS.get(difficulty, DIFF_LABELS["orta"])

    econ_rule = (
        "Mavzu iqtisodiyot/moliyaga oid, mos iqtisodiy formulalar va tahlillardan foydalanish mumkin."
        if allow_econ
        else "QAT'IY QOIDA: Mavzu iqtisodiyotga oid EMAS! Hech qanday iqtisodiy formula (AD, AS, Yd, UX, DX, Pc, Sv, VP) yoki moliya atamasini qo'shma! Faqat so'ralgan mavzu doirasida yoz."
    )

    if mode in ("jeopardy", "auction"):
        prompt = f"""Mavzu: "{topic}".
Til: {lang_txt}. Qiyinlik darajasi: {diff_txt}.
{econ_rule}
Jeopardy / Auksion o'yini uchun 4 ta kategoriya va har birida 5 tadan (100, 200, 300, 400, 500 ballik) savol tuz.
Faqat quyidagi JSON formatda javob ber:
{{
  "categories": [
    {{
      "title": "Kategoriya nomi",
      "questions": [
        {{
          "points": 100,
          "q": "Savol matni",
          "options": ["A variant", "B variant", "C variant", "D variant"],
          "answer": "To'g'ri variant matni (options ichidagi bilan bir xil bo'lsin)",
          "explanation": "Qisqa izoh",
          "used": false
        }}
      ]
    }}
  ]
}}"""
    elif mode == "millionaire":
        q_count = max(5, min(15, int(count or 10)))
        prompt = f"""Mavzu: "{topic}".
Til: {lang_txt}. Qiyinlik darajasi: {diff_txt}.
{econ_rule}
"Kim millioner bo'lishni xohlaydi" o'yini uchun osonlikdan qiyinlikka qarab o'suvchi {q_count} ta savol tuz.
"answer" maydoni to'g'ri variantning indeksi (0, 1, 2 yoki 3) bo'lsin.
Faqat JSON formatda javob ber:
{{
  "questions": [
    {{
      "level": 1,
      "prize": 100000,
      "q": "Savol matni",
      "options": ["Variant A", "Variant B", "Variant C", "Variant D"],
      "answer": 0,
      "explanation": "Qisqa tushuntirish"
    }}
  ]
}}"""
    elif mode == "bomb":
        q_count = max(6, min(20, int(count or 12)))
        prompt = f"""Mavzu: "{topic}".
Til: {lang_txt}. Qiyinlik darajasi: {diff_txt}.
{econ_rule}
Tezkor "Zanjirli Bomba" o'yini uchun {q_count} ta qisqa, tezkor savol va aniq qisqa javob tuz.
Faqat JSON formatda javob ber:
{{
  "questions": [
    {{"q": "Qisqa tezkor savol", "answer": "Qisqa aniq javob"}}
  ]
}}"""
    else:
        q_count = max(5, min(25, int(count or 10)))
        prompt = f"""Mavzu: "{topic}".
Til: {lang_txt}. Qiyinlik darajasi: {diff_txt}.
{econ_rule}
{q_count} ta sifatli test savoli tuz. Har bir savolda 4 ta variant, to'g'ri javob indeksi (0, 1, 2 yoki 3) va foydali izoh bo'lsin.
Faqat JSON formatda javob ber:
{{
  "questions": [
    {{
      "q": "Savol matni",
      "options": ["1-variant", "2-variant", "3-variant", "4-variant"],
      "answer": 0,
      "explanation": "Nima uchun bu javob to'g'riligi haqida qisqa izoh"
    }}
  ]
}}"""

    raw_data, provider, err = call_ai_json(prompt)
    if err or not isinstance(raw_data, dict):
        return None, provider, err or "AI javobini tahlil qilib bo'lmadi"

    clean_data = sanitize_payload(raw_data, allow_econ)
    return clean_data, provider, ""


def generate_slides_content(
    topic: str,
    slide_count: int = 8,
    language: str = "uz",
    audience: str = "talaba",
    purpose: str = "maruza",
) -> tuple:
    s_count = max(3, min(20, int(slide_count or 8)))
    allow_econ = is_economics_topic(topic)
    lang_txt = LANG_LABELS.get(language, LANG_LABELS["uz"])
    aud_txt = AUDIENCE_LABELS.get(audience, AUDIENCE_LABELS["talabalar"])
    purp_txt = PURPOSE_LABELS.get(purpose, PURPOSE_LABELS["maruza"])

    econ_rule = (
        "Mavzu iqtisodiyot/moliyaga oid. Mos formulalar (masalan, AD = C + I + G + NX kabi) va grafik tahlillarni kiritish mumkin."
        if allow_econ
        else "QAT'IY QOIDA: Mavzu iqtisodiyotga oid EMAS! Hech qanday iqtisodiy formula (AD, AS, Yd, UX, DX, Pc, Sv, VP) yoki moliya atamasini ishlatma! Formula qutisida faqat shu fanning o'ziga xos qoida, qonun yoki bog'liqligini yoz."
    )

    prompt = f"""Mavzu: "{topic}".
Til: {lang_txt}.
Auditoriya: {aud_txt}.
Maqsad: {purp_txt}.
Slaydlar soni: aniq {s_count} ta slayd.
{econ_rule}

VAZIFA: Akademik infografika uslubida {s_count} ta professional taqdimot slaydi yarat.
Har bir slayd tuzilmasi quyidagi qoidalarga qat'iy amal qilsin:
1) 1-slayd ("layout": "agenda_3col"): Mavzu sarlavhasi, fan/yo'nalish subtitle'i va REJA sifatida "cards" ichida 3 ta asosiy bo'lim ("badge": "1", "2", "3").
2) Ichki slaydlar quyidagi layout turlarini navbatma-navbat ishlatsin (bir xil dizayn takrorlanavermasin):
   - "definition_formula": Asosiy ta'rif ("definition"), markaziy formula yoki asosiy qoida qutisi ("formula_box") va 3 ta izoh kartasi ("cards").
   - "chart_analysis": Mavzuga mos grafik ma'lumotlari ("chart_data" — 4-5 ta nuqta) va yonida 3 ta tahliliy karta ("cards").
   - "cause_effect_compare": Tepada sabab-oqibat zanjiri ("flow_steps": 3-4 bosqich) hamda ijobiy va salbiy ssenariy taqqoslanishi ("compare").
   - "quadrant_2x2": 4 ta omil yoki yo'nalish ("cards" ichida 4 ta karta, har biri "badge": "1".."4").
   - "mindmap_split": Markaziy tushuncha ta'rifi ("definition") va 2-3 ta tarmoqlangan mezon ("cards").
3) Oxirgi ({s_count}-) slayd ("layout": "summary"): Yakuniy umumlashtiruvchi xulosalar (3-4 ta karta) va yakuniy tilak.
4) HAR BIR SLAYDDA albatta "conclusion" maydoni bo'lsin (masalan: "Xulosa: ...").
5) Har bir slaydda Wikipedia'dan rasm izlash uchun 1-2 so'zli INGLIZCHA "image_query" bo'lsin.
6) Karta rang ohanglari ("tone"): faqat "blue", "green", "gold", "red" qiymatlaridan birini ishlat.

Faqat quyidagi JSON formatda javob ber:
{{
  "slides": [
    {{
      "slide_num": 1,
      "layout": "agenda_3col",
      "title": "Slayd sarlavhasi",
      "subtitle": "Bo'lim yoki fan nomi",
      "definition": "Asosiy tushuncha ta'rifi (kerakli slaydlarda)",
      "formula_box": {{
        "expression": "Asosiy qoida yoki formula",
        "legend": ["1-element izohi", "2-element izohi"]
      }},
      "cards": [
        {{"badge": "1", "title": "Karta sarlavhasi", "text": "Aniq va mazmunli matn", "tone": "blue"}}
      ],
      "flow_steps": ["1-qadam", "2-qadam", "3-qadam"],
      "compare": {{
        "positive_title": "O'sish / Ijobiy holat",
        "positive_steps": ["Omil ortadi", "Samaradorlik oshadi", "Natija yaxshilanadi"],
        "negative_title": "Pasayish / Salbiy holat",
        "negative_steps": ["Omil kamayadi", "Cheklov yuzaga keladi", "Natija pasayadi"]
      }},
      "chart_data": {{
        "chart_type": "line",
        "x_label": "Bosqich / Vaqt",
        "y_label": "Ko'rsatkich (%)",
        "caption": "Dinamik o'zgarish grafigi",
        "points": [
          {{"label": "I", "value": 25}},
          {{"label": "II", "value": 55}},
          {{"label": "III", "value": 85}}
        ]
      }},
      "image_query": "Education science",
      "conclusion": "Xulosa: Slaydning asosiy yakuniy xulosasi."
    }}
  ]
}}"""

    raw_data, provider, err = call_ai_json(prompt)
    if err or not isinstance(raw_data, dict):
        return None, provider, err or "AI slaydlar yaratishda xatolik qaytardi"

    clean_data = sanitize_payload(raw_data, allow_econ)
    slides = clean_data.get("slides")
    if not isinstance(slides, list) or not slides:
        return None, provider, "AI bo'sh slaydlar ro'yxatini qaytardi"

    for idx, s in enumerate(slides):
        if isinstance(s, dict):
            s["slide_num"] = idx + 1
            q_img = s.get("image_query", "")
            s["image_url"] = fetch_wiki_image(q_img) if q_img else ""

    return {"slides": slides}, provider, ""




# === V13: TEZKOR GENERATSIYA, BOY AKADEMIK SLAYDLAR, MISOLLAR VA QUIZ BALANS ===
_OPT_PREFIX_RE = re.compile(r"^\s*(?:[A-Da-d][\)\.\:\-]|[1-4][\)\.\:\-])\s+")
_SYS_RNG = random.SystemRandom()


def _clean_option_text(opt) -> str:
    return _OPT_PREFIX_RE.sub("", str(opt or "").strip()).strip()


def _shuffle_question_dict(q: dict, prev_correct_idx: int = -1) -> int:
    if not isinstance(q, dict):
        return prev_correct_idx
    raw_opts = q.get("options")
    if not isinstance(raw_opts, list) or len(raw_opts) < 2:
        return prev_correct_idx

    opts = [_clean_option_text(o) for o in raw_opts]
    ans = q.get("answer")
    correct_idx = -1

    if isinstance(ans, int) and 0 <= ans < len(opts):
        correct_idx = ans
    elif isinstance(ans, str):
        s = ans.strip()
        if s.isdigit() and 0 <= int(s) < len(opts):
            correct_idx = int(s)
        elif len(s) == 1 and s.upper() in "ABCD"[: len(opts)]:
            correct_idx = "ABCD".index(s.upper())
        else:
            cleaned_ans = _clean_option_text(s)
            for i, o in enumerate(opts):
                if o == cleaned_ans or o.lower() == cleaned_ans.lower():
                    correct_idx = i
                    break

    if correct_idx < 0:
        return prev_correct_idx

    indexed = list(enumerate(opts))
    for _ in range(8):
        _SYS_RNG.shuffle(indexed)
        new_pos = next(pos for pos, (orig_i, _) in enumerate(indexed) if orig_i == correct_idx)
        if len(opts) < 3 or new_pos != prev_correct_idx:
            break

    new_opts = [txt for _, txt in indexed]
    new_pos = next(pos for pos, (orig_i, _) in enumerate(indexed) if orig_i == correct_idx)
    q["options"] = new_opts
    q["answer"] = new_pos if isinstance(ans, int) else new_opts[new_pos]
    return new_pos


def randomize_and_balance_quiz(payload):
    if not isinstance(payload, dict):
        return payload
    prev = -1
    if isinstance(payload.get("questions"), list):
        for q in payload["questions"]:
            prev = _shuffle_question_dict(q, prev)
    if isinstance(payload.get("categories"), list):
        for cat in payload["categories"]:
            if isinstance(cat, dict) and isinstance(cat.get("questions"), list):
                for q in cat["questions"]:
                    prev = _shuffle_question_dict(q, prev)
    return payload


def _filter_base_kwargs(fn, kwargs: dict) -> dict:
    sig = inspect.signature(fn)
    if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return kwargs
    allowed = set(sig.parameters.keys())
    return {k: v for k, v in kwargs.items() if k in allowed}


def fetch_wiki_image(query: str) -> str:
    clean_q = re.sub(r"[^\w\s\-\u0400-\u04FF]", " ", str(query or "")).strip()
    if not clean_q:
        return ""
    short_q = " ".join([w for w in clean_q.split() if len(w) > 2][:4]) or clean_q[:50]
    headers = {"User-Agent": "JeoQuizEdTech/1.0 (https://jeopardy-viym.onrender.com)"}
    for lang_sub in ("en", "uz", "ru"):
        try:
            search_url = (
                f"https://{lang_sub}.wikipedia.org/w/api.php?"
                f"action=query&list=search&srsearch={urllib.parse.quote(short_q)}&srlimit=2&format=json"
            )
            req = urllib.request.Request(search_url, headers=headers)
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                sdata = json.loads(resp.read().decode("utf-8", errors="ignore"))
            for h in ((sdata.get("query") or {}).get("search")) or []:
                page_title = h.get("title") or ""
                if not page_title:
                    continue
                sum_url = f"https://{lang_sub}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(page_title)}"
                sreq = urllib.request.Request(sum_url, headers=headers)
                with urllib.request.urlopen(sreq, timeout=2.5) as sresp:
                    pdata = json.loads(sresp.read().decode("utf-8", errors="ignore"))
                thumb = ((pdata.get("originalimage") or {}).get("source")) or ((pdata.get("thumbnail") or {}).get("source")) or ""
                if thumb and not thumb.lower().endswith(".svg"):
                    return thumb
        except Exception:
            continue
    return ""


_BASE_GENERATE_QUIZ_CONTENT = generate_quiz_content


def generate_quiz_content(*args, **kwargs):
    if "lang" in kwargs and "language" not in kwargs:
        kwargs["language"] = kwargs["lang"]
    clean_kw = _filter_base_kwargs(_BASE_GENERATE_QUIZ_CONTENT, kwargs)
    res = _BASE_GENERATE_QUIZ_CONTENT(*args, **clean_kw)
    if isinstance(res, tuple) and len(res) >= 1 and isinstance(res[0], dict):
        randomize_and_balance_quiz(res[0])
    elif isinstance(res, dict):
        randomize_and_balance_quiz(res)
    return res


_BASE_GENERATE_SLIDES_CONTENT = generate_slides_content


def generate_slides_content(
    topic: str,
    slide_count: int = 8,
    language: str = "uz",
    audience: str = "talabalar",
    purpose: str = "maruza",
    **kwargs,
):
    s_count = max(3, min(20, int(slide_count or 8)))
    lang = (language or "uz").lower()
    lang_name = {"uz": "O'zbek tilida (lotin yozuvida)", "ru": "На русском языке", "en": "In English"}.get(lang, "O'zbek tilida")
    aud_map = {
        "oquvchilar": "maktab o'quvchilari uchun tushunarli",
        "maktab": "maktab o'quvchilari uchun tushunarli",
        "talabalar": "oliy ta'lim talabalari uchun akademik va chuqur",
        "talaba": "oliy ta'lim talabalari uchun akademik va chuqur",
        "mutaxassislar": "mutaxassislar uchun ilmiy-tahliliy",
        "mutaxassis": "mutaxassislar uchun ilmiy-tahliliy",
    }
    purp_map = {
        "maruza": "o'quv ma'ruzasi",
        "himoya": "kurs/diplom ishi himoyasi",
        "seminar": "ilmiy seminar va tahlil",
        "pitch": "loyiha taqdimoti",
    }
    aud_txt = aud_map.get(audience, "talabalar uchun akademik")
    purp_txt = purp_map.get(purpose, "o'quv ma'ruzasi")
    allow_econ = is_economics_topic(topic)

    econ_rule = (
        "Mavzu iqtisodiyot/moliyaga oid: aniq makroiqtisodiy ko'rsatkichlar va real formulalardan foydalan."
        if allow_econ
        else "QAT'IY QOIDA: Mavzu iqtisodiyot emas! Talab/taklif, inflyatsiya yoki iqtisodiy formulalarni UMUMAN aralashtirma, faqat berilgan mavzu doirasida yoz."
    )

    prompt = f"""Sen tajribali professor va taqdimot muallifisan. Quyidagi mavzu bo'yicha {lang_name}, {aud_txt} uslubda, {purp_txt} maqsadida aynan {s_count} ta mazmunli slayd tuz.

MAVZU VA MANBA:
{topic}

QAT'IY TALABLAR:
1. Faqat berilgan mavzuga oid aniq faktlar, sanalar, mexanizmlar va tushunchalarni yoz. Umumiy, mavhum yoki "Asosiy qoida #1" kabi bo'sh gaplar yozma.
2. {econ_rule}
3. Har bir slayd turlicha mantiqiy bo'limga ega bo'lsin:
   - 1-slayd: Kirish, mavzu dolzarbligi va asosiy savollar.
   - 2..{s_count - 1}-slaydlar: Har biri mavzuning alohida muhim jihatini chuqur ochib bersin.
   - {s_count}-slayd: Yakuniy xulosa va amaliy tavsiyalar.
4. HAR BIR slaydda quyidagi maydonlar to'liq va mazmunli bo'lsin:
   - "title": aniq va mazmunli sarlavha (4-9 so'z)
   - "subtitle": qisqa izohli taglavha (4-10 so'z)
   - "definition": mavzuning shu qismini ravon tushuntiruvchi 2 ta to'liq gap (150-260 belgi)
   - "example": mavzuni oson tushunish uchun 1 ta aniq hayotiy, tarixiy yoki hisob-kitob misoli ("Misol: ..." shaklida, 110-200 belgi)
   - "cards": 3 ta mazmunli karta, har birida {{"badge": "1", "title": "Aniq band nomi", "text": "Fakt yoki mexanizmni tushuntiruvchi 1-2 gap (80-140 belgi)", "tone": "blue|green|gold"}}
   - "conclusion": shu slayddan chiqadigan 1 ta aniq xulosa gapi (80-150 belgi)
   - Kamida 2 ta slaydda raqamli "chart_data": {{"caption": "Grafik nomi", "points": [{{"label": "2022", "value": 12}}, ...]}} yoki "table": {{"rows": [["Ko'rsatkich", "Qiymat"], ...]}} bo'lsin.

Faqat quyidagi JSON formatida javob ber (boshqa matn yozma):
{{
  "slides": [
    {{
      "slide_num": 1,
      "title": "...",
      "subtitle": "...",
      "definition": "...",
      "example": "Misol: ...",
      "cards": [
        {{"badge": "1", "title": "...", "text": "...", "tone": "blue"}},
        {{"badge": "2", "title": "...", "text": "...", "tone": "green"}},
        {{"badge": "3", "title": "...", "text": "...", "tone": "gold"}}
      ],
      "chart_data": {{"caption": "...", "points": []}},
      "conclusion": "..."
    }}
  ]
}}"""

    data, provider, err = call_ai_json(prompt, max_tokens=8192, temperature=0.35)
    if err or not isinstance(data, dict):
        if not get_ai_status().get("any_active"):
            return None, provider, err
        return _BASE_GENERATE_SLIDES_CONTENT(
            topic=topic,
            slide_count=s_count,
            language=language,
            audience=audience,
            purpose=purpose,
            **_filter_base_kwargs(_BASE_GENERATE_SLIDES_CONTENT, kwargs),
        )

    raw_slides = data.get("slides") if isinstance(data.get("slides"), list) else []
    if len(raw_slides) < 2:
        return _BASE_GENERATE_SLIDES_CONTENT(
            topic=topic,
            slide_count=s_count,
            language=language,
            audience=audience,
            purpose=purpose,
            **_filter_base_kwargs(_BASE_GENERATE_SLIDES_CONTENT, kwargs),
        )

    base_clean = str(topic or "Mavzu").splitlines()[0].strip()[:70]
    # Tezlik uchun butun taqdimot bo'yicha faqat 1 marta rasm qidiramiz (48 ta so'rov o'rniga 1 ta)
    hero_img = fetch_wiki_image(base_clean)

    cleaned_slides = []
    for idx, sl in enumerate(raw_slides[:s_count], start=1):
        if not isinstance(sl, dict):
            continue
        cards = []
        tones = ["blue", "green", "gold"]
        for ci, c in enumerate((sl.get("cards") or [])[:3]):
            if isinstance(c, dict):
                cards.append({
                    "badge": str(c.get("badge") or ci + 1),
                    "title": str(c.get("title") or f"{ci + 1}-jihat").strip(),
                    "text": str(c.get("text") or "").strip(),
                    "tone": c.get("tone") if c.get("tone") in ("blue", "green", "gold", "red") else tones[ci % 3],
                })
        ex = str(sl.get("example") or "").strip()
        if not ex:
            prefix = {"ru": "Пример", "en": "Example"}.get(lang, "Misol")
            first_c = cards[0]["text"] if cards else ""
            ex = f"{prefix}: {base_clean} — {first_c}" if first_c else f"{prefix}: {base_clean} amaliyotda."

        item = {
            "slide_num": idx,
            "title": str(sl.get("title") or f"{base_clean} ({idx})").strip(),
            "subtitle": str(sl.get("subtitle") or base_clean).strip(),
            "definition": str(sl.get("definition") or sl.get("description") or "").strip(),
            "example": ex,
            "cards": cards,
            "chart_data": sl.get("chart_data") if isinstance(sl.get("chart_data"), dict) else {},
            "table": sl.get("table") if isinstance(sl.get("table"), (dict, list)) else None,
            "conclusion": str(sl.get("conclusion") or "").strip(),
            "image_url": hero_img if idx == 1 else "",
        }
        cleaned_slides.append(item)

    if not allow_econ:
        cleaned_slides = sanitize_payload(cleaned_slides, allow_econ)

    return {"slides": cleaned_slides}, provider, ""
