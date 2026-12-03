#!/usr/bin/env python3
"""Verify the required capstone submission artifacts and PDF page limits."""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:
    from pypdf import PdfReader
except ImportError as exc:
    raise SystemExit(
        "Missing dependency 'pypdf'. Run: python -m pip install -r requirements.txt"
    ) from exc

ROOT = Path(__file__).resolve().parents[1]
checks: list[tuple[str, bool, str]] = []


def record(label: str, passed: bool, detail: str) -> None:
    checks.append((label, bool(passed), detail))


required_files = [
    "README.md",
    ".gitignore",
    "requirements.txt",
    "DELIVERABLES.md",
    "notebooks/capstone-eda.ipynb",
    "scripts/data_cleaning.py",
    "scripts/date_utils.py",
    "scripts/eda_analysis.py",
    "scripts/validate_outputs.py",
    "scripts/build_reports.py",
    "scripts/check_deliverables.py",
    "recommendations.json",
    "data/analysis/business_question_coverage.csv",
    "data/processed/ecommerce-transactions-cleaned.csv",
    "reports/data-cleaning-report.pdf",
    "reports/eda-report.pdf",
    "reports/executive-summary.pdf",
]
for relative in required_files:
    path = ROOT / relative
    record(f"File: {relative}", path.is_file(), "present" if path.is_file() else "missing")

required_dirs = ["data", "notebooks", "reports", "visualizations", "scripts"]
for relative in required_dirs:
    path = ROOT / relative
    record(f"Folder: /{relative}", path.is_dir(), "present" if path.is_dir() else "missing")

# The mission requires five to ten quantified recommendations.
recommendations_path = ROOT / "recommendations.json"
if recommendations_path.is_file():
    try:
        recommendations = json.loads(recommendations_path.read_text(encoding="utf-8"))
        valid_count = isinstance(recommendations, list) and 5 <= len(recommendations) <= 10
        record(
            "Recommendations: 5–10 quantified scenarios",
            valid_count,
            f"{len(recommendations)} recommendation(s) found; required 5–10"
            if isinstance(recommendations, list) else "recommendations.json must contain a list",
        )
    except (OSError, json.JSONDecodeError) as exc:
        record("Recommendations: valid JSON", False, str(exc))
else:
    record("Recommendations: 5–10 quantified scenarios", False, "recommendations.json is missing")

# Notebook structure: valid JSON, narrative cells, executable stages, no saved outputs.
notebook_path = ROOT / "notebooks/capstone-eda.ipynb"
if notebook_path.is_file():
    try:
        notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
        cells = notebook.get("cells", [])
        markdown_count = sum(cell.get("cell_type") == "markdown" for cell in cells)
        code_cells = [cell for cell in cells if cell.get("cell_type") == "code"]
        code_sources = "\n".join(
            "".join(cell.get("source", [])) for cell in code_cells
        )
        outputs_empty = all(not cell.get("outputs") for cell in code_cells)
        required_stages = [
            "audit_dataset_spec.py",
            "unittest",
            "data_cleaning.py",
            "validate_outputs.py",
            "eda_analysis.py",
            "build_reports.py",
        ]
        stages_present = all(stage in code_sources for stage in required_stages)
        narrative_present = markdown_count >= len(code_cells)
        record(
            "Notebook: valid end-to-end structure",
            notebook.get("nbformat") == 4 and bool(code_cells) and narrative_present and stages_present,
            f"{len(cells)} cells; {markdown_count} markdown; {len(code_cells)} code; "
            f"all pipeline stages present={stages_present}",
        )
        record("Notebook: clean committed state", outputs_empty,
               "all code-cell outputs are empty" if outputs_empty else "saved outputs found")
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        record("Notebook: valid JSON", False, str(exc))

# PDF page counts are part of the explicit submission checklist.
pdf_limits = {
    "reports/data-cleaning-report.pdf": (2, 3),
    "reports/eda-report.pdf": (5, 7),
    "reports/executive-summary.pdf": (1, 1),
}
for relative, (minimum, maximum) in pdf_limits.items():
    path = ROOT / relative
    if not path.is_file():
        continue
    try:
        pages = len(PdfReader(str(path)).pages)
        ok = minimum <= pages <= maximum
        record(
            f"PDF pages: {relative}",
            ok,
            f"{pages} page(s); required {minimum}" + (f"–{maximum}" if maximum != minimum else ""),
        )
    except Exception as exc:  # Surface corrupt/encrypted/unreadable PDF files as a failed check.
        record(f"PDF pages: {relative}", False, f"could not read PDF: {exc}")

# The committed visualization index corresponds to 13 chart assets.
visualization_dir = ROOT / "visualizations"
chart_count = len(list(visualization_dir.rglob("*.png"))) if visualization_dir.is_dir() else 0
record("Visualizations: chart export", chart_count == 13, f"{chart_count} PNG chart(s); expected 13")

# The large source and cleaned transaction exports must remain out of Git.
gitignore_path = ROOT / ".gitignore"
if gitignore_path.is_file():
    ignore_text = gitignore_path.read_text(encoding="utf-8")
    raw_ignored = "/data/raw/" in ignore_text
    cleaned_ignored = "/data/processed/ecommerce-transactions-cleaned.csv" in ignore_text
    record(
        "Git ignore: transaction-level data",
        raw_ignored and cleaned_ignored,
        f"raw directory ignored={raw_ignored}; cleaned export ignored={cleaned_ignored}",
    )

failed = [item for item in checks if not item[1]]
for label, passed, detail in checks:
    print(f"[{'PASS' if passed else 'FAIL'}] {label}: {detail}")

print(f"\nDeliverables check: {len(checks) - len(failed)}/{len(checks)} passed.")
if failed:
    sys.exit(1)
