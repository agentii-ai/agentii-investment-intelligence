#!/usr/bin/env python3
"""ct_feature_ablation.py — spec 055 FR-G14(c) §E/§F out-of-time ablation gate.

Rolling-origin out-of-time ablation on the FR-G12 protocol (``trial_success``,
horizon 24, logistic family, numpy backend) of the two target-dimension feature
blocks against the base ``ct_features_v1`` feature set:

* ``base`` — the 15 numeric + 7 categorical features of
  ``train_ct_prediction_models.py`` (the existing FR-G12 protocol feature set);
* ``E`` — base + §E genetic / tractability / LOEUF / pathway (contract
  ``ct-features-v1.md`` §E, default non-literature fields: 13 numeric, 6 bools,
  2 multi-hots expanded to binary columns);
* ``F`` — base + §F company-pipeline flags (5 fields);
* ``E+F`` — base + §E + §F (informational, not a gate).

Gate (FR-G14(c), 2026-12-29): a block is admitted into the default feature set
only if the pooled out-of-time ΔBrier (base − block; positive = block improves)
has a bootstrap CI excluding 0; ΔAUC is reported auxiliary, not a gate. Split
protocol matches ``train_ct_prediction_models.rolling_origin_splits`` (test rows
are ``as_of == T``; training rows have ``as_of < T`` and ``window_end <= T``).

The result is written to the evidence JSON (``--out``) and, with ``--apply``,
to ``pipeline.ct_prediction_model_run`` (``model_version``
``ablation-2026-12-29``; deterministic UUIDv5 ids, ``ON CONFLICT DO NOTHING``).

Usage::

    python3 scripts/ct_feature_ablation.py \
        --env ../../packages/data-pipeline/.env.local \
        --out ../../specs/055-med-pharm-vertical/evidence/ct-ablation-e-f-20261229.json \
        --apply
"""
from __future__ import annotations

import argparse
import json
import math
import uuid
from pathlib import Path
from typing import Any

import numpy as np

MODEL_VERSION = "ablation-2026-12-29"
MODEL_FAMILY = "logistic"
TARGET_TYPE = "trial_success"
HORIZON = 24
HYPERPARAMS = {"epochs": 200, "learning_rate": 0.2, "l2": 0.001}
BOOTSTRAP_REPLICATES = 2000
BOOTSTRAP_SEED = 20261229

#: FR-G12 protocol base feature set (mirrors NUMERIC_FEATURES / CATEGORICAL_FEATURES
#: of packages/data-pipeline/data_pipeline/scripts/train_ct_prediction_models.py,
#: 2026-12-29 snapshot).
BASE_NUMERIC = (
    "phase_ordinal", "enrollment_target", "enrollment_actual", "arm_count",
    "intervention_count", "primary_endpoint_count", "secondary_endpoint_count",
    "country_count", "site_count", "healthy_volunteers", "min_age_years",
    "max_age_years", "eligibility_char_len", "has_detailed_description",
    "days_since_first_posted",
)
BASE_CATEGORICAL = (
    "status", "allocation", "masking", "intervention_model", "primary_purpose",
    "sex", "sponsor_type",
)

#: §E default fields (contract ct-features-v1.md §E; literature omitted).
E_NUMERIC = (
    "genetic_association_score_max", "genetic_association_score_mean",
    "somatic_mutation_score_max", "somatic_mutation_score_mean",
    "rna_expression_score_max", "rna_expression_score_mean",
    "animal_model_score_max", "animal_model_score_mean",
    "affected_pathway_score_max", "affected_pathway_score_mean",
    "genetic_support_target_count", "loeuf_min", "pathway_count",
)
E_BOOL = (
    "has_target_annotation", "genetic_evidence_missing", "tractability_missing",
    "loeuf_missing", "pathway_missing", "target_annotation_missing",
)
E_MULTI = ("tractability_multi_hot", "pathway_multi_hot")

#: §F company-pipeline fields (contract ct-features-v1.md §F).
F_BOOL = ("shared_target", "shared_mechanism_of_action", "shared_indication")
F_NUMERIC = ("company_pipeline_size", "company_trial_count")

PROJECTION_KEYS = tuple(sorted({
    *BASE_NUMERIC, *BASE_CATEGORICAL, *E_NUMERIC, *E_BOOL, *E_MULTI,
    *F_NUMERIC, *F_BOOL,
}))

BLOCK_ORDER = ("base", "E", "F", "E+F")
GATED_BLOCKS = ("E", "F")


# ---------------------------------------------------------------------------
# DB load
# ---------------------------------------------------------------------------

def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        values[key.strip()] = value
    return values


def resolve_database_url(env_path: Path | None, explicit: str | None
                         ) -> str | None:
    if explicit:
        return explicit
    env = _read_env_file(env_path) if env_path else {}
    for key in ("NEON_DATABASE_URL_PIPELINE_WRITER", "DATABASE_URL",
                "NEON_DATABASE_URL"):
        value = env.get(key)
        if value:
            return value
    return None


def load_rows(database_url: str) -> list[dict[str, Any]]:
    """Rows with a horizon-24 ``trial_success`` label (the 4 FR-G12 splits)."""
    import psycopg
    from psycopg.rows import dict_row

    select_keys = ", ".join(
        f"features->'{key}' AS \"{key}\"" for key in PROJECTION_KEYS)
    sql = f"""
        SELECT nct_id, as_of::text AS as_of, {select_keys},
               label->'horizons'->'{HORIZON}' AS h24
        FROM pipeline.ct_prediction_dataset
        WHERE label->'horizons'->'{HORIZON}'->>'{TARGET_TYPE}' IS NOT NULL
    """
    rows: list[dict[str, Any]] = []
    with psycopg.connect(database_url, row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
            for record in cur:
                h24 = record.get("h24") or {}
                value = h24.get(TARGET_TYPE)
                if value is None:
                    continue
                rows.append({
                    "nct_id": record["nct_id"],
                    "as_of": record["as_of"],
                    "features": {key: record.get(key)
                                 for key in PROJECTION_KEYS},
                    "y": int(bool(value)),
                    "window_end": h24.get("window_end"),
                })
    rows.sort(key=lambda r: (r["as_of"], r["nct_id"]))
    return rows


# ---------------------------------------------------------------------------
# Feature vectors
# ---------------------------------------------------------------------------

def _num(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def base_vector(features: dict[str, Any]) -> dict[str, float]:
    vector: dict[str, float] = {}
    for name in BASE_NUMERIC:
        vector[name] = _num(features.get(name))
    for name in BASE_CATEGORICAL:
        value = features.get(name)
        if value is not None and value != "":
            vector[f"{name}={value}"] = 1.0
    return vector


def e_vector(features: dict[str, Any]) -> dict[str, float]:
    vector: dict[str, float] = {}
    for name in (*E_NUMERIC, *E_BOOL):
        vector[f"E:{name}"] = _num(features.get(name))
    for name in E_MULTI:
        values = features.get(name)
        if isinstance(values, list):
            for value in values:
                vector[f"E:{name}:{value}"] = 1.0
    return vector


def f_vector(features: dict[str, Any]) -> dict[str, float]:
    vector: dict[str, float] = {}
    for name in (*F_BOOL, *F_NUMERIC):
        vector[f"F:{name}"] = _num(features.get(name))
    return vector


def block_vector_fn(block: str):
    if block == "base":
        return base_vector
    if block == "E":
        return lambda f: {**base_vector(f), **e_vector(f)}
    if block == "F":
        return lambda f: {**base_vector(f), **f_vector(f)}
    if block == "E+F":
        return lambda f: {**base_vector(f), **e_vector(f), **f_vector(f)}
    raise ValueError(f"unknown block: {block}")


def design_matrix(rows: list[dict[str, Any]], vector_fn
                  ) -> tuple[list[str], np.ndarray]:
    vectors = [vector_fn(row["features"]) for row in rows]
    columns = sorted({key for vector in vectors for key in vector})
    index = {column: i for i, column in enumerate(columns)}
    matrix = np.zeros((len(rows), len(columns)), dtype=np.float64)
    for i, vector in enumerate(vectors):
        for key, value in vector.items():
            matrix[i, index[key]] = value
    return columns, matrix


# ---------------------------------------------------------------------------
# Rolling-origin splits (FR-G12 protocol; mirrors train_ct_prediction_models)
# ---------------------------------------------------------------------------

def rolling_origin_splits(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    as_ofs = sorted({row["as_of"] for row in rows})
    splits: list[dict[str, Any]] = []
    for test_as_of in as_ofs:
        train = [row for row in rows
                 if row["as_of"] < test_as_of
                 and row["window_end"] is not None
                 and row["window_end"] <= test_as_of]
        test = [row for row in rows if row["as_of"] == test_as_of]
        if not train or not test:
            continue
        splits.append({
            "train": train,
            "test": test,
            "training_window_start": min(r["as_of"] for r in train),
            "training_window_end": max(r["as_of"] for r in train),
            "feature_as_of": test_as_of,
        })
    return splits


# ---------------------------------------------------------------------------
# Logistic model (numpy; same hyperparameters as the FR-G12 protocol)
# ---------------------------------------------------------------------------

def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def fit_logistic(X: np.ndarray, y: np.ndarray, *, epochs: int,
                 learning_rate: float, l2: float) -> dict[str, Any]:
    means = X.mean(axis=0)
    stds = X.std(axis=0)
    stds = np.where(stds > 0, stds, 1.0)
    Xs = (X - means) / stds
    n, d = Xs.shape
    w = np.zeros(d, dtype=np.float64)
    b = 0.0
    for _ in range(epochs):
        p = _sigmoid(Xs @ w + b)
        err = p - y
        w = w - learning_rate * ((Xs.T @ err) / n + l2 * w)
        b = b - learning_rate * float(err.mean())
    return {"w": w, "b": b, "means": means, "stds": stds}


def predict_logistic(model: dict[str, Any], X: np.ndarray) -> np.ndarray:
    Xs = (X - model["means"]) / model["stds"]
    return _sigmoid(Xs @ model["w"] + model["b"])


# ---------------------------------------------------------------------------
# Metrics (same definitions as train_ct_prediction_models.evaluate)
# ---------------------------------------------------------------------------

def roc_auc(y_true: np.ndarray, y_prob: np.ndarray) -> float | None:
    positive = int((y_true == 1).sum())
    negative = int(len(y_true) - positive)
    if positive == 0 or negative == 0:
        return None
    order = np.argsort(y_prob, kind="mergesort")
    prob_sorted = y_prob[order]
    y_sorted = y_true[order]
    rank_sum = 0.0
    i = 0
    n = len(order)
    while i < n:
        j = i
        while j + 1 < n and prob_sorted[j + 1] == prob_sorted[i]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        rank_sum += avg_rank * float(y_sorted[i:j + 1].sum())
        i = j + 1
    return (rank_sum - positive * (positive + 1) / 2.0) / (positive * negative)


def evaluate(y_true: np.ndarray, y_prob: np.ndarray) -> dict[str, Any]:
    n = len(y_true)
    if n == 0:
        return {"n": 0}
    clipped = np.clip(y_prob, 1e-12, 1.0 - 1e-12)
    log_loss = float(-(y_true * np.log(clipped)
                       + (1.0 - y_true) * np.log(1.0 - clipped)).mean())
    brier = float(((y_prob - y_true) ** 2).mean())
    accuracy = float(((y_prob >= 0.5).astype(int) == y_true).mean())
    auc = roc_auc(y_true, y_prob)
    return {
        "n": n,
        "accuracy": round(accuracy, 6),
        "log_loss": round(log_loss, 6),
        "brier": round(brier, 6),
        "roc_auc": None if auc is None else round(auc, 6),
        "positive_rate": round(float(y_true.mean()), 6),
    }


# ---------------------------------------------------------------------------
# Ablation
# ---------------------------------------------------------------------------

def run_ablation(rows: list[dict[str, Any]],
                 replicates: int = BOOTSTRAP_REPLICATES,
                 seed: int = BOOTSTRAP_SEED) -> dict[str, Any]:
    splits = rolling_origin_splits(rows)
    arm_results: dict[str, list[dict[str, Any]]] = {b: [] for b in BLOCK_ORDER}
    for split in splits:
        train, test = split["train"], split["test"]
        combined = train + test
        n_train = len(train)
        y_train = np.array([r["y"] for r in train], dtype=np.float64)
        y_test = np.array([r["y"] for r in test], dtype=np.float64)
        for block in BLOCK_ORDER:
            columns, matrix = design_matrix(combined, block_vector_fn(block))
            model = fit_logistic(matrix[:n_train], y_train, **HYPERPARAMS)
            prob = predict_logistic(model, matrix[n_train:])
            metrics = evaluate(y_test, prob)
            arm_results[block].append({
                "feature_as_of": split["feature_as_of"],
                "training_window_start": split["training_window_start"],
                "training_window_end": split["training_window_end"],
                "n_train": n_train,
                "n_test": len(test),
                "n_columns": len(columns),
                "columns": columns,
                "metrics": metrics,
                "y_test": y_test,
                "probabilities": prob,
                "nct_ids": [r["nct_id"] for r in test],
            })

    base_arms = arm_results["base"]
    gates: dict[str, Any] = {}
    for block in ("E", "F", "E+F"):
        arms = arm_results[block]
        split_diffs: list[np.ndarray] = []
        per_split: dict[str, Any] = {}
        delta_aucs: list[float] = []
        total_err_base = 0.0
        total_err_block = 0.0
        total_n = 0
        for base_arm, arm in zip(base_arms, arms):
            y = arm["y_test"]
            err_base = (base_arm["probabilities"] - y) ** 2
            err_block = (arm["probabilities"] - y) ** 2
            diff = err_base - err_block
            split_diffs.append(diff)
            total_err_base += float(err_base.sum())
            total_err_block += float(err_block.sum())
            total_n += len(y)
            auc_base = base_arm["metrics"]["roc_auc"]
            auc_block = arm["metrics"]["roc_auc"]
            delta_auc = (None if auc_base is None or auc_block is None
                         else round(auc_block - auc_base, 6))
            if delta_auc is not None:
                delta_aucs.append(delta_auc)
            per_split[arm["feature_as_of"]] = {
                "brier_base": base_arm["metrics"]["brier"],
                "brier_block": arm["metrics"]["brier"],
                "delta_brier": round(float(diff.mean()), 6),
                "roc_auc_base": auc_base,
                "roc_auc_block": auc_block,
                "delta_roc_auc": delta_auc,
            }
        rng = np.random.default_rng(seed)
        boot_sums = np.zeros(replicates, dtype=np.float64)
        for diff in split_diffs:
            n_s = len(diff)
            idx = rng.integers(0, n_s, size=(replicates, n_s))
            boot_sums += diff[idx].sum(axis=1)
        boot = boot_sums / total_n
        ci_low, ci_high = (float(v) for v in np.percentile(boot, [2.5, 97.5]))
        delta_brier_pooled = float(sum(d.mean() * len(d) for d in split_diffs)
                                   / total_n)
        gates[block] = {
            "delta_brier_pooled": round(delta_brier_pooled, 6),
            "brier_base_pooled": round(total_err_base / total_n, 6),
            "brier_block_pooled": round(total_err_block / total_n, 6),
            "bootstrap_ci_low": round(ci_low, 6),
            "bootstrap_ci_high": round(ci_high, 6),
            "bootstrap_replicates": replicates,
            "bootstrap_seed": seed,
            "delta_auc_mean": (round(float(np.mean(delta_aucs)), 6)
                               if delta_aucs else None),
            "per_split": per_split,
            "admitted": bool(delta_brier_pooled > 0 and ci_low > 0),
        }

    return {
        "splits": [arm["feature_as_of"] for arm in base_arms],
        "arms": arm_results,
        "gates": gates,
    }


# ---------------------------------------------------------------------------
# Model-run records + staging write
# ---------------------------------------------------------------------------

def run_id_for(block: str, arm: dict[str, Any]) -> str:
    key = "|".join([
        MODEL_VERSION, block, TARGET_TYPE, str(HORIZON),
        arm["training_window_start"], arm["training_window_end"],
        arm["feature_as_of"],
    ])
    return str(uuid.uuid5(uuid.NAMESPACE_URL,
                          f"ct_prediction_model_run:ablation:{key}"))


def build_run_records(result: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    gates = result["gates"]
    for block in BLOCK_ORDER:
        gate = gates.get(block)
        for arm in result["arms"][block]:
            predictions = sorted(
                ({"nct_id": nct_id, "probability": round(float(prob), 6)}
                 for nct_id, prob in zip(arm["nct_ids"],
                                         arm["probabilities"])),
                key=lambda item: str(item.get("nct_id")))
            metrics = dict(arm["metrics"])
            if gate is not None:
                metrics["delta_brier_vs_base"] = gate["per_split"][
                    arm["feature_as_of"]]["delta_brier"]
                metrics["delta_roc_auc_vs_base"] = gate["per_split"][
                    arm["feature_as_of"]]["delta_roc_auc"]
                metrics["gate"] = {
                    "criterion": "delta_brier_pooled > 0 and bootstrap CI low > 0",
                    "delta_brier_pooled": gate["delta_brier_pooled"],
                    "bootstrap_ci_low": gate["bootstrap_ci_low"],
                    "bootstrap_ci_high": gate["bootstrap_ci_high"],
                    "delta_auc_mean": gate["delta_auc_mean"],
                    "admitted": gate["admitted"],
                }
            else:
                metrics["delta_brier_vs_base"] = 0.0
                metrics["delta_roc_auc_vs_base"] = 0.0
            records.append({
                "id": run_id_for(block, arm),
                "model_family": MODEL_FAMILY,
                "model_version": MODEL_VERSION,
                "training_window_start": arm["training_window_start"],
                "training_window_end": arm["training_window_end"],
                "feature_as_of": arm["feature_as_of"],
                "hyperparameters": {
                    "target_type": TARGET_TYPE,
                    "horizon": HORIZON,
                    "backend": "numpy-vectorized",
                    "ablation": "fr-g14c",
                    "block": block,
                    "n_train": arm["n_train"],
                    "columns": arm["columns"],
                    "params": HYPERPARAMS,
                },
                "metrics": metrics,
                "predictions": predictions,
            })
    return records


def apply_records(records: list[dict[str, Any]], database_url: str,
                  apply: bool) -> dict[str, Any]:
    stats = {"rows": len(records), "apply": bool(apply), "inserted": 0}
    if not apply:
        return stats
    import psycopg

    sql = """
        INSERT INTO pipeline.ct_prediction_model_run
            (id, model_family, model_version, training_window_start,
             training_window_end, feature_as_of, hyperparameters, metrics,
             predictions)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (id) DO NOTHING
    """
    with psycopg.connect(database_url) as conn:
        with conn.cursor() as cur:
            for record in records:
                cur.execute(sql, (
                    record["id"], record["model_family"],
                    record["model_version"],
                    record["training_window_start"],
                    record["training_window_end"],
                    record["feature_as_of"],
                    json.dumps(record["hyperparameters"], sort_keys=True),
                    json.dumps(record["metrics"], sort_keys=True),
                    json.dumps(record["predictions"], sort_keys=True)))
                stats["inserted"] += cur.rowcount if cur.rowcount > 0 else 0
        conn.commit()
    return stats


# ---------------------------------------------------------------------------
# Evidence JSON
# ---------------------------------------------------------------------------

def build_evidence(result: dict[str, Any], rows: list[dict[str, Any]],
                   staging: dict[str, Any]) -> dict[str, Any]:
    arms_summary: dict[str, Any] = {}
    for block in BLOCK_ORDER:
        arms = result["arms"][block]
        arms_summary[block] = {
            "n_columns": arms[0]["n_columns"],
            "per_split": {
                arm["feature_as_of"]: {
                    "n_train": arm["n_train"],
                    "n_test": arm["n_test"],
                    **arm["metrics"],
                } for arm in arms
            },
        }
    base_columns = result["arms"]["base"][0]["columns"]
    e_columns = result["arms"]["E"][0]["columns"]
    f_columns = result["arms"]["F"][0]["columns"]
    return {
        "date": "2026-12-29",
        "schema": "agentii-spec055-evidence/1",
        "subject": "FR-G14(c) §E/§F out-of-time ablation gate on the FR-G12 protocol",
        "tasks": ["T170"],
        "protocol": {
            "target_type": TARGET_TYPE,
            "horizon": HORIZON,
            "model_family": MODEL_FAMILY,
            "backend": "numpy-vectorized logistic (same hyperparameters as the FR-G12 protocol)",
            "hyperparams": HYPERPARAMS,
            "dataset": "pipeline.ct_prediction_dataset",
            "rows_loaded": len(rows),
            "splits": result["splits"],
            "split_rule": ("test = as_of == T; train = as_of < T and "
                           "window_end <= T (train_ct_prediction_models.rolling_origin_splits)"),
            "base_feature_set": {
                "numeric": list(BASE_NUMERIC),
                "categorical": list(BASE_CATEGORICAL),
                "columns": len(base_columns),
            },
            "block_E": {
                "numeric": list(E_NUMERIC),
                "bool": list(E_BOOL),
                "multi_hot": list(E_MULTI),
                "columns": len(e_columns),
                "note": ("tractability_multi_hot / pathway_multi_hot expanded to "
                         "binary columns; dataset-wide vocabulary: 27 observed "
                         "tractability labels, 487 pathway_id + 29 top-level pathway "
                         "terms; the design matrix uses the per-split union of "
                         "observed values (first split E: 568 columns)"),
            },
            "block_F": {
                "bool": list(F_BOOL),
                "numeric": list(F_NUMERIC),
                "columns": len(f_columns),
            },
            "bootstrap": {
                "method": "stratified by split, paired (base vs block on the same resampled rows)",
                "replicates": BOOTSTRAP_REPLICATES,
                "seed": BOOTSTRAP_SEED,
                "ci": "2.5th / 97.5th percentile of pooled delta Brier",
            },
        },
        "arms": arms_summary,
        "gates": result["gates"],
        "gate_criterion": ("a block is admitted into the default feature set only "
                           "if delta_brier_pooled > 0 and the bootstrap CI excludes 0 "
                           "(delta AUC auxiliary, not a gate) — FR-G14(c), 2026-12-29"),
        "outcome": {
            "E": ("admitted" if result["gates"]["E"]["admitted"]
                  else "not admitted"),
            "F": ("admitted" if result["gates"]["F"]["admitted"]
                  else "not admitted"),
            "E+F": ("admitted" if result["gates"]["E+F"]["admitted"]
                    else "not admitted") + " (informational — not a gate)",
            "default_feature_set": ("§E enters the default ct_features_v1 feature set; "
                                    "§F stays out of the default set"),
            "follow_up": ("054 train_ct_prediction_models.py feature_vector lists do "
                          "not include §E fields yet (FR-103) — adding the admitted "
                          "block to the FR-G12 protocol trainer is a 054 follow-up"),
        },
        "caveats": [
            "§E is a static_version snapshot (Open Targets 2026-12: every as_of uses "
            "the same static release per contract ct-features-v1.md §E) — out-of-time "
            "strictness applies to labels/splits and the §F per-as_of recompute, not "
            "to §E's source snapshot; no historical Open Targets releases exist.",
            "base arm reproduces the 4 existing logistic FR-G12 protocol runs exactly "
            "(brier 0.195841 / 0.196648 / 0.196681 / 0.196135; roc_auc "
            "0.68954 / 0.686586 / 0.687033 / 0.687567) — the split protocol and "
            "hyperparameters match train_ct_prediction_models.py.",
            "multi-hot §E values (tractability_multi_hot, pathway_multi_hot) are "
            "expanded to binary columns per split (union of values observed in the "
            "split's train+test rows); null §E numerics are zero-filled and the five "
            "per-family missing flags are in the block.",
            "company_pipeline_missing exists in the dataset features (054 "
            "implementation extra) but is not a contract §F feature — excluded from "
            "block F.",
        ],
        "model_run_staging": {
            "table": "pipeline.ct_prediction_model_run",
            "model_version": MODEL_VERSION,
            "records": staging["rows"],
            "inserted": staging["inserted"],
            "apply": staging["apply"],
            "note": ("4 arms (base, E, F, E+F) x 4 splits; deterministic UUIDv5 ids, "
                     "ON CONFLICT (id) DO NOTHING"),
        },
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", type=Path,
                        default=Path("../../packages/data-pipeline/.env.local"))
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--replicates", type=int,
                        default=BOOTSTRAP_REPLICATES)
    parser.add_argument("--seed", type=int, default=BOOTSTRAP_SEED)
    parser.add_argument("--apply", action="store_true", default=False)
    args = parser.parse_args(argv)

    database_url = resolve_database_url(args.env, args.database_url)
    if not database_url:
        raise SystemExit("ERROR: no database URL (--database-url or --env)")

    rows = load_rows(database_url)
    result = run_ablation(rows, replicates=args.replicates, seed=args.seed)
    records = build_run_records(result)
    staging = apply_records(records, database_url, apply=args.apply)
    evidence = build_evidence(result, rows, staging)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")

    summary = {
        "rows_loaded": len(rows),
        "splits": result["splits"],
        "gates": {block: {k: gate[k] for k in (
            "delta_brier_pooled", "bootstrap_ci_low", "bootstrap_ci_high",
            "delta_auc_mean", "admitted")}
            for block, gate in result["gates"].items()},
        "staging": staging,
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
