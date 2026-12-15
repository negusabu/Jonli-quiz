"""Patch the existing Jeo Quiz app without replacing its other features."""
from pathlib import Path
import shutil, datetime, ast

ROOT=Path(__file__).resolve().parent
server=ROOT/'server.py'; index=ROOT/'index.html'
s=server.read_text(encoding='utf-8'); h=index.read_text(encoding='utf-8')
if 'import group_arena\n' not in s:
    if s.count('import live_v10\n')!=1: raise SystemExit('server.py: v10 import topilmadi; o‘zgartirilmadi.')
    s=s.replace('import live_v10\n','import live_v10\nimport group_arena\n',1)
if 'if path == "/group.html":' not in s:
    anchor='        if path == "/live.html":\n'
    if s.count(anchor)!=1: raise SystemExit('GET yo‘li topilmadi; o‘zgartirilmadi.')
    s=s.replace(anchor,'''        if path == "/group.html":
            with open(os.path.join(BASE_DIR, "group.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8", extra_headers={"Cache-Control": "no-store"})
'''+anchor,1)
if 'if path.startswith("/api/group/"):' not in s:
    anchor='        if path.startswith("/api/v10/"):\n'
    if s.count(anchor)!=1: raise SystemExit('POST yo‘li topilmadi; o‘zgartirilmadi.')
    # Read and cap the group API separately, before general body parsing.
    entry='''        try:
            body = self._read_json_body()
'''
    if s.count(entry)!=1: raise SystemExit('JSON parser topilmadi; o‘zgartirilmadi.')
    s=s.replace(entry,'''        if path.startswith("/api/group/"):
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 262144:
                    return self._send_json({"ok": False, "error": "So‘rov hajmi noto‘g‘ri."}, 400)
                data = group_arena.dispatch(path.removeprefix("/api/group/"), self._read_json_body())
                return self._send_json({"ok": True, **data})
            except PermissionError as e:
                return self._send_json({"ok": False, "error": str(e)}, 403)
            except (ValueError, TypeError, UnicodeError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 400)
'''+entry,1)
if 'id="group-arena-nav"' not in h:
    anchor='<button class="nav-item" data-tab="live">'
    if h.count(anchor)!=1: raise SystemExit('Menyu topilmadi; o‘zgartirilmadi.')
    h=h.replace(anchor,'<a id="group-arena-nav" class="nav-item" href="/group.html" style="text-decoration:none;color:inherit"><span class="nav-ico">🏁</span> Guruh viktorinasi</a>\n          '+anchor,1)
    anchor='<section class="tab-section" id="sec-live">'
    if h.count(anchor)!=1: raise SystemExit('Arena topilmadi; o‘zgartirilmadi.')
    h=h.replace(anchor,anchor+'\n          <div class="panel" style="border:1px solid #a3e635;margin-bottom:16px"><h3>🏁 Guruh bilan telefon orqali o‘ynang</h3><p>Tezkor Quiz, Jamoaviy poyga va Hududlar jangi — bitta xona kodi orqali.</p><a href="/group.html" class="btn btn-gold" style="display:inline-block;text-decoration:none">Guruh o‘yinini boshlash →</a></div>',1)
    anchor='<div class="hero-actions">'
    if h.count(anchor)!=1: raise SystemExit('Dashboard topilmadi; o‘zgartirilmadi.')
    h=h.replace(anchor,anchor+'\n                <a href="/group.html" class="btn btn-gold" style="text-decoration:none">🏁 Guruh viktorinasi</a>',1)
ast.parse(s)
for f in ['group_arena.py','group.html','assets/group_arena.js','assets/group_arena.css']:
    if not (ROOT/f).is_file(): raise SystemExit(f'{f} topilmadi.')
backup=ROOT/'backups'/('before-group-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True,exist_ok=True)
shutil.copy2(server,backup/'server.py');shutil.copy2(index,backup/'index.html')
server.write_text(s,encoding='utf-8');index.write_text(h,encoding='utf-8')
print('GROUP ARENA O‘RNATILDI:', backup)
