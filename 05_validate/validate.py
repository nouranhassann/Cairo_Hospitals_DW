"""Stage 5, validate: checks with pass/fail. A failed check stops publishing.

Owner: member 6 (validation and publishing lead)
"""
import pandas as pd

from .clean import in_box
from .common import ROOT, SOURCES, md_table, read_csv, split_list, to_float
from .download import verify_manifest
from .phones import E164
from .text_features import district_table


def reconcile(ctx):
    """raw rows = rejected or merged rows + surviving rows, per source."""
    raw = read_csv(ctx.interim / "raw_counts.csv").set_index("source")["raw_rows"].astype(int)
    rejects = pd.concat([read_csv(ctx.rejected / f"rejected_{s}.csv") for s in ("ingest", "clean", "integrate")])
    merged = rejects["reject_reason"].str.startswith(("duplicate_", "merged_"))
    final = read_csv(ctx.interim / "4_facilities.csv")
    # Every final row survives as the record of its first source.
    kept = final["source_records"].str.split(":").str[0].value_counts()
    table = pd.DataFrame({
        "raw_rows": raw,
        "rejected": rejects[~merged].groupby("source").size(),
        "merged_as_duplicate": rejects[merged].groupby("source").size(),
        "final_rows": kept,
    }).reindex(SOURCES).fillna(0).astype(int)
    table["difference"] = table["raw_rows"] - table[["rejected", "merged_as_duplicate", "final_rows"]].sum(axis=1)
    table.loc["TOTAL"] = table.sum()
    return table.rename_axis("source").reset_index()


def run_checks(ctx):
    f = read_csv(ctx.interim / "4_facilities.csv")
    links = read_csv(ctx.interim / "4_links.csv")
    codes = set(read_csv(ROOT / "config" / "specialty_vocab.csv")["specialty_code"])
    districts = set(district_table()["district"]) | {"Unassigned"}
    box = ctx.cfg["greater_cairo_bbox"]
    all_phones = [p for a, b in zip(f["phone"], f["other_phones"]) for p in split_list(f"{a};{b}")]
    phones = pd.Series(all_phones, dtype=str)
    located = f[f["lat"] != ""]
    inside = [in_box(to_float(a), to_float(b), box) for a, b in zip(located["lat"], located["lon"])]
    records = f["source_records"].str.split(";").explode()
    snapshot = read_csv(ctx.manifest)["retrieved_at_utc"].max()
    dates = f.loc[f["last_updated_utc"] != "", "last_updated_utc"]
    stamps = pd.to_datetime(dates, format="%Y-%m-%dT%H:%M:%SZ", utc=True, errors="coerce")
    map_only = f[~f["sources"].eq("wikipedia")]

    results = [  # (name, number of failing rows)
        ("raw files match the manifest hashes", len(verify_manifest(ctx))),
        ("raw rows = rejected + merged + final, per source", int((reconcile(ctx)["difference"] != 0).sum())),
        ("facility_id is present and unique", int((f["facility_id"].eq("") | f["facility_id"].duplicated()).sum())),
        ("every facility has a name", int(f["name"].eq("").sum())),
        ("every phone is a valid +20 number", int((~phones.str.match(E164.pattern)).sum()) if len(phones) else 0),
        ("no phone is shared by two facilities", int(phones.duplicated().sum())),
        ("coordinates are inside Greater Cairo", inside.count(False)),
        ("every facility from a map source has coordinates", int(map_only["lat"].eq("").sum())),
        ("district is in the reference list", int((~f["district"].isin(districts)).sum())),
        ("each source record belongs to one facility", int(records.duplicated().sum())),
        ("every link points to a facility", int((~links["facility_id"].isin(f["facility_id"])).sum())),
        ("every specialty is in the vocabulary", int((~links["specialty_code"].isin(codes)).sum())),
        ("facility-specialty pairs are unique", int(links.duplicated(["facility_id", "specialty_code"]).sum())),
        ("dates are valid UTC and not after the download",
         int((stamps.isna() | (stamps > pd.Timestamp(snapshot) + pd.Timedelta(days=1))).sum())),
    ]
    table = pd.DataFrame(results, columns=["check", "failing_rows"])
    table.insert(1, "passed", table["failing_rows"].eq(0).map({True: "PASS", False: "FAIL"}))
    return table


def run(ctx):
    table = run_checks(ctx)
    f = read_csv(ctx.interim / "4_facilities.csv")
    no_point, n = int(f["lat"].eq("").sum()), max(len(f), 1)
    text = f"""# Validation report

{md_table(table)}

## Row reconciliation
{md_table(reconcile(ctx))}

`merged_as_duplicate` rows are saved in `data/rejected/` too, so raw = rejected files + final.

## Coverage notes (not failures)
- Facilities without coordinates (known only from Wikipedia): {no_point} of {len(f)} ({100 * no_point / n:.1f}%).
- Facilities without a phone of their own: {int(f['phone'].eq('').sum())} ({100 * f['phone'].eq('').mean():.1f}%).
- Facilities with no specialty listed anywhere: {int(f['n_specialties'].eq('0').sum())}.
"""
    (ctx.reports / "validation_report.md").write_text(text, encoding="utf-8")
    table.to_csv(ctx.interim / "validation_checks.csv", index=False)
    for row in table.itertuples():
        (ctx.log.info if row.passed == "PASS" else ctx.log.error)("check %s: %s (%d failing)", row.passed, row.check, row.failing_rows)
    failed = table[table["passed"] == "FAIL"]
    if len(failed):
        raise RuntimeError(f"{len(failed)} validation checks failed; nothing published. See reports/validation_report.md")
