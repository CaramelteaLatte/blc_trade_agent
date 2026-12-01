"""Strictly backward-looking hourly features; targets are attached separately."""

import math
from collections import Counter

from .research import epoch, hourly_features, load_swaps, utc

COMMON = ["rv_1h", "rv_6h_mean", "rv_24h", "return_1h", "return_24h",
          "log_volume", "volume_ratio_24h", "log_swap_count", "large_volume_share",
          "signed_imbalance", "absolute_imbalance", "liquidity_log_change", "hour_sin", "hour_cos"]
INTERACTIONS = {"flow_large": "flow_x_large_share", "intensity_rv": "intensity_x_rv",
                "liquidity_large": "large_share_x_liquidity_change"}


def columns(group):
    if group == "common":
        return list(COMMON)
    if group == "combined":
        return COMMON + list(INTERACTIONS.values())
    if group.startswith("without_") and group[8:] in INTERACTIONS:
        return COMMON + [v for k, v in INTERACTIONS.items() if k != group[8:]]
    raise ValueError("Unknown forecast feature group.")


def augment_hours(hours, swaps):
    start = hours[0]["start"]
    extras = [{"large_raw": 0, "total_raw": 0, "signed_raw": 0, "first_liquidity": None, "last_liquidity": None}
              for _ in hours]
    for swap in swaps:
        row = extras[(swap["timestamp"] - start) // 3600]
        value = abs(swap["amount0_raw"])
        row["total_raw"] += value
        row["signed_raw"] += swap["amount0_raw"]
        if value >= 100000 * 10**6:
            row["large_raw"] += value
        if row["first_liquidity"] is None:
            row["first_liquidity"] = swap["liquidity"]
        row["last_liquidity"] = swap["liquidity"]
    for hour, extra in zip(hours, extras):
        total = extra["total_raw"]
        hour["large_volume_share"] = extra["large_raw"] / total if total else 0.0
        hour["signed_imbalance"] = extra["signed_raw"] / total if total else 0.0
        a, b = extra["first_liquidity"], extra["last_liquidity"]
        hour["liquidity_log_change"] = math.log(b / a) if a and b else None
        a, b = hour["open_price"], hour["close_price"]
        hour["return_bps"] = math.log(b / a) * 10000 if a and b else None


def feature_at(hours, index, plan):
    lookback = plan["lookback_hours"]
    window = hours[max(0, index + 1 - lookback):index + 1]
    if len(window) != lookback:
        return None, "insufficient_lookback"
    if any(b["start"] != a["end"] for a, b in zip(window, window[1:])):
        return None, "missing_hour"
    if any(h["current_rv_bps"] is None or h["return_bps"] is None for h in window):
        return None, "missing_or_stale_price_grid"
    current = window[-1]
    if current["swap_count"] < plan["minimum_hour_swaps"]:
        return None, "insufficient_recent_activity"
    if current["liquidity_log_change"] is None:
        return None, "unavailable_active_liquidity"
    volumes = [float(h["usdc_volume"]) for h in window]
    mean_volume = sum(volumes) / lookback
    ratio = volumes[-1] / mean_volume if mean_volume else 0.0
    decision_hour = (current["end"] // 3600) % 24
    flow = current["signed_imbalance"]
    large = current["large_volume_share"]
    features = {"rv_1h": current["current_rv_bps"],
                "rv_6h_mean": sum(h["current_rv_bps"] for h in window[-6:]) / 6,
                "rv_24h": math.sqrt(sum(h["current_rv_bps"]**2 for h in window)),
                "return_1h": current["return_bps"], "return_24h": sum(h["return_bps"] for h in window),
                "log_volume": math.log1p(volumes[-1]), "volume_ratio_24h": ratio,
                "log_swap_count": math.log1p(current["swap_count"]), "large_volume_share": large,
                "signed_imbalance": flow, "absolute_imbalance": abs(flow),
                "liquidity_log_change": current["liquidity_log_change"],
                "hour_sin": math.sin(2 * math.pi * decision_hour / 24),
                "hour_cos": math.cos(2 * math.pi * decision_hour / 24),
                "flow_x_large_share": flow * large,
                "intensity_x_rv": ratio * current["current_rv_bps"],
                "large_share_x_liquidity_change": large * current["liquidity_log_change"]}
    if not all(math.isfinite(value) for value in features.values()):
        return None, "nonfinite_features"
    return features, None


def build_rows(hours, grid, plan):
    by_time = {r["timestamp"]: r for r in grid}
    rows = []
    for index, current in enumerate(hours):
        decision = current["end"]
        features, reason = feature_at(hours, index, plan)
        future = hours[index + 1] if index + 1 < len(hours) else None
        targets = {"volatility": None, "return": None}
        if future is not None and future["start"] == decision:
            targets = {"volatility": future["current_rv_bps"], "return": future["return_bps"]}
        entry = by_time.get(decision + plan["trade_assumptions"]["entry_delay_seconds"])
        exit_ = by_time.get(decision + 3600)
        executable_return = None
        # A post-decision proxy must actually reference a post-decision swap.
        if entry and exit_ and entry["price"] and exit_["price"] and entry["age_seconds"] <= 300 and exit_["age_seconds"] <= 300:
            if entry["timestamp"] - entry["age_seconds"] >= decision:
                executable_return = math.log(exit_["price"] / entry["price"]) * 10000
        close = by_time.get(decision)
        rows.append({"decision_time": decision, "decision_utc": utc(decision),
                     "label_end": decision + 3600, "label_end_utc": utc(decision + 3600),
                     "features": features, "input_issue": reason, "targets": targets,
                     "close_price": current["close_price"],
                     "price_age_seconds": close["age_seconds"] if close else None,
                     "delayed_return_bps": executable_return,
                     "entry_price": entry["price"] if entry else None, "exit_price": exit_["price"] if exit_ else None})
    return rows


def dataset_rows(plan, start, end, data_dir=None, *, cutoff=None):
    raw_plan = {**plan, "start_utc": start, "end_utc_exclusive": end}
    swaps, refs = load_swaps(raw_plan, data_dir)
    if cutoff is not None:
        swaps = [s for s in swaps if s["timestamp"] < cutoff]
        # Hourly feature extraction needs aligned hours, not full future days.
        raw_plan["end_utc_exclusive"] = utc(cutoff)
    hours, grid = hourly_features(swaps, raw_plan)
    augment_hours(hours, swaps)
    return build_rows(hours, grid, plan), refs


def partition(rows, start, end):
    first, last = epoch(start), epoch(end)
    selected, exclusions = [], Counter()
    for row in rows:
        if not first <= row["decision_time"] < last:
            continue
        reason = row["input_issue"]
        if row["label_end"] > last:
            reason = "label_crosses_partition"
        if reason is None and any(v is None for v in row["targets"].values()):
            reason = "missing_target_price_grid"
        if reason:
            exclusions[reason] += 1
        else:
            selected.append(row)
    return selected, dict(exclusions)
