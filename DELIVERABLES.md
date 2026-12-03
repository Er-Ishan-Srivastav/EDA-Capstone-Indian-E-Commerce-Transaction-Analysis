# Deliverables Manifest

This manifest maps the capstone requirements to repository outputs.

| Requirement | Repository path | Notes |
|---|---|---|
| Full EDA notebook | `notebooks/capstone-eda.ipynb` | Narrative, transformations, analysis and findings |
| Reusable data cleaning script | `scripts/data_cleaning.py` | Modular cleaning and validation |
| Cleaned CSV | `data/processed/ecommerce-transactions-cleaned.csv` | Generated locally; intentionally excluded from Git because of size |
| Data Cleaning Report | `reports/data-cleaning-report.pdf` | Cleaning rationale and validation evidence |
| EDA Report | `reports/eda-report.pdf` | Business questions, charts and insights |
| Executive Summary | `reports/executive-summary.pdf` | Management-facing prioritized recommendations |
| Visualizations | `visualizations/` | Charts and aggregated analysis tables |
| Repository documentation | `README.md`, `.gitignore` | Setup, structure and data policy |

## Reproduction

1. Obtain the original assignment dataset separately and place the extracted CSV at `data/raw/ecommerce-transactions-raw.csv`.
2. Install dependencies from `requirements.txt`.
3. Run `python scripts/data_cleaning.py`.
4. Run `python scripts/eda_analysis.py`.
5. Open and run `notebooks/capstone-eda.ipynb` as needed.

Large raw and processed datasets are intentionally not versioned. This keeps the repository cloneable and avoids publishing transaction-level data. Aggregated outputs, report PDFs and charts are suitable for version control.
