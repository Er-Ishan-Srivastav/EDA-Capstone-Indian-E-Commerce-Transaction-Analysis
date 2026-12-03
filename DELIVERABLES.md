# Capstone Deliverables Manifest

## Required submission items

| # | File / artifact | What it contains |
|---:|---|---|
| 1 | `notebooks/capstone-eda.ipynb` | Fresh, output-free A–H notebook that loads and displays all regenerated business-question tables, the dataset-description audit, and measurement limitations. |
| 2 | `scripts/audit_dataset_spec.py` | Read-only, chunked audit of the raw CSV against the stated dataset description. |
| 3 | `scripts/data_cleaning.py` | Chunk-based cleaning pipeline with a JSON audit profile, transformation decisions, and row-level quality flags. |
| 4 | `scripts/validate_outputs.py` | Validation of the cleaned export, including source-flag consistency for ₹50K/₹500K prices and 5h/10h sessions. |
| 5 | `scripts/eda_analysis.py` | Full A–H analytical pipeline: summary tables, statistical tests, anomaly counts, scenario calculations, and the 44-question coverage register. |
| 6 | `scripts/build_reports.py` | Generates the data-quality report, expanded EDA report with question coverage, and executive summary. |
| 7 | `reports/data-cleaning-report.pdf` | Source quality, cleaning decisions, row counts, validation, category review and limitations. |
| 8 | `reports/eda-report.pdf` | Business analysis, metrics, financial scenarios, and an explicit summary of available/unavailable questions. |
| 9 | `reports/executive-summary.pdf` | Management summary with prioritized actions and scenario assumptions. |
| 10 | `data/processed/ecommerce-transactions-cleaned.csv` | Local, deduplicated cleaned transactions retaining the 30 source columns plus derived metrics and quality flags; excluded from Git due to size. |

## Supporting analysis and reproducibility assets

- `data/processed/dataset_spec_audit.json` - actual source file bytes, row/column counts, duplicate IDs, null counts, numeric ranges, date ranges, categories, anomaly counts, and claim-by-claim comparison.
- `data/processed/dataset_field_profile.csv` - field-level missingness, inferred type, numeric range and category previews.
- `data/processed/dataset_description_claim_audit.csv` - each approximate claim from the dataset brief classified as MATCH or MISMATCH / REVIEW.
- `data/processed/cleaning_profile.json` - raw data profile, category medians, raw anomaly counts, cleaning actions, policies, and derived-field definitions. The cleaned CSV also preserves `shipping_cost_source_value`, `gst_amount_source_value`, and `refund_amount_source_value` for source-value audits.
- `data/processed/cleaning_decision_log.csv` - cleaning decisions with source counts, affected rows, actions and rationales.
- `data/processed/raw_category_quality.csv` - category-level zero-GST, >₹50,000, and >₹500,000 price investigations.
- `data/processed/data_quality_before_after.csv` - source-to-cleaned missingness comparison.
- `data/processed/data_quality_outliers_before_after.csv` - raw anomaly counts, retained flags, repair/removal counts and remaining violations.
- `data/processed/validation_report.json` - schema, key, arithmetic, chronology, range and quality-flag checks.
- `data/analysis/business_question_coverage.csv` - implementation status and source-data limitation for all 44 questions in sections A–H.
- `data/analysis/` - return timing/reasons, delivery/SLA proxies, payment cross-tabs, regional/category mix, repeat/loyalty/device, category-month trends, SKU price outliers, original shipping-cost quality by category, and negative-shipping source records/return overlap.
- `visualizations/` - charts grouped by analytical area.
- `metrics.json` - current totals, tests, scenario estimates and explicit capability flags.
- `recommendations.json` - prioritized actions with assumptions and impact labels.
- `tests/test_cleaning_pipeline.py` - regression tests for mixed dates, null delivery, rating imputation, return metadata, invalid prices/discounts, negative shipping, GST, and the new threshold flags.

## Required execution order

Run from the repository root after placing the raw CSV at `data/raw/ecommerce-transactions-raw.csv`:

```bash
python scripts/audit_dataset_spec.py --input data/raw/ecommerce-transactions-raw.csv
python -m unittest discover -s tests -v
python scripts/data_cleaning.py --input data/raw/ecommerce-transactions-raw.csv --output data/processed/ecommerce-transactions-cleaned.csv --profile data/processed/cleaning_profile.json
python scripts/validate_outputs.py
python scripts/eda_analysis.py --cleaned data/processed/ecommerce-transactions-cleaned.csv --profile data/processed/cleaning_profile.json --outdir .
python scripts/build_reports.py
```

The audit script is read-only and measures the exact raw file supplied. Cleaning then generates a new profile and cleaned CSV. Validation must pass before using EDA outputs. EDA regenerates all tables, metrics, charts, and recommendations; PDF generation runs last. The raw and cleaned transaction-level CSVs are intentionally excluded from Git.

## Measurement boundaries

Every brief question remains represented in the coverage register. The pipeline reports a supported measure, a clearly labelled proxy/scenario, or a specific unavailable-data reason. Examples of unavailable measures include contractual on-time delivery (no promised date/SLA), actual market penetration (no population denominator), gross profit (no cost-of-goods field), actual distance (no route/km field), festival attribution (no campaign/festival calendar), delay root cause (no carrier/exception reason), and negative-shipping refund classification (no linked adjustment ID).

The main revenue measure follows the project cleaning definition: `final_price × quantity + category-specific inferred GST`. A separate flat 18% scenario follows the assignment formula `final_price × quantity × 1.18`; the two measures are not conflated. Historical three-year customer revenue is labelled historical CLV proxy, and the 20% COD shift is a cost-avoidance scenario rather than realized savings.
