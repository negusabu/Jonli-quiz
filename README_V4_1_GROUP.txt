Jeo Quiz V4.1 — Group Arena

1. Extract into existing Jonli-quiz folder. Run python3 install_group_arena.py.
2. Run python3 -m unittest -v test_group_arena and node --check assets/group_arena.js.
3. Restart server or deploy to Render. Open /group.html or Guruh viktorinasi in Dashboard.
4. Host: choose game, demo questions / private library / JSON / typed questions, create room, share URL. Participants use a separate phone or browser session and enter name. Host starts after participants join.
5. Classic: individual scores. Race: teams advance by mean score per round, which accounts for unequal team sizes. Territory: highest average earns a tile choice (adjacent free tiles preferred); no choice in 15 seconds => automatic claim. Team with most territories wins, total team score breaks ties.
6. Session survives refresh in same tab; joining new players after start is disabled. Rooms are in-memory, expire after 4 hours of inactivity, max 100 rooms and 100 players per room. Server restart loses live rooms; no cross-room global score persistence. Works without AI using prepared questions. No new dependencies.
7. Installer patches server.py and index.html only at known anchors; backups in backups/before-group-*. Other functionality unchanged. If installer cannot find anchors it stops rather than overwrite. Existing legacy v10 unchanged.
8. Automated tests include 40 simulated participants, duplicates, stale rounds, authorization, territory claiming, auto next, invalid input and finish. Full production and actual phone testing not completed.
