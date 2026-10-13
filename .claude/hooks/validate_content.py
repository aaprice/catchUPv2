"""PostToolUse(Edit|Write) hook: after Claude edits game content, validate it immediately.

Invalid -> JSON {"decision":"block","reason":...} -> Claude Code feeds reason to Claude, which fixes it.
= "sensor" in feedback loop: agent gets compiler-like error right after the bad write.
Same idea as lib/harness.py Hooks.post_tool.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

data = json.load(sys.stdin)
fp = data.get("tool_input", {}).get("file_path", "")
p = Path(fp)
try:
    rel = p.resolve().relative_to(ROOT / "game" / "data")
except (ValueError, OSError):
    sys.exit(0)                      # not game content -> nothing to check
if p.suffix != ".json":
    sys.exit(0)

from game import ContentDB, Level, validate_json, validate_level  # noqa: E402

problems = []
try:
    db = ContentDB()                 # loads items.json + enemies.json (+ loot refs)
except Exception as e:
    problems.append(f"content DB failed to load: {e}")
    db = None

if db:
    if p.name not in ("items.json", "enemies.json", "items_gen.json", "shop.json"):
        lv, errs = validate_json(Level, p.read_text(encoding="utf-8"))
        if errs:
            problems += errs
        else:
            rep = validate_level(lv, db)
            if not rep.ok:
                problems += rep.errors

    # shop: every stock id must exist in items.json, quantities whole numbers >= 0
    elif p.name == "shop.json":
        try:
            shop_data = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(shop_data, dict):
                problems.append("shop.json root must be a dictionary/object.")
            elif "stock" not in shop_data:
                problems.append("Missing 'stock' key in shop.json.")
            elif not isinstance(shop_data["stock"], dict):
                problems.append("'stock' must be an object mapping item_id -> quantity")
            else:
                for iid, qty in shop_data["stock"].items():
                    if iid not in db.items:
                        problems.append(f"unknown stock id '{iid}' (not in items.json)")
                    # bool is a subclass of int in Python, so True would pass a bare isinstance(qty, int)
                    if not isinstance(qty, int) or isinstance(qty, bool) or qty < 0:
                        problems.append(f"stock '{iid}' quantity must be a whole number >= 0, got {qty!r}")
        except json.JSONDecodeError as e:
            problems.append(f"JSON syntax error in shop.json: {e}")

if problems:
    reason_text = f"{rel} is INVALID:\n- " + "\n- ".join(problems[:12]) + "\nFix and re-validate."
    print(json.dumps({
        "decision": "block",
        "reason": reason_text
    }))
sys.exit(0)
