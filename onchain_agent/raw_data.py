"""Validate a local UTC snapshot and derive metrics without processed inputs."""

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path

POOL = "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"
SWAP = "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67"
MINT = "0x7a53080ba414158be7ec69b987b5fb7d07dee101fe85488f0853ae16239d0bde"
BURN = "0x0c396cd989a39f4459b5fa1aed6a9a8dcdbc45908acfd67e028cd568da98982c"
TOKEN0_SCALE = 10**6
LARGE_TRADE_RAW = 100000 * TOKEN0_SCALE


class DataError(ValueError):
    """A request cannot be answered from validated local inputs."""

    def __init__(self, message, *, code="invalid_local_data", details=None):
        super().__init__(message)
        self.code = code
        self.details = details or {}


def require(condition, reason, *, code="invalid_local_data"):
    if not condition:
        raise DataError(reason, code=code)


def load_day(root: Path, day: str) -> dict:
    """Check one day only. Fetch status is provenance, never a source of metrics.

    The complete flag and block ranges are collector assertions, not independent
    proof that every mainnet event was included. Original bytes are hashed.
    """
    try:
        return _load_day(root, day)
    except DataError as exc:
        raise DataError(f"{day}: invalid raw snapshot or fetch status: {exc}",
                        code=exc.code, details={**exc.details, "date_utc": day}) from None
    except FileNotFoundError as exc:
        code = "missing_fetch_status" if Path(exc.filename).name.startswith("fetch_status_") else "missing_raw"
        raise DataError(f"{day}: invalid raw snapshot or fetch status: {exc}",
                        code=code, details={"date_utc": day}) from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise DataError(f"{day}: invalid raw snapshot or fetch status: {exc}",
                        details={"date_utc": day}) from None


def _load_day(root: Path, day: str) -> dict:
    raw_path = root / "raw" / f"events_{day}.ndjson"
    status_path = root / "raw" / f"fetch_status_{day}.json"
    raw, status_bytes = raw_path.read_bytes(), status_path.read_bytes()
    status = json.loads(status_bytes)
    require(status["date_utc"] == day, "fetch status date mismatch")
    require(status["pool"].lower() == POOL, "unexpected pool in fetch status")
    require(status["complete"] is True, "fetch is incomplete; full-day metrics are unavailable",
            code="incomplete_collection")
    first, last = status["first_block"], status["last_block"]
    require(type(first) is int and type(last) is int and 0 <= first <= last,
            "invalid requested block bounds")
    require(status["last_completed_block"] == last, "fetch did not reach the final requested block",
            code="incomplete_collection")
    require(status["bytes"] in (len(raw), len(raw.replace(b"\r\n", b"\n"))), "fetch byte count mismatch")
    counts, topics = Counter(), Counter()
    seen, transactions, swaps = set(), set(), []
    previous_order, previous_time = None, None
    observed_blocks, observed_times = [], []
    volume_raw = 0
    for line_number, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        log = json.loads(line)
        require(log["address"].lower() == POOL, f"wrong pool on line {line_number}")
        require(log.get("removed") is False, f"removed or unconfirmed log on line {line_number}")
        block, tx_index, index = (int(log[key], 16) for key in ("blockNumber", "transactionIndex", "logIndex"))
        timestamp = int(log["blockTimestamp"], 16)
        require(first <= block <= last and tx_index >= 0 and index >= 0, "log outside requested block bounds")
        require(datetime.fromtimestamp(timestamp, timezone.utc).date().isoformat() == day,
                f"log outside UTC day on line {line_number}")
        tx_hash = log["transactionHash"].lower()
        require(tx_hash.startswith("0x") and len(tx_hash) == 66 and len(bytes.fromhex(tx_hash[2:])) == 32,
                "invalid transaction hash")
        key = (tx_hash, index)
        require(key not in seen, f"duplicate log on line {line_number}", code="duplicate_log")
        seen.add(key)
        order = (block, tx_index, index)
        require(previous_order is None or order > previous_order, "logs are not in block/transaction/log order")
        require(previous_time is None or timestamp >= previous_time, "timestamps are not monotone")
        previous_order, previous_time = order, timestamp
        observed_blocks.append(block)
        observed_times.append(timestamp)
        topic = log["topics"][0].lower()
        topics[topic] += 1
        counts["event_count"] += 1
        if topic != SWAP:
            continue
        require(log["data"].startswith("0x"), "invalid Swap data encoding")
        payload = bytes.fromhex(log["data"][2:])
        require(len(payload) == 160 and len(log["topics"]) == 3, "invalid Swap ABI shape")
        amount = abs(int.from_bytes(payload[:32], "big", signed=True))
        volume_raw += amount
        counts["large_trade_count"] += amount >= LARGE_TRADE_RAW
        transactions.add(tx_hash)
        swaps.append((amount, block, index, tx_hash))
    require(type(status["logs"]) is int and status["logs"] == counts["event_count"], "fetch log count mismatch")
    # Integer accumulation before Decimal conversion avoids float rounding.
    with localcontext() as context:
        context.prec = 28
        volume = Decimal(volume_raw) / TOKEN0_SCALE
        n = topics[SWAP]
        metrics = {
            "event_count": counts["event_count"], "swap_count": n,
            "mint_count": topics[MINT], "burn_count": topics[BURN],
            "other_event_count": counts["event_count"] - n - topics[MINT] - topics[BURN],
            "unique_swap_transactions": len(transactions),
            "large_trade_count": counts["large_trade_count"], "usdc_volume": format(volume, "f"),
            "mean_swap_usdc": format(volume / n, "f") if n else None,
            "large_trade_frequency": format(Decimal(counts["large_trade_count"]) / n, "f") if n else None,
        }
        top = [{"usdc": format(Decimal(amount) / TOKEN0_SCALE, "f"), "block_number": block,
                "log_index": index, "transaction_hash": tx}
               for amount, block, index, tx in sorted(swaps, key=lambda x: (-x[0], x[1], x[2]))[:5]]
    return {
        "date_utc": day, **metrics, "pool": POOL, "largest_swap_evidence": top,
        "snapshot_sha256": hashlib.sha256(raw).hexdigest(),
        "fetch_status_sha256": hashlib.sha256(status_bytes).hexdigest(),
        "requested_blocks": [first, last], "actual_file_bytes": len(raw), "fetch_status_bytes": status["bytes"],
        "observed_blocks": [observed_blocks[0], observed_blocks[-1]] if observed_blocks else None,
        "observed_timestamps_utc": [datetime.fromtimestamp(t, timezone.utc).isoformat()
                                    for t in (observed_times[0], observed_times[-1])] if observed_times else None,
        "topic_counts": dict(topics), "_log_keys": seen, "_swap_transactions": transactions,
    }
