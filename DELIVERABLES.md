# Capstone Deliverables Manifest

## Required submission items

| # | File / artifact | What it contains |
|---:|---|---|
| 1 | `notebooks/capstone-eda.ipynb` | Narrative notebook covering the complete cleaning and EDA workflow, key tables, statistical results, charts, and recommendations. |
| 2 | `scripts/data_cleaning.py` | Chunk-based, reusable cleaning pipeline with documented transformation logic and a JSON audit profile. |
| 3 | `data/processed/ecommerce-transactions-cleaned.csv` | 2,000,000 deduplicated transactions, retaining the original 30 columns and adding five analytical fields. |
| 4 | `reports/data-cleaning-report.pdf` | Three-page record of source quality, cleaning decisions, row counts, validation, and limitations. |
| 5 | `reports/eda-report.pdf` | Six-page business analysis with charts, statistical findings, quantified scenarios, and limitations. |
| 6 | `reports/executive-summary.pdf` | One-page management summary with three prioritized recommendations and scenario estimates. |

## Supporting analysis and reproducibility assets

- `scripts/eda_analysis.py` - creates 24 analytical summary tables, metrics, 13 charts, and scenario-based recommendations.
- `scripts/validate_outputs.py` - validates the cleaned output and generates the before/after missingness comparison.
- `scripts/build_reports.py` - generates the three PDFs from the analytical outputs.
- `data/processed/cleaning_profile.json` - raw data profile, inferred category medians, cleaning actions, and definitions of derived fields.
- `data/processed/data_quality_before_after.csv` - missingness comparison for raw vs cleaned columns.
- `data/processed/validation_report.json` - row, key, schema, arithmetic, and range checks.
- `data/analysis/` - 24 CSV tables supporting the business questions.
- `visualizations/` - 13 PNG charts grouped into seven analytical folders, with an index README.
- `metrics.json` - key totals, statistical tests, and scenario calculations.
- `recommendations.json` - recommendation register with assumptions and impact labels.
- `README.md`, `requirements.txt`, `.gitignore` - project setup, dependency, and version-control documentation.

## Actual packaged file count

The package contains **56 files total**: 6 required submission items, 13 chart exports, 24 analytical summary CSVs, and supporting code/configuration/audit assets. The raw source CSV is excluded from the portable project ZIP (it was supplied separately and is excluded from Git by `.gitignore`). The cleaned CSV is included in the complete ZIP so that the notebook and reports can be inspected without rerunning the cleaning stage.

## Important interpretation notes

The actual source does not match several illustrative values in the problem statement. In particular, the measured return rate is 15.03%, payment modes are balanced, the top two states contribute about 27.0% of revenue, and the return category differences are not statistically significant. The data does not include promised delivery dates or cost of goods sold; therefore true SLA on-time delivery and profit margin are not computable.
