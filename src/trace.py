"""Trace a final row back to its raw records and every change that touched it.

Usage: python -m src.trace F-1A2B3C4D        (add --demo for the sample)
"""
import argparse

import pandas as pd

from .common import SOURCES, Context, read_csv, split_list


def trace(ctx, facility_id):
    final = read_csv(ctx.final / "facilities.csv")
    row = final[final["facility_id"] == facility_id]
    if row.empty:
        return None
    row = row.iloc[0]
    ids = split_list(row["source_records"])
    raw = pd.concat([read_csv(ctx.interim / f"1_{s}_ingested.csv") for s in SOURCES])
    changes = pd.concat([read_csv(ctx.interim / f"row_changes_{s}.csv") for s in ("clean", "integrate")])
    rejects = pd.concat([read_csv(ctx.rejected / f"rejected_{s}.csv") for s in ("clean", "integrate")])
    links = read_csv(ctx.final / "facility_specialty_links.csv")
    return {
        "final": row.to_dict(),
        "raw": raw[raw["record_id"].isin(ids)].to_dict("records"),
        "changes": changes[changes["record_id"].isin(ids)].to_dict("records"),
        "merged": rejects[rejects["record_id"].isin(ids)].to_dict("records"),
        "specialties": links[links["facility_id"] == facility_id].to_dict("records"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("facility_id")
    parser.add_argument("--demo", action="store_true")
    options = parser.parse_args()
    result = trace(Context(demo=options.demo), options.facility_id)
    if result is None:
        raise SystemExit("no such facility_id in data/final/facilities.csv")
    for title in ("final", "raw", "changes", "merged", "specialties"):
        print(f"\n=== {title.upper()} ===")
        for item in [result[title]] if title == "final" else result[title]:
            print({k: v for k, v in item.items() if v != ""})
