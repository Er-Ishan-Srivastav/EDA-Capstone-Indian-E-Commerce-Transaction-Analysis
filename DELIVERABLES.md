# Capstone Deliverables Manifest

## Required submission items

| # | File / artifact | What it contains |
|---:|---|---|
| 1 | `notebooks/capstone-eda.ipynb` | Narrative notebook covering the complete cleaning and EDA workflow, key tables, statistical results, charts, and recommendations. |
| 2 | `scripts/data_cleaning.py` | Chunk-based, reusable cleaning pipeline with documented transformation logic and a JSON audit profile. |
| 3 | `data/processed/ecommerce-transactions-cleaned.csv` | Deduplicated and cleaned transactions retaining the 30 source columns plus documented derived metrics and row-level quality flags. The exact row count is recorded in the cleaning profile. |
| 4 | `reports/data-cleaning-report.pdf` | Three-page record of source quality, cleaning decisions, row counts, validation, and limitations. |
| 5 | `reports/eda-report.pdf` | Six-page business analysis with charts, statistical findings, quantified scenarios, and limitations. |
| 6 | `reports/executive-summary.pdf` | One-page management summary with three prioritized recommendations and scenario estimates. |

## Supporting analysis and reproducibility assets

- `scripts/eda_analysis.py` - creates 24 analytical summary tables, metrics, 13 charts, and scenario-based recommendations.
- `scripts/validate_outputs.py` - validates the cleaned output and generates the before/after missingness comparison.
- `scripts/build_reports.py` - generates the three PDFs from the analytical outputs.
- `tests/test_cleaning_pipeline.py` - regression tests for mixed dates, null delivery, hierarchical rating imputation, return metadata, invalid prices/discounts, negative shipping, GST, session duration, and high-price flags.
- `data/processed/cleaning_profile.json` - raw data profile, category and category-state medians, raw anomaly counts, cleaning actions, policies, and derived-field definitions.
- `data/processed/cleaning_decision_log.csv` - Phase 1–4 decision register with original rows, affected rows, action, rationale, and resulting cleaned row count.
- `data/processed/raw_category_quality.csv` - category-level zero-GST and >₹500,000 product-price investigation.
- `data/processed/data_quality_before_after.csv` - missingness comparison for raw vs cleaned source columns.
- `data/processed/data_quality_outliers_before_after.csv` - source anomaly counts, retained quality flags, repairs/removals, and post-cleaning violation counts.
- `data/processed/validation_report.json` - row, key, schema, arithmetic, and range checks.
- `data/analysis/` - 24 CSV tables supporting the business questions.
- `visualizations/` - 13 PNG charts grouped into seven analytical folders, with an index README.
- `metrics.json` - key totals, statistical tests, and scenario calculations.
- `recommendations.json` - recommendation register with assumptions and impact labels.
- `README.md`, `requirements.txt`, `.gitignore` - project setup, dependency, and version-control documentation.

## Reproducible cleaning audit

The five-phase cleaning specification is implemented in scripts/data_cleaning.py, validated by scripts/validate_outputs.py, and documented in reports/data-cleaning-report.pdf. Run the cleaning script first, then validation, and finally scripts/build_reports.py to regenerate the latest data-quality and business reports. The large raw and cleaned transaction-level CSVs are excluded from Git and must remain local.

## Important interpretation notes

The actual source does not match several illustrative values in the problem statement. In particular, the measured return rate is 15.03%, payment modes are balanced, the top two states contribute about 27.0% of revenue, and the return category differences are not statistically significant. The data does not include promised delivery dates or cost of goods sold; therefore true SLA on-time delivery and profit margin are not computable.
