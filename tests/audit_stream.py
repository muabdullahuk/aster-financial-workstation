"""Public exchange smoke test. Fails if no recent venue event arrives for each pair."""

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stream

threading.Thread(target=stream.worker, daemon=True).start()
end = time.monotonic() + 45
while time.monotonic() < end:
    if all(stream.snapshot(k)["rows"] for k in stream.SYMBOLS):
        break
    time.sleep(0.25)
failed = False
for k in stream.SYMBOLS:
    data = stream.snapshot(k)
    r = next(iter(data["rows"]), {})
    age = time.time() - r["ms"] / 1000 if r else None
    valid = bool(r) and -5 <= age < 30
    print(
        k,
        "PASS" if valid else "FAILED",
        data["status"],
        "event millis",
        r.get("ms"),
        "age seconds",
        round(age, 2) if r else None,
    )
    failed |= not valid
sys.exit(failed)
