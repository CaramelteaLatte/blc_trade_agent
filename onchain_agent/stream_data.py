"""Resumable RPC windows with immutable snapshots, separate from historical raw."""

import hashlib
import json
import os
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from .data_tools import ROOT, POOL, DataError, sha256
from .live_data import LiveCollector, pool_metadata
from .research import decode_swap, utc
from .raw_data import SWAP
from .rpc import RpcClient, RpcSettings, RpcError, block_header, quantity
from .stream_rpc import PersistentRpcClient

STREAM_ROOT = ROOT / "data/live_stream"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".write-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(canonical(value) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def stream_rpc():
    # Keep the existing free-tier-compatible 10-block chunks and four workers.
    return PersistentRpcClient(replace(RpcSettings.from_environment(), deadline_seconds=600, max_requests=10000))


def validate_logs(logs, first, last, *, headers=None):
    """Validate identities, ordering, per-block consistency, timestamps and Swap ABI."""
    ordered = sorted(logs, key=lambda log: tuple(quantity(log[k]) for k in ("blockNumber", "transactionIndex", "logIndex")))
    seen, block_values, previous_time = set(), {}, None
    for log in ordered:
        number = quantity(log["blockNumber"])
        stamp = quantity(log["blockTimestamp"])
        if log.get("address", "").lower() != POOL or log.get("removed") is not False or not first <= number <= last:
            raise DataError("Invalid pool, removed log or out-of-range block in stream.")
        for name in ("blockHash", "transactionHash"):
            value = log.get(name, "")
            if not isinstance(value, str) or not value.startswith("0x") or len(value) != 66:
                raise DataError("Invalid stream log hash.")
            try:
                bytes.fromhex(value[2:])
            except ValueError:
                raise DataError("Invalid stream log hash.") from None
        key = (number, quantity(log["logIndex"]))
        if key in seen:
            raise DataError("Duplicate stream log identity.")
        seen.add(key)
        identity = (log["blockHash"].lower(), stamp)
        if number in block_values and block_values[number] != identity:
            raise DataError("Conflicting stream block timestamp/hash.")
        block_values[number] = identity
        if headers and number in headers and identity != (headers[number]["hash"], headers[number]["timestamp"]):
            raise DataError("Stream log disagrees with block header.")
        if previous_time is not None and stamp < previous_time:
            raise DataError("Nonmonotone stream timestamps.")
        previous_time = stamp
        topics = log.get("topics")
        if not isinstance(topics, list) or not topics:
            raise DataError("Missing stream event topics.")
        if topics[0] == SWAP:
            decode_swap(log)
    return ordered


class WindowCollector(LiveCollector):
    def __init__(self, rpc=None, root=STREAM_ROOT, progress=None):
        super().__init__(rpc=rpc if rpc is not None else stream_rpc(), root=Path(root), progress=progress)
        self.cache_hits = 0
        self.cache_repairs = 0

    def chunk(self, first, last):
        # Verify each distinct original anchor once per collection. If it remains
        # canonical, its ancestors remain unchanged; avoid a header request per chunk.
        path = self.root / "chunks" / f"{first}-{last}.json"
        if path.exists():
            try:
                stored = json.loads(path.read_text())
                anchor = stored["anchor"]
                if (stored["first"] != first or stored["last"] != last
                        or anchor["number"] > self.collection_anchor["number"]
                        or self.block(anchor["number"])["hash"] != anchor["hash"]):
                    raise DataError("Cache boundary mismatch.")
                if stored["logs_sha256"] != digest(stored["logs"]):
                    raise DataError("Cache content hash mismatch.")
                logs = validate_logs(stored["logs"], first, last)
                self.cache_hits += 1
                return logs
            except (ValueError, KeyError, TypeError, OSError):
                # Repair only cache, never an issued forecast or its input snapshot.
                self.cache_repairs += 1
        logs = self.fetch_range(first, last)
        missing = {quantity(log["blockNumber"]) for log in logs if "blockTimestamp" not in log}
        headers = {}
        for number in missing:
            headers[number] = block_header(self.rpc, number)
        for log in logs:
            if "blockTimestamp" not in log:
                log["blockTimestamp"] = hex(headers[quantity(log["blockNumber"])]["timestamp"])
        logs = validate_logs(logs, first, last, headers=headers)
        atomic_json(path, {"first": first, "last": last, "anchor": self.collection_anchor,
                           "logs": logs, "logs_sha256": digest(logs)})
        return logs

    def collect_window(self, start, end, finality="latest"):
        if type(start) is not int or type(end) is not int or not 0 < end - start <= 26 * 3600:
            raise DataError("Stream window must be positive and at most 26 hours.")
        if finality not in {"latest", "finalized"}:
            raise DataError("Unsupported stream finality.")
        started = time.monotonic()
        self.blocks = {}
        self.cache_hits = self.cache_repairs = 0
        self.progress("连接 RPC，定位完整输入窗口并检查链与池元数据…")
        anchor = block_header(self.rpc, finality)
        self.collection_anchor = anchor
        self.blocks[anchor["number"]] = anchor
        if anchor["timestamp"] < end:
            raise RpcError("Selected chain head has not reached the window end.", code="head_not_ready")
        first = self.lower_bound(start, anchor["number"])
        last = self.lower_bound(end, anchor["number"]) - 1
        metadata = pool_metadata(self.rpc, last)
        if metadata["fee"] != 500:
            raise DataError("Pool fee differs from the frozen 5 bps assumption.")
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
        folder = self.root / "windows" / run_id
        folder.mkdir(parents=True)
        manifest = {"id": run_id, "collection_complete": False, "pool": POOL, "metadata": metadata,
                    "period_utc": {"start_inclusive": utc(start), "end_exclusive": utc(end)},
                    "requested_blocks": [first, last], "completed_block_ranges": [], "anchor": anchor,
                    "finality": finality, "provider": "Alchemy Ethereum Mainnet", "independent_verification": False}
        atomic_json(folder / "manifest.json", manifest)
        try:
            span = self.rpc.settings.block_span
            ranges = [(max(first, n), min(last, n + span - 1)) for n in range(first // span * span, last + 1, span)]
            logs = []
            with ThreadPoolExecutor(max_workers=self.rpc.settings.workers) as executor:
                last_update = time.monotonic()
                for offset in range(0, len(ranges), self.rpc.settings.workers):
                    group = ranges[offset:offset + self.rpc.settings.workers]
                    futures = [executor.submit(self.chunk, a, b) for a, b in group]
                    for bounds, future in zip(group, futures):
                        logs.extend(future.result())
                        manifest["completed_block_ranges"].append(list(bounds))
                        if len(logs) > 100000:
                            raise DataError("Stream event limit exceeded; no partial forecast.")
                    if time.monotonic() - last_update >= 10 or offset + len(group) == len(ranges):
                        self.progress(f"输入窗口：{len(manifest['completed_block_ranges'])}/{len(ranges)} 批次，{len(logs)} 条事件，复用 {self.cache_hits} 批缓存")
                        atomic_json(folder / "manifest.json", manifest)
                        last_update = time.monotonic()
            logs = validate_logs(logs, first, last)
            if any(not start <= quantity(log["blockTimestamp"]) < end for log in logs):
                raise DataError("Stream log timestamp outside the requested window.")
            if block_header(self.rpc, anchor["number"])["hash"] != anchor["hash"]:
                raise RpcError("Anchor reorganized; no forecast may use this snapshot.", code="chain_reorganization")
            raw = b"".join(canonical(log) + b"\n" for log in logs)
            if len(raw) > 128 * 1024 * 1024:
                raise DataError("Stream byte limit exceeded.")
            (folder / "events.ndjson").write_bytes(raw)
            manifest.update(collection_complete=True, logs=len(logs), bytes=len(raw), snapshot_sha256=sha256(folder / "events.ndjson"),
                            cache_hits=self.cache_hits, cache_repairs=self.cache_repairs, rpc_requests=self.rpc.request_count,
                            rate_limit_responses=getattr(self.rpc, "rate_limit_responses", 0),
                            elapsed_seconds=round(time.monotonic() - started, 3), completed_at_utc=datetime.now(timezone.utc).isoformat(),
                            source_sha256={name: sha256(ROOT / "onchain_agent" / name) for name in ("stream_data.py", "rpc.py", "stream_rpc.py")})
            atomic_json(folder / "manifest.json", manifest)
            return logs, manifest, folder
        except (ValueError, OSError, KeyError, TypeError) as exc:
            manifest.update(reason=str(exc), failure_code=getattr(exc, "code", "invalid_stream_data"),
                            cache_hits=self.cache_hits, rpc_requests=self.rpc.request_count)
            atomic_json(folder / "manifest.json", manifest)
            raise
