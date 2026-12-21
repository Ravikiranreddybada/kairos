"""Generate the five synthetic CSVs linked from the public Kairos demo."""

import argparse
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from kairos.data.synthetic import generate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", default=(datetime.now(UTC).date() - timedelta(days=1)).isoformat())
    parser.add_argument("--out", type=Path, default=Path("web/public/data/kairos-planning-sample.zip"))
    args = parser.parse_args()
    dataset = generate(n_stores=1, end=args.end)
    with ZipFile(args.out, "w", compression=ZIP_DEFLATED) as bundle:
        for table in ("stores", "suppliers", "skus", "sales", "inventory"):
            bundle.writestr(f"{table}.csv", getattr(dataset, table).to_csv(index=False))


if __name__ == "__main__":
    main()
