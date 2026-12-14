"""Create the checked-in weekly sales sample from UCI's Online Retail workbook."""
from __future__ import annotations

import argparse
import csv
import io
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

# Optional utility dependency: run via uv run --no-project --with openpyxl.
from openpyxl import load_workbook


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("uci_zip", type=Path)
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    with ZipFile(opts.uci_zip) as archive:
        sheet = load_workbook(io.BytesIO(archive.read("Online Retail.xlsx")), read_only=True, data_only=True).active
        assert sheet is not None
        units: Counter[tuple[str, str]] = Counter()
        totals: Counter[str] = Counter()
        for invoice, code, _, qty, timestamp, price, _, country in sheet.iter_rows(min_row=2, values_only=True):
            if (country != "United Kingdom" or not isinstance(timestamp, datetime) or
                    str(invoice).startswith("C") or not isinstance(qty, int) or qty <= 0 or not price or price <= 0):
                continue
            sku = str(code)
            if not sku[:1].isdigit():
                continue
            day = timestamp.date()
            week = day - timedelta(days=day.weekday())
            units[(week.isoformat(), sku)] += qty
            totals[sku] += qty
    selected = {sku for sku, _ in totals.most_common(5)}
    with opts.output.open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["week_start", "stock_code", "gross_units_sold"])
        writer.writerows((week, sku, count) for (week, sku), count in sorted(units.items()) if sku in selected)


if __name__ == "__main__":
    main()
