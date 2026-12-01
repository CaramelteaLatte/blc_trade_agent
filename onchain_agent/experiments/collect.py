"""Read-only, resumable new-period acquisition; no model selection or scoring."""

import json
from dataclasses import replace
from pathlib import Path

from .common import OUTPUT, digest, now, plan, register, save
from ..research import epoch
from ..rpc import RpcSettings
from ..stream_data import WindowCollector
from ..stream_rpc import PersistentRpcClient


def collect():
    register()
    root = OUTPUT / "new_period"
    root.mkdir(parents=True, exist_ok=True)
    for day in plan()["experiment_3"]["collection_days"]:
        record = root / (day + ".json")
        if record.exists():
            prior = json.loads(record.read_text())
            if prior.get("complete") and Path(prior["events_path"]).exists() and digest(prior["events_path"]) == prior["events_sha256"]:
                print(day + " verified snapshot reused", flush=True)
                continue
        attempts = []
        for attempt in range(2):
            rpc = PersistentRpcClient(replace(RpcSettings.from_environment(), deadline_seconds=900, max_requests=2500))
            collector = WindowCollector(rpc=rpc, progress=lambda message: print(day + " " + message, flush=True))
            try:
                logs, manifest, folder = collector.collect_window(epoch(day + "T00:00:00Z"), epoch(day + "T00:00:00Z") + 86400, "finalized")
                save(record, {"date": day, "complete": True, "events_path": str(folder / "events.ndjson"),
                     "events_sha256": digest(folder / "events.ndjson"), "manifest_path": str(folder / "manifest.json"),
                     "manifest_sha256": digest(folder / "manifest.json"), "logs": len(logs), "finished_at_utc": now(),
                     "attempts": attempts + [{"attempt": attempt + 1, "requests": rpc.request_count, "status": "ok"}]})
                print(day + " complete: " + str(len(logs)) + " logs", flush=True)
                break
            except (ValueError, OSError) as exc:
                attempts.append({"attempt": attempt + 1, "status": "unavailable", "reason": str(exc).replace(rpc.settings.url, "[RPC endpoint]"), "requests": rpc.request_count})
                save(record, {"date": day, "complete": False, "attempts": attempts})
                print(day + " collection attempt failed: " + attempts[-1]["reason"], flush=True)
            finally:
                rpc.close()
    files = [json.loads((root / (day + ".json")).read_text()) for day in plan()["experiment_3"]["collection_days"]]
    save(root / "inventory.json", {"completed_at_utc": now(), "days": files, "complete_days": sum(r["complete"] for r in files)})


if __name__ == "__main__":
    collect()
