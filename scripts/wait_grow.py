"""Wait for the four Phase 1 blueprint-B jobs, then download each (data/grow/STYLE_B.jsonl)."""
import json, os, subprocess, sys, time
from pathlib import Path
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption
c = Adaption()
styles = ["colloquial", "hinglish", "scenario", "english"]
s = json.loads((ROOT / "results" / "adaption_state_phase1.json").read_text())
while True:
    st = {x: c.datasets.get(s[f"{x}_B_dataset_id"]).model_dump(mode="json").get("status") for x in styles}
    if all(v not in ("running", "pending", "queued", "awaiting_input") for v in st.values()):
        break
    time.sleep(30)
print(st, flush=True)
for x in styles:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "grow_adaption.py"), "download", x],
                   env={**os.environ, "BLUEPRINT": "B"})
