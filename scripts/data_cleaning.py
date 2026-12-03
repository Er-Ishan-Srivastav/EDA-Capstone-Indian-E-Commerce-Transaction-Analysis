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
    """First pass: obtain category medians from valid observations and raw profile."""
    vals = {k: {} for k in ["discount_percent", "seller_rating", "customer_rating", "shipping_cost"]}
    raw_nulls = Counter(); raw_count = 0
    raw_anomalies = Counter(); status_flag_cross = Counter(); category_values = Counter()
    for chunk in pd.read_csv(input_path, chunksize=chunksize, low_memory=False):
        raw_count += len(chunk)
        raw_nulls.update(chunk.isna().sum().to_dict())
        cat = _norm_title(chunk["product_category"]).fillna("Unknown")
        for c in cat.value_counts().items(): category_values[c[0]] += int(c[1])
        # Valid discount references: inclusive 0-100.
        for col, valid in [
            ("discount_percent", chunk["discount_percent"].between(0, 100)),
            ("seller_rating", chunk["seller_rating"].between(1, 5)),
            ("customer_rating", chunk["customer_rating"].between(1, 5)),
            ("shipping_cost", chunk["shipping_cost"].ge(0) & chunk["shipping_cost"].le(500)),
        ]:
            tmp = pd.DataFrame({"cat": cat, "val": pd.to_numeric(chunk[col], errors="coerce")})
            tmp = tmp.loc[valid & tmp["val"].notna()]
            for name, group in tmp.groupby("cat")["val"]:
                vals[col].setdefault(name, []).append(group.to_numpy(dtype="float64"))
        # Raw quality indicators.
        raw_anomalies["discount_negative"] += int((chunk.discount_percent < 0).sum())
        raw_anomalies["discount_over_100"] += int((chunk.discount_percent > 100).sum())
        raw_anomalies["final_price_recalculation_mismatch_gt_0_01"] += int(
            ((chunk.final_price - chunk.product_price * (1 - chunk.discount_percent / 100)).abs() > 0.01).sum())
        raw_anomalies["negative_final_price"] += int((chunk.final_price < 0).sum())
        raw_anomalies["negative_gst"] += int((chunk.gst_amount < 0).sum())
        raw_anomalies["negative_shipping_cost"] += int((chunk.shipping_cost < 0).sum())
        raw_anomalies["shipping_cost_over_500"] += int((chunk.shipping_cost > 500).sum())
        raw_anomalies["negative_refund_amount"] += int((chunk.refund_amount < 0).sum())
        raw_anomalies["delivery_before_transaction"] += int(
            (parse_mixed_date(chunk.delivery_date) < parse_mixed_date(chunk.transaction_date)).sum())
        raw_anomalies["return_status_flag_conflicts"] += int(
            ((chunk.order_status.astype("string").str.strip().str.lower() == "returned") != (chunk.return_flag == 1)).sum())
        raw_anomalies["product_price_over_50000"] += int((chunk.product_price > 50_000).sum())
        raw_anomalies["delivery_days_over_30"] += int((chunk.delivery_days > 30).sum())
        raw_anomalies["session_duration_over_300"] += int((chunk.session_duration_min > 300).sum())
        raw_anomalies["zero_gst"] += int((chunk.gst_amount == 0).sum())
        raw_anomalies["quantity_over_100"] += int((chunk.quantity > 100).sum())
    medians = {}
    for col, bycat in vals.items():
        medians[col] = {}
        for cat, arrays in bycat.items():
            combined = np.concatenate(arrays) if arrays else np.array([], dtype=float)
            medians[col][cat] = float(np.median(combined)) if combined.size else None
        allv = [np.concatenate(a) for a in bycat.values() if a]
        overall = np.concatenate(allv) if allv else np.array([], dtype=float)
        medians[col]["__overall__"] = float(np.median(overall)) if overall.size else 0.0
    return {
        "row_count_raw": raw_count,
        "raw_null_counts": dict(raw_nulls),
        "raw_anomalies": dict(raw_anomalies),
        "category_counts_raw": dict(category_values),
        "category_medians": medians,
    }


def clean_chunk(chunk: pd.DataFrame, medians: dict, counters: Counter) -> pd.DataFrame:
    df = chunk.copy()
    # Trim and standardize categoricals / labels.
    for c in TEXT_COLS:
        df[c] = _strip_text(df[c])
    df["product_category"] = _norm_title(df["product_category"]).fillna("Unknown")
    df["sub_category"] = _norm_title(df["sub_category"]).fillna("Unknown")
    for c in ["payment_mode", "order_status", "customer_segment", "device_type", "browser_type"]:
        df[c] = _norm_title(df[c]).fillna("Unknown")
    df["return_reason"] = _norm_title(df["return_reason"])
    df["loyalty_member"] = _strip_text(df["loyalty_member"]).str.lower().map({"yes": "Yes", "no": "No"}).fillna("Unknown")
    df["buyer_state"] = _norm_state(df["buyer_state"])
    df["seller_state"] = _norm_state(df["seller_state"])
    # Parse dates robustly.
    for c in DATE_COLS:
        df[c] = parse_mixed_date(df[c])
    # Numeric fields.
    for c in NUMERIC_COLS:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    # Enforce primary key and globally deduplicate in outer runner.
    # Invalid discounts are imputed to category medians; recompute final_price
    # consistently from product_price and the repaired discount.
    bad_discount = ~df["discount_percent"].between(0, 100)
    counters["discount_invalid_imputed"] += int(bad_discount.sum())
    for cat, idx in df.groupby("product_category").groups.items():
        if bad_discount.loc[idx].any():
            med = medians["discount_percent"].get(cat, medians["discount_percent"]["__overall__"])
            df.loc[idx[bad_discount.loc[idx]], "discount_percent"] = med if med is not None else 0
    df.loc[~df["product_price"].gt(0), "product_price"] = np.nan
    # Since source prices are valid in the supplied file, this fallback should rarely run.
    missing_price = df["product_price"].isna()
    if missing_price.any():
        counters["product_price_invalid"] += int(missing_price.sum())
        df.loc[missing_price, "product_price"] = df.groupby("product_category")["product_price"].transform("median")[missing_price]
    counters["final_price_recalculated"] += len(df)
    df["final_price"] = df["product_price"] * (1 - df["discount_percent"] / 100.0)
    bad_qty = ~df["quantity"].gt(0)
    counters["quantity_invalid_set_to_1"] += int(bad_qty.sum())
    df.loc[bad_qty, "quantity"] = 1
    # Dates: transaction date is required for time-based analysis.
    missing_txn_date = df["transaction_date"].isna()
    counters["transaction_date_missing_dropped"] += int(missing_txn_date.sum())
    df = df.loc[~missing_txn_date].copy()
    invalid_delivery = df["delivery_date"].notna() & (df["delivery_date"] < df["transaction_date"])
    counters["delivery_before_transaction_cleared"] += int(invalid_delivery.sum())
    df.loc[invalid_delivery, "delivery_date"] = pd.NaT
    df["delivery_days"] = (df["delivery_date"] - df["transaction_date"]).dt.total_seconds() / 86400
    # Return flag is retained as the primary label. It matches return metadata in
    # this file; order_status is not used to infer returns because the raw fields
    # conflict for a large number of rows.
    df["return_flag"] = df["return_flag"].fillna(0).clip(0, 1).astype("int8")
    invalid_return_date = df["return_date"].notna() & (df["return_date"] < df["transaction_date"])
    counters["return_before_transaction_cleared"] += int(invalid_return_date.sum())
    df.loc[invalid_return_date, "return_date"] = pd.NaT
    # For return rows with missing reason/date, retain explicit unknown rather than
    # fabricate a reason; non-return rows should have no return metadata.
    missing_reason_return = (df.return_flag == 1) & df.return_reason.isna()
    counters["return_reason_missing_on_return"] += int(missing_reason_return.sum())
    df.loc[missing_reason_return, "return_reason"] = "Unknown"
    nonreturn_reason = (df.return_flag == 0) & df.return_reason.notna()
    counters["return_reason_removed_from_nonreturn"] += int(nonreturn_reason.sum())
    df.loc[nonreturn_reason, "return_reason"] = pd.NA
    # Ratings: clip invalid observations, then impute missing values within category.
    for c in ["seller_rating", "customer_rating"]:
        invalid = df[c].notna() & ~df[c].between(1, 5)
        counters[f"{c}_out_of_range_clipped"] += int(invalid.sum())
        df.loc[invalid, c] = df.loc[invalid, c].clip(1, 5)
        miss = df[c].isna()
        counters[f"{c}_missing_imputed"] += int(miss.sum())
        for cat, idx in df.loc[miss].groupby("product_category").groups.items():
            value = medians[c].get(cat, medians[c]["__overall__"])
            df.loc[idx, c] = value if value is not None else medians[c]["__overall__"]
    # GST rate is data-driven from category-specific ratios in valid raw rows.
    df["gst_amount"] = df["final_price"] * df["quantity"] * df["product_category"].map(GST_RATE_BY_CATEGORY).fillna(0.18)
    counters["gst_recalculated"] += len(df)
    # Shipping: invalid negatives / nulls repaired with category medians.
    bad_ship = df["shipping_cost"].isna() | (df["shipping_cost"] < 0) | (df["shipping_cost"] > 500)
    counters["shipping_cost_invalid_imputed"] += int(bad_ship.sum())
    for cat, idx in df.loc[bad_ship].groupby("product_category").groups.items():
        value = medians["shipping_cost"].get(cat, medians["shipping_cost"]["__overall__"])
        df.loc[idx, "shipping_cost"] = value if value is not None else medians["shipping_cost"]["__overall__"]
    # Refunds are only expected for return rows. Negative amounts are invalid; for
    # those return rows only, use the reconciled order amount as a transparent fallback.
    negative_refund = df["refund_amount"] < 0
    counters["negative_refund_cleared"] += int(negative_refund.sum())
    df.loc[negative_refund, "refund_amount"] = np.nan
    refund_missing_return = (df.return_flag == 1) & df.refund_amount.isna()
    counters["refund_amount_missing_or_invalid_imputed"] += int(refund_missing_return.sum())
    df.loc[refund_missing_return, "refund_amount"] = (df.loc[refund_missing_return, "final_price"] * df.loc[refund_missing_return, "quantity"])
    # Null refunds for non-returns are semantically correct.
    df.loc[df.return_flag == 0, "refund_amount"] = np.nan
    # Normalize booleans and session duration bounds.
    df["has_reviews"] = df["has_reviews"].fillna(0).clip(0, 1).astype("int8")
    df["session_duration_min"] = df["session_duration_min"].where(df["session_duration_min"].ge(0))
    over_600 = df["session_duration_min"] > 600
    counters["session_over_600_flagged_not_dropped"] += int(over_600.sum())
    # Add derived analysis fields while retaining all 30 original columns.
    df["order_value"] = df["final_price"] * df["quantity"]
    df["revenue_incl_gst"] = df["order_value"] + df["gst_amount"]
    df["return_lead_days"] = (df["return_date"] - df["transaction_date"]).dt.total_seconds() / 86400
    df["cross_state_order"] = (df["buyer_state"] != df["seller_state"]).astype("int8")
    df["delivery_within_7d_proxy"] = np.where(df["delivery_days"].notna(), (df["delivery_days"] <= 7).astype("int8"), np.nan)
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
