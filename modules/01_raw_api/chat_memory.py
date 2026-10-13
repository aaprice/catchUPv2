"""M01.2 — "Memory" is just a list you resend. Prove it.

    uv run python modules/01_raw_api/chat_memory.py

Commands:  /forget  -> wipe history (model instantly "forgets")
           /dump    -> print exact messages list being sent
           /tokens  -> shows the total in, total out and call totals of token usage
           /quit
Try: tell Mirela your name, chat 3 turns, ask her your name, then /forget and ask again.
Watch prompt-token count grow every turn: that's context growth = cost + latency growth.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lib import get_llm  # noqa: E402

root = Path(__file__).resolve().parents[2]
shop = json.loads((root / "game/data/shop.json").read_text())
# SYSTEM = f"You are {shop['merchant']}. {shop['persona']} Keep replies under 40 words."
items = {i["id"]: i for i in json.loads((root / "game/data/items.json").read_text())}

stock_lines = "\n".join(
    f"- {items[iid]['name']} x{qty}, {items[iid]['value']} gold: {items[iid]['description']}"
    for iid, qty in shop["stock"].items()
)



SYSTEM = (
    f"You are {shop['merchant']}. {shop['persona']}\n"
    f"Your stock (the ONLY things you sell):\n{stock_lines}\n"
    "Never invent items, prices, or effects not listed. Keep replies under 40 words."
)

total_in = 0
total_out = 0
last_call = 0
calls = 0


llm = get_llm()
history: list[dict] = []
print(f"[{llm}] Talk to {shop['merchant']}. /forget /dump /quit /tokens")
while True:
    user = input("\nyou> ").strip()
    if user == "/quit":
        break
    if user == "/forget":
        history.clear()
        print("(history wiped — next call sends only system + your message)")
        continue
    if user == "/dump":
        print(json.dumps([{"role": "system", "content": SYSTEM}, *history], indent=1))
        continue
    if user == "/tokens": 
        t = llm.total_usage
        print(f" Number of calls: {calls}\nTotal Prompt(in) Tokens: {total_in}\nTotal Output toks: {total_out}\nGrand Total: {total_out + total_in}\nLast call's tokens: {last_call}")
        print()
        print(f"From the lib: {t['calls']} In: {t['in']} Out: {t['out']}")
        continue
    history.append({"role": "user", "content": user})
    reply = llm.chat([{"role": "system", "content": SYSTEM}, *history], temperature=0.8)
    total_in += reply.usage.get("in", 0)
    total_out += reply.usage.get("out", 0)
    last_call = reply.usage.get("in", 0)
    #token_total = total_in + total_out
    calls += 1 
    history.append({"role": "assistant", "content": reply.text})
    print(f"mirela> {reply.text}")
    print(f"        \033[2m[{reply.usage.get('in')} prompt tok | {len(history)} msgs in history | {reply.latency_ms}ms]\033[0m")
    print()
