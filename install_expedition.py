from pathlib import Path
import ast, shutil, datetime
root=Path(__file__).resolve().parent
server=root/'server.py'; index=root/'index.html'
s=server.read_text(encoding='utf-8'); h=index.read_text(encoding='utf-8')
for f in ('expedition.html','assets/expedition.js','assets/expedition.css'):
    if not (root/f).is_file(): raise SystemExit(f'{f} topilmadi')
if 'if path == "/expedition.html":' not in s:
    anchor='        if path == "/live.html":\n'
    if s.count(anchor)!=1: raise SystemExit('server.py mos emas; fayllar o‘zgartirilmadi')
    s=s.replace(anchor,'''        if path == "/expedition.html":
            with open(os.path.join(BASE_DIR, "expedition.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8")
'''+anchor,1)
if 'id="expedition-nav"' not in h:
    anchor='<button class="nav-item" data-tab="live">'
    if h.count(anchor)!=1: raise SystemExit('Menyu topilmadi; fayllar o‘zgartirilmadi')
    h=h.replace(anchor,'<a id="expedition-nav" class="nav-item" href="/expedition.html" style="text-decoration:none;color:inherit"><span class="nav-ico">💎</span> Xazina poygasi</a>\n          '+anchor,1)
    anchor='<section class="tab-section" id="sec-live">'
    if h.count(anchor)!=1: raise SystemExit('Jonli arena topilmadi; fayllar o‘zgartirilmadi')
    h=h.replace(anchor,anchor+'\n          <div class="panel" id="expedition-promo" style="border:1px solid #a3e635;margin-bottom:16px"><h3>💎 Xazina poygasi — katta ekran</h3><p>2–4 jamoa, xarita, xazinalar va strategiya. Telefon kerak emas.</p><a href="/expedition.html" class="btn btn-gold" style="display:inline-block;text-decoration:none">O‘yinni boshlash →</a></div>',1)
ast.parse(s)
if s==server.read_text(encoding='utf-8') and h==index.read_text(encoding='utf-8'):
    print('Xazina poygasi avval o‘rnatilgan.'); raise SystemExit(0)
backup=root/'backups'/('before-expedition-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
backup.mkdir(parents=True);shutil.copy2(server,backup/'server.py');shutil.copy2(index,backup/'index.html')
server.write_text(s,encoding='utf-8');index.write_text(h,encoding='utf-8');print('XAZINA POYGASI TAYYOR:',backup)
