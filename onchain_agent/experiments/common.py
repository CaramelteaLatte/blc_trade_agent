import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "research/experiments_123_v1/plan.json"
OUTPUT = ROOT / "reports/experiments-123-v1"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def now():
    return datetime.now(timezone.utc).isoformat()


def plan():
    value = json.loads(PLAN.read_text())
    frozen = PLAN.with_name("registration.json")
    if frozen.exists() and json.loads(frozen.read_text())["plan_sha256"] != digest(PLAN):
        raise ValueError("Registered experiment plan changed")
    return value


def register():
    from ..forecasting import load_bundle
    bundle, manifest = load_bundle()
    frozen = PLAN.with_name("registration.json")
    if frozen.exists():
        plan()
        return
    save(frozen, {"registered_at_utc": now(), "plan_sha256": digest(PLAN),
         "frozen_forecast_bundle_sha256": digest(ROOT / "reports/forecasting/eth-hourly-v1/bundle.json"),
         "forecast_core_sha256": manifest["source_sha256"],
         "preexisting_exposure": "September-November 20 historical results already opened; November 24-25 inspected by online engineering. Remaining planned days not yet loaded for this experiment."})


if __name__ == "__main__":
    register()
    print("Registered experiment plan without reading the new test period.")
