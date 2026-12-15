JEO QUIZ 3.4 — Local gamification
Apply after V3.3. Back up index.html and assets/game_revolution.{js,css}, then extract ZIP at project root.
Run: node --test test_game_revolution.js test_gamification.js
Open Results (Natijalar) > XP, darajalar va yutuqlar.
Rewards from the four V3.3 games: 20 XP per correct answer, +5 if at least half of the allotted time remains, +30 for a sole win or +10 for a tie (only with a correct answer). Every 100 XP advances a level. Seven badges unlock automatically. Completed games only; unfinished rounds do not earn XP. Up to 300 named local profiles, last 100 completed game records (20 displayed). Use the same name for the same team. Names are not verified accounts. Storage is local to browser and origin, not global, not synchronized, not tamper-resistant; clearing browser data removes progress. Simultaneous tabs may overwrite each other's records; use one active game tab. No backend or AI modifications; existing games outside V3.3 do not award XP.
Validation: 19 Node tests passed, both JS syntax checks passed. Browser navigation was blocked by the environment; browser UI and live server integration remain unverified.
