#!/usr/bin/env python3
"""Reproducible chunk-based cleaning pipeline for the Indian E-Commerce EDA capstone.

The pipeline preserves the source columns, deduplicates transaction_id globally,
normalizes categories/states/dates, repairs invalid monetary fields, and writes
an auditable cleaning profile. It does not silently infer a delivery SLA.
"""
from __future__ import annotations
import argparse, json, os, re, sys
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd

STATE_MAP = {
    "MH": "Maharashtra", "MAHARASHTRA": "Maharashtra",
    "DL": "Delhi", "DELHI": "Delhi", "NCT OF DELHI": "Delhi",
    "KA": "Karnataka", "KARNATAKA": "Karnataka",
    "TN": "Tamil Nadu", "TAMIL NADU": "Tamil Nadu",
    "GJ": "Gujarat", "GUJARAT": "Gujarat",
    "AP": "Andhra Pradesh", "ANDHRA PRADESH": "Andhra Pradesh",
    "UP": "Uttar Pradesh", "UTTAR PRADESH": "Uttar Pradesh",
    "WB": "West Bengal", "WEST BENGAL": "West Bengal",
    "HR": "Haryana", "HARYANA": "Haryana",
    "PN": "Punjab", "PB": "Punjab", "PUNJAB": "Punjab",
    "RJ": "Rajasthan", "RAJASTHAN": "Rajasthan",
    "MP": "Madhya Pradesh", "MADHYA PRADESH": "Madhya Pradesh",
    "OTHERS": "Others", "OTHER": "Others",
}
GST_RATE_BY_CATEGORY = {
    # Rates inferred from the median GST / (final_price * quantity) among
    # non-negative, positive-base observations in the supplied raw dataset.
    "Books": 0.05, "Clothing": 0.05, "Groceries": 0.05,
    "Home": 0.12,
    "Beauty": 0.18, "Electronics": 0.18, "Furniture": 0.18, "Sports": 0.18,
}

TEXT_COLS = ["transaction_id", "product_id", "product_category", "sub_category",
             "payment_mode", "order_status", "return_reason", "buyer_state",
             "seller_state", "customer_segment", "device_type", "browser_type",
             "loyalty_member"]
DATE_COLS = ["transaction_date", "delivery_date", "return_date"]
NUMERIC_COLS = ["user_id", "product_price", "discount_percent", "final_price", "quantity",
                "delivery_days", "return_flag", "seller_rating", "customer_rating",
                "gst_amount", "shipping_cost", "refund_amount", "session_duration_min",
                "has_reviews"]


def _strip_text(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().replace({"": pd.NA, "nan": pd.NA, "None": pd.NA})


def parse_mixed_date(series: pd.Series) -> pd.Series:
    """Parse ISO and common day-first date strings without changing ISO dates."""
    s = _strip_text(series)
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    # Fast path for ISO 8601 (the supplied file is overwhelmingly ISO);
    # retain a robust fallback for the mixed formats listed in the brief.
    iso = s.str.match(r"^\d{4}-\d{1,2}-\d{1,2}", na=False)
    if iso.any():
        out.loc[iso] = pd.to_datetime(s.loc[iso], errors="coerce", format="ISO8601")
    rest = s.notna() & ~iso
    if rest.any():
        out.loc[rest] = pd.to_datetime(s.loc[rest], errors="coerce", format="mixed", dayfirst=True)
    return out


def _norm_title(s: pd.Series) -> pd.Series:
    return _strip_text(s).str.replace(r"\s+", " ", regex=True).str.title()


def _norm_state(s: pd.Series) -> pd.Series:
    raw = _strip_text(s).str.upper().str.replace(r"\s+", " ", regex=True)
    return raw.map(STATE_MAP).fillna(raw.str.title()).fillna("Unknown")


def _jsonable(v):
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.floating,)): return float(v)
    if isinstance(v, (np.bool_,)): return bool(v)
    return v


def collect_reference_values(input_path: Path, chunksize: int = 100_000):
    """Profile raw data and calculate stable category / category-state medians."""
    value_columns = ["product_price", "discount_percent", "seller_rating",
                     "customer_rating", "shipping_cost"]
    values = {k: {} for k in value_columns}
    rating_state_values = {"seller_rating": {}, "customer_rating": {}}
    raw_nulls = Counter()
    raw_anomalies = Counter()
    category_counts = Counter()
    gst_zero_counts = Counter()
    price_over_500k_counts = Counter()
    raw_count = 0

    for chunk in pd.read_csv(input_path, chunksize=chunksize, low_memory=False):
        raw_count += len(chunk)
        raw_nulls.update(chunk.isna().sum().to_dict())
        cat = _norm_title(chunk["product_category"]).fillna("Unknown")
        buyer_state = _norm_state(chunk["buyer_state"]).fillna("Unknown")
        seller_state = _norm_state(chunk["seller_state"]).fillna("Unknown")
        category_counts.update(cat.value_counts().to_dict())

        numeric = {c: pd.to_numeric(chunk[c], errors="coerce") for c in NUMERIC_COLS}
        valid_rules = {
            "product_price": numeric["product_price"].gt(0),
            "discount_percent": numeric["discount_percent"].between(0, 100),
            "seller_rating": numeric["seller_rating"].between(1, 5),
            "customer_rating": numeric["customer_rating"].between(1, 5),
            "shipping_cost": numeric["shipping_cost"].between(0, 500),
        }
        for col in value_columns:
            tmp = pd.DataFrame({"cat": cat, "val": numeric[col]})
            tmp = tmp.loc[valid_rules[col] & tmp["val"].notna()]
            for name, group in tmp.groupby("cat")["val"]:
                values[col].setdefault(name, []).append(group.to_numpy(dtype="float64"))

        for col, state in [("seller_rating", seller_state), ("customer_rating", buyer_state)]:
            tmp = pd.DataFrame({"cat": cat, "state": state, "val": numeric[col]})
            tmp = tmp.loc[tmp["val"].between(1, 5)]
            for (category, state_name), group in tmp.groupby(["cat", "state"])["val"]:
                key = f"{category}||{state_name}"
                rating_state_values[col].setdefault(key, []).append(group.to_numpy(dtype="float64"))

        raw_anomalies["discount_negative"] += int(numeric["discount_percent"].lt(0).sum())
        raw_anomalies["discount_over_100"] += int(numeric["discount_percent"].gt(100).sum())
        raw_anomalies["final_price_recalculation_mismatch_gt_0_01"] += int(
            (numeric["final_price"] - numeric["product_price"] *
             (1 - numeric["discount_percent"] / 100)).abs().gt(0.01).sum())
        raw_anomalies["negative_product_price"] += int(numeric["product_price"].lt(0).sum())
        raw_anomalies["negative_final_price"] += int(numeric["final_price"].lt(0).sum())
        raw_anomalies["negative_gst"] += int(numeric["gst_amount"].lt(0).sum())
        raw_anomalies["zero_gst"] += int(numeric["gst_amount"].eq(0).sum())
        raw_anomalies["negative_shipping_cost"] += int(numeric["shipping_cost"].lt(0).sum())
        raw_anomalies["shipping_cost_over_500"] += int(numeric["shipping_cost"].gt(500).sum())
        raw_anomalies["negative_refund_amount"] += int(numeric["refund_amount"].lt(0).sum())
        raw_anomalies["delivery_before_transaction"] += int(
            (parse_mixed_date(chunk["delivery_date"]) <
             parse_mixed_date(chunk["transaction_date"])).sum())
        raw_anomalies["delivery_date_missing"] += int(chunk["delivery_date"].isna().sum())
        raw_anomalies["return_reason_without_return_flag"] += int(
            chunk["return_reason"].notna().sum() & numeric["return_flag"].eq(0).sum()
        ) if False else int(
            (chunk["return_reason"].notna() & numeric["return_flag"].eq(0)).sum())
        raw_anomalies["return_date_without_return_flag"] += int(
            (chunk["return_date"].notna() & numeric["return_flag"].eq(0)).sum())
        raw_anomalies["return_status_flag_conflicts"] += int(
            ((chunk["order_status"].astype("string").str.strip().str.lower() == "returned") !=
             (numeric["return_flag"] == 1)).sum())
        raw_anomalies["product_price_over_500k"] += int(numeric["product_price"].gt(500_000).sum())
        raw_anomalies["session_duration_over_600"] += int(numeric["session_duration_min"].gt(600).sum())
        raw_anomalies["delivery_days_mismatch_gt_0_01"] += int(
            ((numeric["delivery_days"] -
              (parse_mixed_date(chunk["delivery_date"]) -
               parse_mixed_date(chunk["transaction_date"])).dt.total_seconds() / 86400).abs() > 0.01).sum()
        )
        gst_zero_counts.update(cat.loc[numeric["gst_amount"].eq(0)].value_counts().to_dict())
        price_over_500k_counts.update(cat.loc[numeric["product_price"].gt(500_000)].value_counts().to_dict())

    medians = {}
    for col, bycat in values.items():
        medians[col] = {}
        all_groups = []
        for category, arrays in bycat.items():
            combined = np.concatenate(arrays) if arrays else np.array([], dtype=float)
            medians[col][category] = float(np.median(combined)) if combined.size else None
            if combined.size:
                all_groups.append(combined)
        overall = np.concatenate(all_groups) if all_groups else np.array([], dtype=float)
        medians[col]["__overall__"] = float(np.median(overall)) if overall.size else 0.0

    rating_state_medians = {}
    rating_state_counts = {}
    for col, groups in rating_state_values.items():
        rating_state_medians[col] = {}
        rating_state_counts[col] = {}
        for key, arrays in groups.items():
            combined = np.concatenate(arrays) if arrays else np.array([], dtype=float)
            rating_state_medians[col][key] = float(np.median(combined)) if combined.size else None
            rating_state_counts[col][key] = int(combined.size)

    category_quality = []
    for category, total in sorted(category_counts.items()):
        category_quality.append({
            "product_category": category,
            "raw_rows": int(total),
            "zero_gst_rows": int(gst_zero_counts.get(category, 0)),
            "zero_gst_pct": float(gst_zero_counts.get(category, 0) / total * 100) if total else 0.0,
            "inferred_gst_rate": float(GST_RATE_BY_CATEGORY.get(category, 0.18)),
            "product_price_over_500k_rows": int(price_over_500k_counts.get(category, 0)),
            "high_price_review": (
                "Retain as category-plausible; validate SKU-level evidence"
                if category == "Furniture" else
                "Flag for manual review; do not auto-delete"
                if price_over_500k_counts.get(category, 0) else
                "No >₹500,000 source-price records"
            ),
        })

    return {
        "row_count_raw": int(raw_count),
        "raw_null_counts": dict(raw_nulls),
        "raw_anomalies": dict(raw_anomalies),
        "category_counts_raw": dict(category_counts),
        "category_medians": medians,
        "rating_category_state_medians": rating_state_medians,
        "rating_category_state_counts": rating_state_counts,
        "raw_category_quality": category_quality,
    }

def _binary_series(series: pd.Series) -> pd.Series:
    """Normalize common boolean spellings and numeric 0/1 values to int8."""
    text = series.astype("string").str.strip().str.lower()
    mapped = text.map({
        "true": 1, "t": 1, "yes": 1, "y": 1, "1": 1,
        "false": 0, "f": 0, "no": 0, "n": 0, "0": 0,
    })
    numeric = pd.to_numeric(series, errors="coerce")
    result = mapped.fillna(numeric.where(numeric.isin([0, 1])))
    return result.fillna(0).clip(0, 1).astype("int8")


def clean_chunk(chunk: pd.DataFrame, medians: dict, counters: Counter) -> pd.DataFrame:
    df = chunk.copy()

    # Trim every object/string column, not only the known business dimensions.
    for c in df.select_dtypes(include=["object", "string"]).columns:
        df[c] = _strip_text(df[c])

    df["product_category"] = _norm_title(df["product_category"]).fillna("Unknown")
    df["sub_category"] = _norm_title(df["sub_category"]).fillna("Unknown")
    for c in ["payment_mode", "order_status", "customer_segment", "device_type", "browser_type"]:
        df[c] = _norm_title(df[c]).fillna("Unknown")
    df["return_reason"] = _norm_title(df["return_reason"])
    df["loyalty_member"] = (
        _strip_text(df["loyalty_member"]).str.lower()
        .map({"yes": "Yes", "y": "Yes", "true": "Yes",
              "no": "No", "n": "No", "false": "No"})
        .fillna("Unknown")
    )
    df["buyer_state"] = _norm_state(df["buyer_state"])
    df["seller_state"] = _norm_state(df["seller_state"])

    # Parse all date fields using ISO and day-first mixed-format support.
    for c in DATE_COLS:
        df[c] = parse_mixed_date(df[c])

    for c in NUMERIC_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # Phase 4: negative price records are invalid transactions; remove and count them.
    negative_product = df["product_price"].lt(0)
    negative_final = df["final_price"].lt(0)
    counters["negative_product_price_rows_dropped"] += int(negative_product.sum())
    counters["negative_final_price_rows_dropped"] += int((negative_final & ~negative_product).sum())
    df = df.loc[~(negative_product | negative_final)].copy()

    # Keep source anomaly flags before repairing values.
    df["discount_negative_flag"] = df["discount_percent"].lt(0).astype("int8")
    df["discount_over_100_flag"] = df["discount_percent"].gt(100).astype("int8")
    df["shipping_cost_negative_flag"] = df["shipping_cost"].lt(0).astype("int8")
    df["gst_zero_source_flag"] = df["gst_amount"].eq(0).astype("int8")
    df["gst_negative_source_flag"] = df["gst_amount"].lt(0).astype("int8")
    df["product_price_over_500k_flag"] = df["product_price"].gt(500_000).astype("int8")
    df["session_over_600_flag"] = df["session_duration_min"].gt(600).astype("int8")

    # Discount contract is 0-100%. Negative values are not assumed to be surcharges.
    bad_discount = df["discount_percent"].isna() | ~df["discount_percent"].between(0, 100)
    counters["discount_negative_imputed"] += int(df["discount_percent"].lt(0).sum())
    counters["discount_over_100_imputed"] += int(df["discount_percent"].gt(100).sum())
    counters["discount_missing_imputed"] += int(df["discount_percent"].isna().sum())
    counters["discount_invalid_imputed"] += int(bad_discount.sum())
    for cat, idx in df.loc[bad_discount].groupby("product_category").groups.items():
        med = medians["discount_percent"].get(cat, medians["discount_percent"]["__overall__"])
        df.loc[idx, "discount_percent"] = med if med is not None else 0.0

    # A zero product price is not in scope for the negative-price drop rule; flag and repair.
    zero_price = df["product_price"].eq(0) | df["product_price"].isna()
    counters["zero_or_missing_product_price_imputed"] += int(zero_price.sum())
    for cat, idx in df.loc[zero_price].groupby("product_category").groups.items():
        med = medians["product_price"].get(cat, medians["product_price"]["__overall__"])
        df.loc[idx, "product_price"] = med if med is not None else 0.0

    expected_final = df["product_price"] * (1 - df["discount_percent"] / 100.0)
    mismatch = df["final_price"].notna() & (df["final_price"] - expected_final).abs().gt(0.01)
    counters["final_price_mismatch_recalculated"] += int(mismatch.sum())
    counters["final_price_recalculated"] += len(df)
    df["final_price"] = expected_final

    bad_qty = df["quantity"].isna() | ~df["quantity"].gt(0)
    counters["quantity_invalid_set_to_1"] += int(bad_qty.sum())
    df.loc[bad_qty, "quantity"] = 1

    # Delivery-date nulls are kept: a missing timestamp does not prove non-delivery.
    df["delivery_date_missing_flag"] = df["delivery_date"].isna().astype("int8")
    missing_delivery = int(df["delivery_date_missing_flag"].sum())
    counters["delivery_date_missing_retained"] += missing_delivery
    invalid_delivery = df["delivery_date"].notna() & (df["delivery_date"] < df["transaction_date"])
    df["delivery_date_before_transaction_flag"] = invalid_delivery.astype("int8")
    counters["delivery_before_transaction_cleared"] += int(invalid_delivery.sum())
    df.loc[invalid_delivery, "delivery_date"] = pd.NaT

    # transaction_date is required for time-based analysis.
    missing_txn_date = df["transaction_date"].isna()
    counters["transaction_date_missing_dropped"] += int(missing_txn_date.sum())
    df = df.loc[~missing_txn_date].copy()

    # Preserve the mismatch count, then recompute delivery duration from the dates.
    derived_delivery_days = (
        df["delivery_date"] - df["transaction_date"]
    ).dt.total_seconds() / 86400
    delivery_days_mismatch = (
        df["delivery_days"].notna() & derived_delivery_days.notna() &
        (df["delivery_days"] - derived_delivery_days).abs().gt(0.01)
    )
    counters["delivery_days_mismatch_recalculated"] += int(delivery_days_mismatch.sum())
    df["delivery_days"] = derived_delivery_days

    # Phase 3: return metadata must be absent on non-return transactions.
    df["return_flag"] = _binary_series(df["return_flag"])
    nonreturn = df["return_flag"].eq(0)
    reason_conflict = nonreturn & df["return_reason"].notna()
    date_conflict = nonreturn & df["return_date"].notna()
    df["return_reason_without_return_flag"] = reason_conflict.astype("int8")
    df["return_date_without_return_flag"] = date_conflict.astype("int8")
    counters["return_reason_removed_from_nonreturn"] += int(reason_conflict.sum())
    counters["return_date_removed_from_nonreturn"] += int(date_conflict.sum())
    df.loc[reason_conflict, "return_reason"] = pd.NA
    df.loc[date_conflict, "return_date"] = pd.NaT

    invalid_return_date = df["return_date"].notna() & (df["return_date"] < df["transaction_date"])
    df["return_date_invalid_flag"] = invalid_return_date.astype("int8")
    counters["return_before_transaction_cleared"] += int(invalid_return_date.sum())
    df.loc[invalid_return_date, "return_date"] = pd.NaT
    missing_reason_return = df["return_flag"].eq(1) & df["return_reason"].isna()
    counters["return_reason_missing_on_return"] += int(missing_reason_return.sum())
    df.loc[missing_reason_return, "return_reason"] = "Unknown"

    # Ratings: use category + relevant state median when >=30 source observations;
    # otherwise fall back to category median, then the overall median.
    for col, state_col in [("seller_rating", "seller_state"),
                           ("customer_rating", "buyer_state")]:
        invalid = df[col].notna() & ~df[col].between(1, 5)
        counters[f"{col}_out_of_range_replaced"] += int(invalid.sum())
        df.loc[invalid, col] = np.nan
        missing = df[col].isna()
        counters[f"{col}_missing_imputed"] += int(missing.sum())
        for (category, state), idx in df.loc[missing].groupby(
                ["product_category", state_col]).groups.items():
            key = f"{category}||{state}"
            count = medians["rating_category_state_counts"].get(col, {}).get(key, 0)
            state_value = medians["rating_category_state_medians"].get(col, {}).get(key)
            category_value = medians[col].get(category, medians[col]["__overall__"])
            value = state_value if count >= 30 and state_value is not None else category_value
            df.loc[idx, col] = value if value is not None else medians[col]["__overall__"]

    # GST source zeros / negatives are flagged before applying dataset-inferred rates.
    counters["gst_zero_source_rows_recalculated"] += int(df["gst_zero_source_flag"].sum())
    counters["gst_negative_source_rows_recalculated"] += int(df["gst_negative_source_flag"].sum())
    rates = df["product_category"].map(GST_RATE_BY_CATEGORY).fillna(0.18)
    df["gst_amount"] = df["final_price"] * df["quantity"] * rates
    counters["gst_recalculated"] += len(df)

    # Negative shipping may be an adjustment/refund, but no linkage field exists.
    # Retain an audit flag and repair it for fulfilment-cost analysis.
    bad_ship = df["shipping_cost"].isna() | (df["shipping_cost"] < 0) | (df["shipping_cost"] > 500)
    counters["shipping_cost_negative_imputed"] += int(df["shipping_cost"].lt(0).sum())
    counters["shipping_cost_missing_or_over_500_imputed"] += int(
        (df["shipping_cost"].isna() | df["shipping_cost"].gt(500)).sum())
    for cat, idx in df.loc[bad_ship].groupby("product_category").groups.items():
        value = medians["shipping_cost"].get(cat, medians["shipping_cost"]["__overall__"])
        df.loc[idx, "shipping_cost"] = value if value is not None else medians["shipping_cost"]["__overall__"]

    negative_refund = df["refund_amount"] < 0
    counters["negative_refund_cleared"] += int(negative_refund.sum())
    df.loc[negative_refund, "refund_amount"] = np.nan
    refund_missing_return = (df["return_flag"] == 1) & df["refund_amount"].isna()
    counters["refund_amount_missing_or_invalid_imputed"] += int(refund_missing_return.sum())
    df.loc[refund_missing_return, "refund_amount"] = (
        df.loc[refund_missing_return, "final_price"] * df.loc[refund_missing_return, "quantity"]
    )
    df.loc[df["return_flag"] == 0, "refund_amount"] = np.nan

    df["has_reviews"] = _binary_series(df["has_reviews"])
    df["session_duration_min"] = df["session_duration_min"].where(
        df["session_duration_min"].ge(0)
    )

    # Analytical fields and explicit quality flags are retained for audit / review.
    df["order_value"] = df["final_price"] * df["quantity"]
    df["revenue_incl_gst"] = df["order_value"] + df["gst_amount"]
    df["return_lead_days"] = (
        df["return_date"] - df["transaction_date"]
    ).dt.total_seconds() / 86400
    df["cross_state_order"] = (df["buyer_state"] != df["seller_state"]).astype("int8")
    df["delivery_within_7d_proxy"] = np.where(
        df["delivery_days"].notna(), (df["delivery_days"] <= 7).astype("int8"), np.nan
    )
    return df

def run_cleaning(input_path: str, output_path: str, profile_path: str, chunksize: int = 100_000):
    src = Path(input_path); out = Path(output_path); prof = Path(profile_path)
    out.parent.mkdir(parents=True, exist_ok=True); prof.parent.mkdir(parents=True, exist_ok=True)
    refs = collect_reference_values(src, chunksize)
    medians = refs["category_medians"]
    counters = Counter(); seen = set(); raw_duplicates = 0; rows_written = 0
    # Ensure a clean rerun never appends to a previous artifact.
    if out.exists(): out.unlink()
    first = True
    for chunk in pd.read_csv(src, chunksize=chunksize, low_memory=False):
        ids = _strip_text(chunk["transaction_id"])
        keep_mask = np.ones(len(chunk), dtype=bool)
        for i, value in enumerate(ids.tolist()):
            if pd.isna(value):
                continue
            if value in seen:
                keep_mask[i] = False; raw_duplicates += 1
            else:
                seen.add(value)
        counters["duplicate_transactions_removed"] = raw_duplicates
        chunk = chunk.loc[keep_mask].copy()
        cleaned = clean_chunk(chunk, medians, counters)
        cleaned.to_csv(out, mode="w" if first else "a", header=first, index=False, date_format="%Y-%m-%d")
        first = False; rows_written += len(cleaned)
        print(f"Processed {rows_written:,} unique rows", flush=True)
    profile = {
        **refs,
        "duplicate_transaction_ids_removed": raw_duplicates,
        "unique_transaction_ids_seen": len(seen),
        "rows_written_cleaned": rows_written,
        "cleaning_actions": dict(counters),
        "gst_rate_by_category": GST_RATE_BY_CATEGORY,
        "derived_fields": {
            "order_value": "final_price * quantity (merchandise value after discount)",
            "revenue_incl_gst": "order_value + gst_amount; excludes shipping to keep tax and fulfilment separate",
            "return_lead_days": "return_date - transaction_date in days",
            "cross_state_order": "1 when buyer_state differs from seller_state",
            "delivery_within_7d_proxy": "1 when delivery_days <= 7; illustrative proxy, not a contractual SLA",
        },
        "cleaning_policy_notes": [
            "transaction_id is the deduplication key; first occurrence retained.",
            "return_flag remains the primary return label because order_status='Returned' conflicts with it for many rows; return metadata aligns with return_flag.",
            "Missing payment_mode and loyalty_member are labeled Unknown rather than mode-imputed.",
            "GST category rates are inferred from valid rows in the supplied dataset, not sourced from an external tax-law schedule.",
            "No cost_of_goods field exists, so true profit margin cannot be calculated.",
            "No promised_delivery_date or SLA field exists; <=7-day delivery is shown only as a proxy.",
        ],
    }
    with prof.open("w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, default=_jsonable)
    return profile


def main():
    ap = argparse.ArgumentParser(description="Clean the e-commerce capstone dataset")
    ap.add_argument("--input", default="data/raw/ecommerce-transactions-raw.csv")
    ap.add_argument("--output", default="data/processed/ecommerce-transactions-cleaned.csv")
    ap.add_argument("--profile", default="data/processed/cleaning_profile.json")
    ap.add_argument("--chunksize", type=int, default=100_000)
    args = ap.parse_args()
    profile = run_cleaning(args.input, args.output, args.profile, args.chunksize)
    print(json.dumps({k: profile[k] for k in ["row_count_raw", "duplicate_transaction_ids_removed", "rows_written_cleaned"]}, indent=2))

if __name__ == "__main__": main()
