from pathlib import Path
import ast, shutil, datetime
root=Path(__file__).resolve().parent
server=root/'server.py'; index=root/'index.html'
s=server.read_text(encoding='utf-8'); h=index.read_text(encoding='utf-8'); old_s=s; old_h=h
for f in ('classic-screen.html','assets/classic_screen.js','assets/classic_screen.css'):
    if not (root/f).is_file(): raise SystemExit(f'{f} topilmadi')
if 'if path == "/classic-screen.html":' not in s:
    anchor='        if path == "/live.html":\n'
    if s.count(anchor)!=1: raise SystemExit('server.py mos emas; hech narsa o‘zgartirilmadi')
    s=s.replace(anchor,'''        if path == "/classic-screen.html":
            with open(os.path.join(BASE_DIR, "classic-screen.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8")
'''+anchor,1)
if 'id="classic-screen-promo"' not in h:
    anchor='<section class="tab-section" id="sec-live">'
    if h.count(anchor)!=1: raise SystemExit('Arena topilmadi; hech narsa o‘zgartirilmadi')
    h=h.replace(anchor,anchor+'\n          <div class="panel" id="classic-screen-promo" style="border:1px solid #a3e635;margin-bottom:16px"><h3>📝 Klassik test — katta ekran</h3><p>1–4 jamoa, A/B/C/D savollar, avtomatik ball va taymer.</p><a href="/classic-screen.html" class="btn btn-gold" style="display:inline-block;text-decoration:none">Testni boshlash →</a></div>',1)
ast.parse(s)
if (s,h)!=(old_s,old_h):
    backup=root/'backups'/('before-classic-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True); shutil.copy2(server,backup/'server.py'); shutil.copy2(index,backup/'index.html')
    server.write_text(s,encoding='utf-8'); index.write_text(h,encoding='utf-8')
print('KLASSIK TEST TAYYOR')
