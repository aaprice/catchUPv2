# RUNNING_CHANGES

Log of setup/tooling changes. Newest on top. Caveman style.

## 2026-10-12 — chat_memory.py: ground Mirela in real stock

**Why:** system prompt only had name + persona, no stock -> Mirela hallucinate ("cursed potions").
**Change (user applied by hand) — `modules/01_raw_api/chat_memory.py`:** build `SYSTEM` from `shop.json` stock + `items.json` name/value/description, plus "ONLY things you sell / never invent" rule.
**Docs:** `modules/01_raw_api/README.md` walkthrough + "Grounding" note (why stock in prompt, temp no fix hallucination, M03 `list_stock` tool later).
**Verified:** `/dump` show all 6 stock items incl. Health Potion x3, 20 gold, heals 15 hp. pytest 27 pass.

## 2026-10-12 — LEARNED.md: Mirela hallucination + temperature

- New `LEARNED.md` entry: why Mirela invent "cursed" potions (stock not in prompt) + what temperature do/no do. Docs only, no code change.
- New `LEARNED.md` entry: how add stock to Mirela system prompt (A: persona text hack, B: build prompt from shop.json + items.json). Docs only.
- Tidy old "agent = server?" entry: raw `claude -p` paste -> standard `## date — question` heading; drop stale "Not saved yet" note.

## 2026-10-12 — test: shop stock ids must exist

**Why:** `health_potion` dangling ref in `shop.json` slip past pytest. No test check shop -> items link.
**Change — `tests/test_game.py`:**
- New `test_shop_stock_ids_exist(db)`: read `shop.json` from `db.data_dir`, every `stock` key must be in `db.items`. Fail msg list bad ids.
- Same idea as `ContentDB.reload()` loot check (enemy loot -> items), but for shop.
**Verified:** pytest 27 pass. Negative check: inject `bogus_item` into stock -> test fail `shop stocks unknown item ids: ['bogus_item']`. File restored after.

## 2026-10-12 — add health_potion item

- `game/data/shop.json` stock had `health_potion: 3` -> id not in `items.json` (dangling ref; tests no catch).
- Added to `items.json`: `health_potion`, potion, power 3 (heals 15 hp), value 20. Sits between red_tonic (10 hp) and phoenix_draught (25 hp).
- Checked: pydantic `Item` validate OK, all shop ids resolve, pytest green.

## 2026-10-12 — add LEARNED.md

- New `LEARNED.md` at repo root. Q&A log of user questions + answers. Newest on top.

## 2026-10-12 — llama-server optional + llama.cpp install

**Problem:** `uv run python tools/check_setup.py` say `llama-server MISSING`.
**Cause:** not user error. SETUP.md never install llama.cpp. Script check `llama-server` same as required tools, no care which profile.
Install cmd only hide in comment of `modules/11_open_models/serving/llamacpp_server.ps1`.

**Change 1 — `tools/check_setup.py`:**
- `llama-server` pulled out of required tool loop.
- New logic:
  - found -> `OK`
  - not found, profile != `llamacpp` -> `WARN optional (only for LLM_PROFILE=llamacpp)`
  - not found, `LLM_PROFILE=llamacpp` -> `MISSING`

**Change 2 — install llama.cpp:**
- `winget install llama.cpp --accept-source-agreements --accept-package-agreements`
- Build 11560. **Vulkan** backend (not CUDA). Works on RTX 4050; CUDA zip from GitHub releases maybe faster later.
- winget add PATH alias. Need restart shell -> then check say `OK`.

**How llama.cpp get used (not auto):**
- Default engine still Ollama (`LLM_PROFILE=qwen3-8b` in `.env`).
- Switch: set `LLM_PROFILE=llamacpp` in `.env` + manually start server:
  `.\modules\11_open_models\serving\llamacpp_server.ps1 -Model C:\path\model.gguf` (port 8080, stop with Ctrl+C).
- Switch back: profile back to `qwen3-8b`.
- GPU 6 GB VRAM -> pick small GGUF (~4B, or 8B Q4). Script default `gemma-4-26b` no fit.
