Jeo Quiz v10 — jonli viktorina (sinov versiyasi)

Fayllar: server.py, live_v10.py, live.html
O‘rnatishdan oldin backups/before-v10 zaxirasi bo‘lishi kerak.

Terminal: PORT=8001 python3 server.py
O‘qituvchi: http://localhost:8001/live.html
Talaba: http://<MacBook lokal IP>:8001/live.html?code=<xona kodi>
Telefon va MacBook bir Wi-Fi tarmog‘ida bo‘lishi kerak.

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
