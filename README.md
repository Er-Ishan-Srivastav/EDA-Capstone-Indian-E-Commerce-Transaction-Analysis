# Indian E-Commerce Transaction Analysis (EDA Capstone)

A reproducible exploratory data analysis of the supplied Indian e-commerce transaction dataset (January 2022-December 2024), implemented against the actual CSV rather than the approximate figures in the assignment brief.

## Project outcomes

- Auditable, chunk-based cleaning of the 2,030,000-row source file.
- A deduplicated, validated cleaned export retaining the 30 source columns plus derived metrics and row-level data-quality flags. Final row count is recorded in cleaning_profile.json.
- Analysis across returns, delivery, payment methods, regional performance, product categories, customer value, seasonality, and anomalies.
- Statistical tests, 13 visualizations, 24 analytical summary tables, scenario-based financial estimates, and three PDF reports.

## Repository layout

```text
.
├── README.md
├── DELIVERABLES.md
├── requirements.txt
├── .gitignore
├── metrics.json
├── recommendations.json
├── data/
│   ├── raw/                         # source file; intentionally not tracked
│   ├── processed/
│   │   ├── ecommerce-transactions-cleaned.csv
│   │   ├── cleaning_profile.json
│   │   ├── data_quality_before_after.csv
│   │   ├── data_quality_outliers_before_after.csv
│   │   ├── cleaning_decision_log.csv
│   │   ├── raw_category_quality.csv
│   │   └── validation_report.json
│   └── analysis/                    # 24 group-by summaries exported by EDA
├── notebooks/
│   └── capstone-eda.ipynb
├── tests/
│   └── test_cleaning_pipeline.py
├── scripts/
│   ├── data_cleaning.py
│   ├── eda_analysis.py
│   ├── validate_outputs.py
│   └── build_reports.py
├── reports/
│   ├── data-cleaning-report.pdf
│   ├── eda-report.pdf
│   └── executive-summary.pdf
└── visualizations/
    ├── return_analysis/
    ├── delivery_analysis/
    ├── payment_analysis/
    ├── regional_analysis/
    ├── category_analysis/
    ├── customer_analysis/
    └── time_series/
```

## Reproduce the analysis

Python 3.10+ is recommended. Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Place the original CSV at `data/raw/ecommerce-transactions-raw.csv`. The input file is not committed because it is large and was provided separately.

Run the regression tests for the cleaning rules:

```bash
python -m unittest discover -s tests -v
```

Run the cleaning pipeline:

```bash
python scripts/data_cleaning.py \
  --input data/raw/ecommerce-transactions-raw.csv \
  --output data/processed/ecommerce-transactions-cleaned.csv \
  --profile data/processed/cleaning_profile.json
```

Run the EDA and export tables, metrics, and charts:

```bash
python scripts/eda_analysis.py \
  --cleaned data/processed/ecommerce-transactions-cleaned.csv \
  --profile data/processed/cleaning_profile.json \
  --outdir .
```

Validate the cleaned export and generate the before/after data-quality table, then build the PDF reports:

```bash
python scripts/validate_outputs.py
python scripts/build_reports.py
```

Open `notebooks/capstone-eda.ipynb` for the narrative walkthrough and selected results. The notebook can optionally rerun the cleaning and EDA scripts. See `DELIVERABLES.md` for the submission manifest.

## Data handling decisions that affect interpretation

1. **Deduplication:** transaction_id is the transaction key; the first non-null occurrence is retained. Duplicate counts are recorded in the cleaning profile.
2. **Missing delivery dates:** rows are retained with delivery_date_missing_flag=1. A missing delivery timestamp is not automatically classified as an undelivered order because the source does not distinguish non-delivery from a missing event timestamp.
3. **Missing ratings:** seller_rating uses product-category + seller-state median when at least 30 valid observations exist; customer_rating uses product-category + buyer-state median. Smaller groups fall back to category median, then global median. Values outside [1,5] are treated as invalid and re-imputed.
4. **Missing payment mode:** retained as Unknown; mode imputation is avoided because it would manufacture payment choices and distort payment-share analysis.
5. **Types and labels:** mixed ISO/day-first date formats are parsed to datetime. All string columns are trimmed. Business categories and labels use Title Case; states are normalized to canonical names. return_flag and has_reviews are int8 0/1; loyalty is Yes/No/Unknown.
6. **Delivery chronology:** delivery dates earlier than transaction dates are cleared, but transactions are retained and delivery_date_before_transaction_flag records the issue. delivery_days is recomputed from the two dates.
7. **Prices and discounts:** discounts outside 0–100% are flagged and replaced with valid category medians. Negative discounts are not interpreted as surcharges because no surcharge field exists. final_price is recalculated as product_price * (1 - discount_percent / 100). Rows with negative source product_price are dropped and counted. A negative source final_price is first flagged, then recalculated after discount repair; only a final_price that remains negative after recalculation is dropped. Zero/missing product prices are repaired from category median.
8. **Return metadata:** return_reason and return_date values on transactions where return_flag=0 are cleared, with source-conflict flags retained. Missing return metadata for returned transactions is not fabricated.
9. **Shipping anomalies:** negative shipping values are flagged and repaired with category medians for fulfilment-cost analysis. Because no linked refund/adjustment identifier exists, a negative amount is not assumed to be a refund.
10. **Session durations:** values above 600 minutes are retained with session_over_600_flag for fraud/bot review. They are not treated as proof of fraudulent activity.
11. **GST:** zero and negative source amounts are flagged and the category-level counts are exported. GST is recalculated using category rates inferred from valid source-data ratios (5%, 12%, or 18%); these are dataset-inferred, not independently validated statutory rates.
12. **Extreme prices:** prices above ₹500,000 are retained with product_price_over_500k_flag and included in a category-level review. Furniture values can be category-plausible; Clothing values above this threshold are treated as high-risk category mismatches. All flagged SKUs require product-level validation rather than automatic deletion.
13. **Return label:** return_flag is the analysis label. In the source, order_status == 'Returned' conflicts with return_flag in 660,212 rows before deduplication, while return reason/date fields align with return_flag. The status field is therefore not used to overwrite the flag.
14. **Limitations:** there is no promised_delivery_date/SLA field, so contractual on-time delivery cannot be measured. There is no cost_of_goods field, so true gross profit or margin cannot be calculated.
## Validation

The cleaning profile records source row count, missingness, raw anomalies, duplicate counts, rating medians, category-level GST/price investigations, row counts, and cleaning actions. cleaning_decision_log.csv records every Phase 1–4 decision with original rows, affected rows, action, rationale, and final cleaned row count. raw_category_quality.csv breaks down zero-GST and >₹500,000 product-price observations by category. data_quality_before_after.csv compares raw and cleaned missingness; data_quality_outliers_before_after.csv compares anomaly counts, retained flags, repairs, and post-cleaning violations. validation_report.json records schema, uniqueness, numeric, chronology, return-metadata, flag, and reconciliation checks. The analysis outputs include metrics.json, recommendations.json, statistical test results, and supporting group-by tables under data/analysis/.

## Data privacy and version control

Raw and processed transaction-level CSVs are excluded from Git by `.gitignore`. Share the dataset only through approved, access-controlled channels. The analytical scripts, notebook, reports, and small summary tables are suitable for version control.
