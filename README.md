# Indian E-Commerce Transaction Analysis (EDA Capstone)

A reproducible exploratory data analysis of the supplied Indian e-commerce transaction dataset (January 2022-December 2024), implemented against the actual CSV rather than the approximate figures in the assignment brief.

## Project outcomes

- Auditable, chunk-based cleaning of the 2,030,000-row source file.
- A deduplicated cleaned output containing 2,000,000 transactions, the original 30 columns, and five documented analytical fields.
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
│   │   └── validation_report.json
│   └── analysis/                    # 24 group-by summaries exported by EDA
├── notebooks/
│   └── capstone-eda.ipynb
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

1. **Deduplication:** `transaction_id` is the primary key; the first occurrence is retained.
2. **Return label:** `return_flag` is the analysis label. In the source, `order_status == 'Returned'` conflicts with `return_flag` in 660,212 rows before deduplication, while the return reason/date fields align with `return_flag`. The status field is therefore not used to overwrite the flag.
3. **Missing payment and loyalty values:** these are represented as `Unknown`, rather than imputed to a most common class.
4. **Price reconciliation:** invalid discounts outside 0-100% are replaced with the valid category median, and `final_price` is recalculated as `product_price * (1 - discount_percent / 100)`.
5. **GST:** category rates are inferred from the median valid `gst_amount / (final_price * quantity)` ratio in the supplied data (5%, 12%, or 18%). This is a dataset-derived cleaning rule, not external tax advice.
6. **Delivery:** delivery dates before transaction dates are cleared and `delivery_days` is recomputed. No promised delivery date or SLA is provided, so `delivery_within_7d_proxy` is an explicitly illustrative proxy, not a measured contractual on-time rate.
7. **Profitability:** there is no `cost_of_goods` field. True gross profit or profit margin cannot be calculated; reports show merchandise value, tax, shipping, and a pre-COGS fulfilment contribution proxy separately.
8. **Scenario estimates:** COD savings and business uplift scenarios are assumption-based estimates. They are not forecasts or realized savings.

## Validation

The cleaning profile records source row count, missingness, raw anomalies, duplicate counts, per-column transformations, and the number of rows written. `validation_report.json` records the final structural and arithmetic checks; `data_quality_before_after.csv` compares raw and cleaned missingness. The analysis outputs include `metrics.json`, `recommendations.json`, statistical test results, and supporting group-by tables under `data/analysis/`.

## Data privacy and version control

Raw and processed transaction-level CSVs are excluded from Git by `.gitignore`. Share the dataset only through approved, access-controlled channels. The analytical scripts, notebook, reports, and small summary tables are suitable for version control.
