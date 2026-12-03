#!/usr/bin/env python3
"""Audit the raw CSV against the capstone's expected dataset description.

This is read-only: it does not clean, alter, or rewrite the source CSV.
It streams the input to keep memory use bounded apart from the transaction-ID
set needed to count global duplicates.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

EXPECTED_COLUMNS = [
    "transaction_id", "user_id", "product_id", "product_category",
    "sub_category", "product_price", "discount_percent", "final_price",
    "quantity", "transaction_date", "payment_mode", "order_status",
    "delivery_date", "delivery_days", "return_flag", "return_reason",
    "return_date", "seller_rating", "customer_rating", "buyer_state",
    "seller_state", "customer_segment", "gst_amount", "shipping_cost",
    "refund_amount", "device_type", "browser_type", "session_duration_min",
    "has_reviews", "loyalty_member",
]
NUMERIC_COLUMNS = [
    "user_id", "product_price", "discount_percent", "final_price", "quantity",
    "delivery_days", "return_flag", "seller_rating", "customer_rating",
    "gst_amount", "shipping_cost", "refund_amount", "session_duration_min",
    "has_reviews",
]
DATE_COLUMNS = ["transaction_date", "delivery_date", "return_date"]
CATEGORICAL_COLUMNS = [
    "product_category", "sub_category", "payment_mode", "order_status",
    "return_reason", "buyer_state", "seller_state", "customer_segment",
    "device_type", "browser_type", "loyalty_member",
]


def parse_dates(values: pd.Series) -> pd.Series:
    text = values.astype("string").str.strip()
    try:
        return pd.to_datetime(text, format="mixed", dayfirst=True, errors="coerce")
    except (TypeError, ValueError):
        return pd.to_datetime(text, dayfirst=True, errors="coerce")


def pct(count: int, total: int) -> float:
    return (count / total * 100.0) if total else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/raw/ecommerce-transactions-raw.csv")
    ap.add_argument("--outdir", default="data/processed")
    ap.add_argument("--chunksize", type=int, default=100_000)
    args = ap.parse_args()

    source = Path(args.input)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        raise FileNotFoundError(
            f"Raw dataset not found: {source}. Place the supplied CSV at this path "
            "or pass --input with its actual location."
        )

    file_bytes = source.stat().st_size
    raw_rows = 0
    null_counts: Counter = Counter()
    anomaly: Counter = Counter()
    transaction_ids: set[str] = set()
    duplicate_ids = 0
    distinct_values = {c: set() for c in CATEGORICAL_COLUMNS}
    numeric_stats = {
        c: {"min": None, "max": None, "non_null": 0}
        for c in NUMERIC_COLUMNS
    }
    date_stats = {
        c: {"min": None, "max": None, "nonempty": 0, "parse_failures": 0}
        for c in DATE_COLUMNS
    }
    detected_dtypes = {}
    expected_present = None
    first_chunk = True

    for chunk in pd.read_csv(source, chunksize=args.chunksize, low_memory=False):
        raw_rows += len(chunk)
        if first_chunk:
            detected_dtypes = {c: str(t) for c, t in chunk.dtypes.items()}
            expected_present = set(chunk.columns)
            first_chunk = False

        null_counts.update(chunk.isna().sum().to_dict())

        for col in CATEGORICAL_COLUMNS:
            if col in chunk:
                values = chunk[col].dropna().astype("string").str.strip()
                distinct_values[col].update(values.dropna().unique().tolist())

        for col in NUMERIC_COLUMNS:
            if col not in chunk:
                continue
            values = pd.to_numeric(chunk[col], errors="coerce")
            stat = numeric_stats[col]
            if values.notna().any():
                lo, hi = float(values.min()), float(values.max())
                stat["min"] = lo if stat["min"] is None else min(stat["min"], lo)
                stat["max"] = hi if stat["max"] is None else max(stat["max"], hi)
                stat["non_null"] += int(values.notna().sum())

        if "transaction_id" in chunk:
            ids = chunk["transaction_id"].astype("string").str.strip()
            anomaly["transaction_id_blank"] += int(ids.isna().sum() + ids.eq("").sum())
            for value in ids.dropna().tolist():
                if value == "":
                    continue
                if value in transaction_ids:
                    duplicate_ids += 1
                else:
                    transaction_ids.add(value)

        # Source numeric quality claims.
        def num(col):
            return pd.to_numeric(chunk[col], errors="coerce") if col in chunk else pd.Series(np.nan, index=chunk.index)

        user_id = num("user_id")
        price = num("product_price")
        discount = num("discount_percent")
        final_price = num("final_price")
        qty = num("quantity")
        delivery_days = num("delivery_days")
        seller_rating = num("seller_rating")
        customer_rating = num("customer_rating")
        gst = num("gst_amount")
        shipping = num("shipping_cost")
        refund = num("refund_amount")
        session = num("session_duration_min")
        return_flag = num("return_flag")

        for key, mask in {
            "negative_user_id": user_id.lt(0),
            "product_price_negative": price.lt(0),
            "product_price_zero": price.eq(0),
            "product_price_over_50000": price.gt(50_000),
            "product_price_over_200000": price.gt(200_000),
            "product_price_over_500000": price.gt(500_000),
            "discount_negative": discount.lt(0),
            "discount_over_100": discount.gt(100),
            "discount_missing": discount.isna(),
            "final_price_formula_mismatch_gt_0_01":
                (final_price - price * (1 - discount / 100)).abs().gt(0.01),
            "quantity_zero": qty.eq(0),
            "quantity_negative": qty.lt(0),
            "seller_rating_outside_1_5": ~seller_rating.between(1, 5) & seller_rating.notna(),
            "customer_rating_outside_1_5": ~customer_rating.between(1, 5) & customer_rating.notna(),
            "gst_negative": gst.lt(0),
            "gst_zero": gst.eq(0),
            "shipping_negative": shipping.lt(0),
            "shipping_over_500": shipping.gt(500),
            "refund_negative": refund.lt(0),
            "session_over_300": session.gt(300),
            "session_over_600": session.gt(600),
            "session_over_1200": session.gt(1200),
        }.items():
            anomaly[key] += int(mask.sum())

        if "order_status" in chunk:
            status_returned = chunk["order_status"].astype("string").str.strip().str.casefold().eq("returned")
            normalized_flag = return_flag.eq(1)
            anomaly["order_status_return_flag_conflicts"] += int((status_returned != normalized_flag).sum())

        if "return_reason" in chunk:
            reason_present = chunk["return_reason"].astype("string").str.strip().ne("")
            anomaly["return_reason_present_on_nonreturn"] += int((reason_present & return_flag.eq(0)).sum())

        if "return_date" in chunk and "transaction_date" in chunk:
            return_date = parse_dates(chunk["return_date"])
            txn_date = parse_dates(chunk["transaction_date"])
            anomaly["return_date_before_transaction"] += int((return_date < txn_date).sum())

        if "delivery_date" in chunk and "transaction_date" in chunk:
            delivery_date = parse_dates(chunk["delivery_date"])
            txn_date = parse_dates(chunk["transaction_date"])
            anomaly["delivery_before_transaction"] += int((delivery_date < txn_date).sum())
            anomaly["delivery_date_missing"] += int(chunk["delivery_date"].isna().sum())
            anomaly["delivery_date_parse_failures"] += int(
                (chunk["delivery_date"].notna() & delivery_date.isna()).sum()
            )

        for col in DATE_COLUMNS:
            if col in chunk:
                original = chunk[col].astype("string").str.strip()
                nonempty = original.notna() & original.ne("")
                parsed = parse_dates(chunk[col])
                date_stats[col]["nonempty"] += int(nonempty.sum())
                date_stats[col]["parse_failures"] += int((nonempty & parsed.isna()).sum())
                if parsed.notna().any():
                    lo, hi = parsed.min(), parsed.max()
                    date_stats[col]["min"] = str(lo.date()) if date_stats[col]["min"] is None else min(date_stats[col]["min"], str(lo.date()))
                    date_stats[col]["max"] = str(hi.date()) if date_stats[col]["max"] is None else max(date_stats[col]["max"], str(hi.date()))

    columns = list(expected_present or [])
    missing_expected = [c for c in EXPECTED_COLUMNS if c not in (expected_present or set())]
    extra_columns = [c for c in columns if c not in EXPECTED_COLUMNS]
    id_nulls = int(null_counts.get("transaction_id", 0))
    duplicate_pct = pct(duplicate_ids, raw_rows)
    file_mb = file_bytes / 1_000_000
    file_mib = file_bytes / (1024 ** 2)

    # Every stated claim is checked against observed source counts. "Approximate"
    # claims use transparent tolerances; exact source stats remain in the JSON/CSV.
    claims = [
        ("File size ~300 MB", "File size", file_mb, "250-350 MB expected", 250 <= file_mb <= 350),
        ("~2M rows", "Raw rows", raw_rows, "1.8M-2.2M expected", 1_800_000 <= raw_rows <= 2_200_000),
        ("30 original columns", "Column count", len(columns), "Exactly 30 expected", len(columns) == 30),
        ("Transaction ID duplicates ~1.5%", "Duplicate rows %", duplicate_pct, "1.0%-2.0% expected", 1.0 <= duplicate_pct <= 2.0),
        ("Transaction ID NULLs ~5%", "transaction_id missing %", pct(id_nulls, raw_rows), "4%-6% expected", 4 <= pct(id_nulls, raw_rows) <= 6),
        ("User ID negative IDs ~50", "negative_user_id", int(anomaly["negative_user_id"]), "25-100 expected", 25 <= anomaly["negative_user_id"] <= 100),
        ("Product price >₹200K outliers", "product_price_over_200000", int(anomaly["product_price_over_200000"]), "At least one expected", anomaly["product_price_over_200000"] > 0),
        ("Negative discounts ~96K", "discount_negative", int(anomaly["discount_negative"]), "85K-110K expected", 85_000 <= anomaly["discount_negative"] <= 110_000),
        ("Discounts >100% ~96K", "discount_over_100", int(anomaly["discount_over_100"]), "85K-110K expected", 85_000 <= anomaly["discount_over_100"] <= 110_000),
        ("Final-price mismatches ~100K", "final_price_formula_mismatch_gt_0_01", int(anomaly["final_price_formula_mismatch_gt_0_01"]), "80K-130K expected", 80_000 <= anomaly["final_price_formula_mismatch_gt_0_01"] <= 130_000),
        ("Transaction date range 2022-01-01 to 2024-12-31", "transaction_date range", f'{date_stats["transaction_date"]["min"]} to {date_stats["transaction_date"]["max"]}', "Exact range claimed", date_stats["transaction_date"]["min"] == "2022-01-01" and date_stats["transaction_date"]["max"] == "2024-12-31"),
        ("Delivery dates missing ~20%", "delivery_date missing %", pct(int(null_counts.get("delivery_date", 0)), raw_rows), "15%-25% expected", 15 <= pct(int(null_counts.get("delivery_date", 0)), raw_rows) <= 25),
        ("Delivery before transaction ~40K", "delivery_before_transaction", int(anomaly["delivery_before_transaction"]), "30K-50K expected", 30_000 <= anomaly["delivery_before_transaction"] <= 50_000),
        ("Seller/customer rating NULLs ~10%", "seller/customer rating missing %", (pct(int(null_counts.get("seller_rating", 0)), raw_rows), pct(int(null_counts.get("customer_rating", 0)), raw_rows)), "Each 8%-12% expected", all(8 <= pct(int(null_counts.get(c, 0)), raw_rows) <= 12 for c in ("seller_rating", "customer_rating"))),
        ("Shipping cost >₹500 ~5K", "shipping_cost_over_500", int(anomaly["shipping_over_500"]), "1K-10K expected", 1_000 <= anomaly["shipping_over_500"] <= 10_000),
        ("Session duration >600 min ~0.1%", "session_over_600", int(anomaly["session_over_600"]), "At least one expected", anomaly["session_over_600"] > 0),
    ]
    claim_rows = []
    for name, field, observed, expected_text, passed in claims:
        claim_rows.append({
            "description_claim": name,
            "observed_field": field,
            "observed_value": observed,
            "expected_or_tolerance": expected_text,
            "status": "MATCH" if passed else "MISMATCH / REVIEW",
        })

    field_rows = []
    for col in EXPECTED_COLUMNS:
        field_rows.append({
            "column": col,
            "detected_dtype": detected_dtypes.get(col, "MISSING"),
            "missing_rows": int(null_counts.get(col, 0)),
            "missing_pct": pct(int(null_counts.get(col, 0)), raw_rows),
            "min": numeric_stats.get(col, {}).get("min"),
            "max": numeric_stats.get(col, {}).get("max"),
            "distinct_non_null_values_preview": " | ".join(sorted(distinct_values[col])[:30]) if col in distinct_values else "",
        })

    report = {
        "source_file": str(source),
        "file_size_bytes": file_bytes,
        "file_size_MB_decimal": file_mb,
        "file_size_MiB_binary": file_mib,
        "raw_rows": raw_rows,
        "raw_column_count": len(columns),
        "expected_column_count": len(EXPECTED_COLUMNS),
        "missing_expected_columns": missing_expected,
        "extra_columns": extra_columns,
        "duplicate_transaction_ids": duplicate_ids,
        "duplicate_transaction_id_pct_of_rows": duplicate_pct,
        "transaction_id_nulls": id_nulls,
        "unique_non_null_transaction_ids": len(transaction_ids),
        "raw_null_counts": {k: int(v) for k, v in null_counts.items()},
        "raw_missing_pct": {k: pct(int(v), raw_rows) for k, v in null_counts.items()},
        "numeric_stats": numeric_stats,
        "date_stats": date_stats,
        "categorical_distinct_values": {k: sorted(v) for k, v in distinct_values.items()},
        "raw_anomalies": {k: int(v) for k, v in anomaly.items()},
        "detected_dtypes_first_chunk": detected_dtypes,
        "description_claim_audit": claim_rows,
        "schema_matches_30_expected_fields": not missing_expected and not extra_columns,
    }
    (outdir / "dataset_spec_audit.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    pd.DataFrame(field_rows).to_csv(outdir / "dataset_field_profile.csv", index=False)
    pd.DataFrame(claim_rows).to_csv(outdir / "dataset_description_claim_audit.csv", index=False)

    summary = {
        "raw_rows": raw_rows,
        "raw_columns": len(columns),
        "file_size_MB_decimal": round(file_mb, 2),
        "file_size_MiB_binary": round(file_mib, 2),
        "duplicate_transaction_ids": duplicate_ids,
        "transaction_id_nulls": id_nulls,
        "schema_matches": report["schema_matches_30_expected_fields"],
        "claims_matching": sum(x["status"] == "MATCH" for x in claim_rows),
        "claims_requiring_review": sum(x["status"] != "MATCH" for x in claim_rows),
        "outputs": [
            str(outdir / "dataset_spec_audit.json"),
            str(outdir / "dataset_field_profile.csv"),
            str(outdir / "dataset_description_claim_audit.csv"),
        ],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
