Jeo Quiz 3.2 — Turbo Slide Engine
Requires V3.1. Unzip into project root (preserve directory paths).
Turbo/Pro modes, compact validated JSON, no repeated full generator invocation, provider retry budget, mode-separated cache, elapsed-time indicator. Uploaded source content is not shared through the slide cache. New slides use local visual cards during PPTX export, avoiding internet image searches. No invented charts or statistics requested. Failed AI generation is an explicit error by default, not an apparently completed generic draft.
Tests: python3 -m unittest -v test_quiz_quality test_slide_turbo
Syntax: python3 -m py_compile ai_engine.py slide_turbo.py server.py slide_resilience.py slide_engine/presentation_planner.py
Tests use mocked AI and real local image generation. Live provider latency, server integration and template PPTX export require testing on the actual project; the source archive does not include monitoring.py or presentation template assets. Retry budget is not a hard wall-clock guarantee. Existing library items and database are unchanged by installation.
