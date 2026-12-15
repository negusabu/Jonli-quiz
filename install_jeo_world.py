from pathlib import Path
import re
from datetime import datetime
import shutil
ROOT = Path(__file__).resolve().parent
PAGES = ('index.html','classic-screen.html','group.html','expedition.html','live.html')
CSS = '<link rel="stylesheet" href="/assets/jeo_world.css?v=5.0">'
JS = '<script defer src="/assets/jeo_world.js?v=5.0"></script>'

def build_html(s, page):
    if 'data-world-page=' in s:
        return s
    def tag(m):
        t=m.group(0)
        if re.search(r'\bclass\s*=',t):
            t=re.sub(r'(\bclass\s*=\s*["\'])',r'\1jeo-world ',t,count=1)
        else:
            t=t[:-1]+' class="jeo-world">'
        return t[:-1]+f' data-world-page="{page}">'
    s,n=re.subn(r'<html\b[^>]*>',tag,s,count=1,flags=re.I)
    if n!=1 or not re.search(r'</head\s*>',s,re.I):
        raise ValueError('HTML tuzilmasi topilmadi: '+page)
    if page=='index':
        s=re.sub(r'data-theme="dark"','data-theme="light"',s,count=1)
        s=re.sub(r'(/assets/app\.js)(?:\?[^"\']*)?(?=["\'])',r'\1?v=world5',s,count=1)
    return re.sub(r'</head\s*>',CSS+'\n'+JS+'\n</head>',s,count=1,flags=re.I)

def patch_app(s):
    if '/* JEO WORLD THEME MIGRATION */' in s:
        return s
    old='applyTheme(APP.settings.theme || "light");'
    toggle='applyTheme(next);'
    if s.count(old)!=1 or s.count(toggle)!=1:
        raise ValueError('app.js versiyasi kutilganidan farq qiladi; fayllar o‘zgartirilmadi.')
    s=s.replace(old,'/* JEO WORLD THEME MIGRATION */\n    let worldTheme = "light";\n    try {\n      if (!localStorage.getItem("jeo_world_v5")) { localStorage.setItem("jeo_theme", "light"); localStorage.setItem("jeo_world_v5", "1"); }\n      worldTheme = localStorage.getItem("jeo_theme") || "light";\n    } catch (_) {}\n    applyTheme(worldTheme);',1)
    s=s.replace(toggle,'applyTheme(next);\n    try { localStorage.setItem("jeo_theme", next); } catch (_) {}',1)
    return s

def install():
    files=[ROOT/p for p in PAGES]+[ROOT/'assets/app.js']
    for p in files+[ROOT/'assets/jeo_world.css',ROOT/'assets/jeo_world.js',ROOT/'assets/world-landscape.svg']:
        if not p.is_file(): raise FileNotFoundError(str(p))
    changes={p:build_html(p.read_text(encoding='utf-8'),p.stem) for p in files[:-1]}
    changes[files[-1]]=patch_app(files[-1].read_text(encoding='utf-8'))
    backup=ROOT/'backups'/('before-world-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    for p,s in changes.items():
        if p.read_text(encoding='utf-8')==s: continue
        dest=backup/p.relative_to(ROOT);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
        p.write_text(s,encoding='utf-8')
    print('JEO QUIZ WORLD 5.0 — TAYYOR')
    print('Zaxira:',backup)

if __name__=='__main__': install()
