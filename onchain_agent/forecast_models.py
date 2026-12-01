"""Small, auditable forecasting models exported to JSON (no pickle loading)."""

import math
import statistics

import numpy as np

from .forecast_features import columns


def matrix(rows, names):
    return np.asarray([[row["features"][name] for name in names] for row in rows], dtype=float)


def fit_model(rows, target, group, kind, plan):
    y = np.asarray([r["targets"][target] for r in rows], dtype=float)
    model = {"id": group + "/" + kind, "target": target, "group": group, "kind": kind}
    if group == "baseline":
        model["constant"] = float(y.mean()) if kind == "training_mean" else 0.0
        return model
    names = columns(group)
    x = matrix(rows, names)
    model["columns"] = names
    if kind.startswith("ridge_"):
        from sklearn.linear_model import Ridge
        mean, scale = x.mean(axis=0), x.std(axis=0)
        scale[scale < 1e-12] = 1.0
        estimator = Ridge(alpha=float(kind[6:]), solver="svd").fit((x - mean) / scale, y)
        model.update(mean=mean.tolist(), scale=scale.tolist(), coefficients=estimator.coef_.tolist(), intercept=float(estimator.intercept_))
        reference = estimator.predict((x - mean) / scale)
    else:
        from sklearn.ensemble import GradientBoostingRegressor
        estimator = GradientBoostingRegressor(**plan["boosting"], random_state=plan["random_seed"]).fit(x, y)
        trees = []
        for item in estimator.estimators_.ravel():
            tree = item.tree_
            trees.append({"left": tree.children_left.tolist(), "right": tree.children_right.tolist(),
                          "feature": tree.feature.tolist(), "threshold": tree.threshold.tolist(),
                          "value": tree.value[:, 0, 0].tolist()})
        model.update(initial=float(estimator.init_.constant_.ravel()[0]), learning_rate=estimator.learning_rate, trees=trees)
        reference = estimator.predict(x)
    if target == "volatility":
        reference = np.maximum(reference, 0)
    if not np.allclose(predict(model, rows), reference, rtol=1e-10, atol=1e-10):
        raise ValueError("JSON model export disagrees with fitted estimator.")
    return model


def predict(model, rows):
    kind, target = model["kind"], model["target"]
    if model["group"] == "baseline":
        values = (np.asarray([r["features"]["rv_1h" if target == "volatility" else "return_1h"] for r in rows])
                  if kind == "persistence" else np.full(len(rows), model["constant"]))
    else:
        x = matrix(rows, model["columns"])
        if kind.startswith("ridge_"):
            values = ((x - model["mean"]) / model["scale"]) @ np.asarray(model["coefficients"]) + model["intercept"]
        else:
            # sklearn trees compare float32 feature values to double thresholds.
            x = x.astype(np.float32)
            values = np.full(len(rows), model["initial"])
            for tree in model["trees"]:
                for i, row in enumerate(x):
                    node = 0
                    while tree["left"][node] >= 0:
                        node = tree["left"][node] if row[tree["feature"][node]] <= tree["threshold"][node] else tree["right"][node]
                    values[i] += model["learning_rate"] * tree["value"][node]
    return np.maximum(values, 0) if target == "volatility" else values


def scores(actual, predicted, target):
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    errors = predicted - actual
    result = {"samples": len(actual), "mae_bps": float(np.mean(np.abs(errors))),
              "rmse_bps": float(np.sqrt(np.mean(errors**2)))}
    if target == "return":
        decided = predicted != 0
        result["direction_decision_fraction"] = float(np.mean(decided))
        result["direction_accuracy_when_nonzero"] = float(np.mean(np.sign(actual[decided]) == np.sign(predicted[decided]))) if decided.any() else None
    return result


def residual_radius(actual, predicted, alpha):
    residuals = sorted(abs(float(a) - float(p)) for a, p in zip(actual, predicted))
    n = len(residuals)
    rank = math.ceil((n + 1) * (1 - alpha))
    if not n or not 1 <= rank <= n:
        raise ValueError("Too few calibration observations for the requested interval.")
    return residuals[rank - 1]


def interval(model, predicted):
    values = np.asarray(predicted)
    radius = model["calibration_radius_bps"]
    lower, upper = values - radius, values + radius
    return (np.maximum(lower, 0) if model["target"] == "volatility" else lower), upper


def fit_target(train, validation, calibration, target, plan):
    models, val_scores = {}, {}
    baseline_kinds = ["training_mean", "persistence"] + (["zero"] if target == "return" else [])
    candidates = [("baseline", k) for k in baseline_kinds]
    kinds = [f"ridge_{a:g}" for a in plan["ridge_alphas"]] + ["boosting"]
    candidates += [(group, kind) for group in plan["feature_groups"] for kind in kinds]
    actual_validation = [r["targets"][target] for r in validation]
    for group, kind in candidates:
        model = fit_model(train, target, group, kind, plan)
        models[model["id"]] = model
        val_scores[model["id"]] = scores(actual_validation, predict(model, validation), target)
    choose = lambda ids: min(ids, key=lambda key: (val_scores[key]["mae_bps"], key))
    winners = {group: choose([key for key, m in models.items() if m["group"] == group]) for group in ("common", "combined")}
    combined_kind = models[winners["combined"]]["kind"]
    for group in plan["feature_groups"]:
        if group.startswith("without_"):
            winners[group] = group + "/" + combined_kind
    baseline_ids = [key for key, m in models.items() if m["group"] == "baseline"]
    selected = choose(baseline_ids + [winners["common"], winners["combined"]])
    retained = {key: models[key] for key in dict.fromkeys(baseline_ids + list(winners.values()))}
    actual_calibration = [r["targets"][target] for r in calibration]
    for model in retained.values():
        model["calibration_radius_bps"] = residual_radius(actual_calibration, predict(model, calibration), plan["alpha"])
        model["calibration_samples"] = len(calibration)
    return {"selected_id": selected, "group_winners": winners, "models": retained,
            "validation_scores": val_scores,
            "selection": "MAE on validation only; primary choice among baselines, common and combined. Ablations use the combined winner's estimator configuration. No refit after selection."}


def threshold_bps(plan):
    costs = plan["trade_assumptions"]
    side = sum(costs[k] for k in ("fee_bps_per_side", "slippage_bps_per_side", "gas_bps_per_side"))
    return -2 * 10000 * math.log1p(-side / 10000) + costs["buffer_bps"]


def signal(lower, upper, plan):
    threshold = threshold_bps(plan)
    return "buy" if lower > threshold else "sell" if upper < -threshold else "observe"


def backtest(rows, predictions, plan):
    """Independent long-only round trips with delayed price proxies; no shorting."""
    costs = plan["trade_assumptions"]
    side = sum(costs[k] for k in ("fee_bps_per_side", "slippage_bps_per_side", "gas_bps_per_side")) / 10000
    equity, peak, drawdown, trades, wins = 1.0, 1.0, 0.0, 0, 0
    curve, skipped = [], 0
    for row, pred in zip(rows, predictions):
        action = signal(pred["return_lower_bps"], pred["return_upper_bps"], plan)
        pnl = 0.0
        if action == "buy":
            if row["delayed_return_bps"] is None:
                skipped += 1
            else:
                pnl = math.exp(row["delayed_return_bps"] / 10000) * (1 - side)**2 - 1
                equity *= 1 + pnl
                trades += 1
                wins += pnl > 0
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
        curve.append({"decision_utc": row["decision_utc"], "research_signal": action,
                      "net_trade_return": pnl, "equity": equity})
    executable = [r for r in rows if r["delayed_return_bps"] is not None]
    hold = (executable[-1]["exit_price"] / executable[0]["entry_price"] * (1 - side)**2 - 1) if executable else None
    return {"trades": trades, "skipped_unpriced_entries": skipped, "net_return_pct": (equity - 1) * 100,
            "max_drawdown_at_trade_closes_pct": drawdown * 100, "win_rate": wins / trades if trades else None,
            "cash_return_pct": 0.0, "buy_and_hold_net_return_pct": hold * 100 if hold is not None else None,
            "buy_and_hold_first_decision": executable[0]["decision_utc"] if executable else None,
            "buy_and_hold_last_label_end": executable[-1]["label_end_utc"] if executable else None,
            "turnover_legs": trades * 2, "curve": curve,
            "scope": "Illustrative long-only hourly trades: enter at the first 5-minute close after decision, exit at the hour end. Spot-price proxies plus constant assumed per-leg fee/slippage/gas; no order-book or tick-liquidity execution simulation. Sell means reduce existing ETH, never open a short; this flat-start backtest trades only buy signals. Drawdown measured at trade closes, not intrahour."}
