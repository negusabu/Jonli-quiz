Jeo Quiz 3.1 — AI Quiz Quality patch

Install only over the supplied JeoQuiz_V3_source.zip version (back up locally first).
Changed files: ai_engine.py, quiz_quality.py, server.py, storage_manager.py, assets/app.js.
Test: python3 -m unittest -v test_quiz_quality
Syntax: python3 -m py_compile server.py ai_engine.py quiz_quality.py storage_manager.py
        node --check assets/app.js (if Node.js installed)

Validates AI outputs before accepting or saving; balances correct option positions;
invalid output triggers provider fallback. Natural language and factual consistency
are encouraged by prompts, not independently verified. Provider calls in tests
are mocked. No API keys, DB, or settings files are included. The uploaded source
omitted monitoring.py and other complete project dependencies, so a full server
startup/browser test was not performed. Run in the complete local project first.
PDF source extraction requires pypdf and a text layer; OCR is not included.
Slides and new games are not changed in this release.
