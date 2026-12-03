# Indian E-Commerce Transaction Analysis — EDA Capstone

A reproducible exploratory data analysis project for the C-DAC PG-DBDA Statistics & Data Insights capstone. The analysis studies transaction, return, delivery, payment, regional, product, customer, seasonality and data-quality patterns in a large Indian e-commerce dataset.

## Repository status

This repository is being initialized with the documented project structure and analysis assets. Large datasets are intentionally excluded from Git history. Place the supplied raw archive in `data/raw/` (or extract `ecommerce-transactions-raw.csv` there) before running the pipeline.

## Project structure

```text
.
├── data/
│   ├── raw/                 # User-supplied source data (not committed)
│   └── processed/           # Generated cleaned data and validation outputs
├── notebooks/
│   └── capstone-eda.ipynb
├── reports/                 # PDF reports
├── scripts/                 # Reusable cleaning and analysis scripts
├── visualizations/          # Exported charts and analysis tables
├── README.md
├── DELIVERABLES.md
├── requirements.txt
└── .gitignore
```

## Key outputs

- `notebooks/capstone-eda.ipynb` — narrative notebook containing the end-to-end EDA.
- `scripts/data_cleaning.py` — reusable cleaning and validation pipeline.
- `scripts/eda_analysis.py` — grouped analysis and visualization generation.
- `data/processed/ecommerce-transactions-cleaned.csv` — generated cleaned data (not committed due to size).
- `reports/` — Data Cleaning Report, EDA Report and Executive Summary.
- `visualizations/` — exported charts and supporting tables.

## Setup

Python 3.10+ is recommended.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Place the source CSV at `data/raw/ecommerce-transactions-raw.csv`, then run:

```bash
python scripts/data_cleaning.py
python scripts/eda_analysis.py
jupyter lab notebooks/capstone-eda.ipynb
```

Consult each script's `--help` output for supported path and execution options.

## Analytical scope

1. Return behaviour and return reasons
2. Delivery duration and interstate patterns
3. Payment mode distribution and adoption
4. State-level revenue and customer distribution
5. Category-level revenue, ratings and returns
6. Customer segment, repeat purchase and lifetime-value proxies
7. Monthly, yearly and seasonal trends
8. Outlier and data-quality investigation

## Interpretation and limitations

Findings are derived from the supplied dataset, not assumed from the illustrative expectations in the assignment. Missing or inconsistent source fields are documented. The dataset does not contain every variable needed for all requested metrics (for example, cost of goods and promised delivery dates); where a metric cannot be calculated reliably, it is labelled as unavailable or represented only by a clearly stated proxy. Financial scenarios are assumptions, not audited savings or realized impact.

## Data and Git policy

Raw and processed transaction-level CSVs are excluded from version control. Do not commit customer-level or transaction-level records. Keep reproducible scripts, notebooks, reports, aggregated tables and charts in the repository. See `.gitignore` and `DELIVERABLES.md`.

## Academic context

Course: PG-DBDA — Statistics & Data Insights Module  
Institution: C-DAC Kharghar, Navi Mumbai  
Period covered by the assignment: January 2022 – December 2024

## Publication note

The repository initialization has been completed on `main`. The GitHub-connected publishing workflow in this session can write text files and small source artifacts, but it could not transfer the generated 251 MB archive (the file materialization limit is 100 MB). Consequently, the full previously generated report PDFs, full cleaning/analysis scripts, visualization exports and cleaned CSV have **not** been committed in this pass. The notebook currently serves as an entry-point scaffold and depends on the two pipeline scripts being added from the downloadable project bundle.

Download the full generated bundle from the ChatGPT conversation attachment named `ecommerce-eda-capstone-complete.zip`, extract it locally, and sync its contents into this repository. Keep `data/raw/` and large `data/processed/*.csv` files excluded as configured in `.gitignore`. Do not mistake this repository bootstrap for a complete publication of every bundle file.
