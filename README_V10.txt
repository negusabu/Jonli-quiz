Jeo Quiz v10 — jonli viktorina (sinov versiyasi)

Fayllar: server.py, live_v10.py, live.html
O‘rnatishdan oldin backups/before-v10 zaxirasi bo‘lishi kerak.

O‘qituvchi va talabalar https://jeopardy-viym.onrender.com/ orqali kiradi.
Telefonlarda mustaqil javob berish uchun https://jeopardy-viym.onrender.com/group.html
sahifasida jamoalarni tanlang va ishtirokchilarga olti xonali kodni bering.
Jonli o‘yin arenasida ekran va navbat umumiy. Xona kodi bilan shu o‘yinga ulaniladi.
Bitta Render jarayonidan foydalaning. Faol xonalar tezkor xotirada, server
qayta ishga tushsa yangi xona ochish kerak. Dars paytida deploy qilmang.

Avvalgi v10 sahifasi https://jeopardy-viym.onrender.com/live.html
O‘qituvchi JSON savollarini import qiladi yoki namunaviy 4 savolni tanlaydi.
Xona yaratadi, 6 xonali kodni ulashadi, talabalar ism bilan kiradi.
Savolni o‘qituvchi ochadi, vaqt tugagach natija va reyting chiqadi.
To‘g‘ri javobga tezlik bo‘yicha 100–200 ball beriladi.

Cheklovlar:
- Xonalar RAMda saqlanadi; server qayta ishga tushsa yo‘qoladi.
- Hozircha alohida /live.html sahifa; asosiy dashboardga qo‘shilmagan.
- Jonli o‘yin uchun bitta server jarayoni kerak; Renderga chiqarilmagan.
- O‘qituvchi xona kalitini sahifa yangilanganda yo‘qotadi; sinov davomida yangilamang.
- HTTP localhost/Wi-Fi uchun; internetda foydalanishdan oldin xavfsizlikni mustahkamlash kerak.
