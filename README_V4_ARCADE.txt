Jeo Quiz V4.0 Learning Arcade (V3.4 ustiga)

5 original mahalliy brauzer o‘yini: Maze Quest (klaviatura/WASD/ekran), Knowledge Defense (5 real vaqtli to‘lqin), Market Tycoon (8 kunlik shartli iqtisodiy model), Memory Match, Logic Builder.
AI majburiy emas. Jonli o‘yin arenasi ichidagi Learning Arcade kartalaridan oching. Telefon ekranida bitta o‘yinchi ham o‘ynashi mumkin; bu yangi o‘yinlar server multiplayer emas. Natijalar va XP mavjud V3.4 profil tizimiga ulanmagan. Oldingi V3.4 o‘yinlari saqlangan.

O‘rnatish: index.html zaxira nusxasini yarating. ZIPni Jonli-quiz papkasida unzip -o bilan oching. node --test test_learning_arcade.js. Mahalliy saytni ochib barcha 5 kartani tekshiring. Serverda yangi Python kutubxonasi talab qilinmaydi.

JSON fayllar (UTF-8, maksimal 1 MB):
Maze/Defense: {"questions":[{"q":"Savol","options":["Birinchi","Ikkinchi","Uchinchi","To‘rtinchi"],"answer":0}, ...]} (4–100 ta savol, answer 0–3 yoki A–D, Maze bir o‘yinda 8 tagacha; Defense to‘lqin oldidan 1 bonus savol). Oldingi oddiy viktorina yoki AI Studio yaratgan to‘rt variantli savollarni ham ishlatish mumkin.
Memory: {"pairs":[["Atama","Izoh"], ...]} (4–12 ta turli juftlik).
Logic: {"sequences":[{"title":"Mavzu","items":["Birinchi","Ikkinchi","Uchinchi"]}, ...]} (1–12 ta jarayon, 3–8 ta unikal bosqich to‘g‘ri tartibda).
Market: shartli narx, talab, xarajat, zaxira va reklama modeli; real moliyaviy prognoz emas.

Sinov: 13 ta Node.js test muvaffaqiyatli. Alohida Chromium test sahifasida beshta o‘yinning boshqaruvi va 390 px mobil o‘lchamda labirint tekshirildi. Haqiqiy Render deploy va to‘liq backend integratsiyasi tekshirilmagan. 
