"""Stage 4, transform: the published shape, the link table and the count table.

Owner: member 5 (dates and transformation lead)
"""
import pandas as pd

from .common import ROOT, read_csv, split_list, to_float, write_csv
from .download import load_manifest

FINAL_COLUMNS = [
    "facility_id", "name", "name_ar", "name_en", "facility_type", "district", "district_method", "governorate",
    "lat", "lon", "distance_to_center_km", "phone", "other_phones", "hotlines", "shared_phones", "website", "address",
    "emergency", "n_specialties", "sources", "n_sources", "last_updated_utc", "surveyed_utc", "record_age_days",
    "source_records",
]


def facilities_table(ctx, df):
    out = df.copy()
    phones = out["phones"].map(split_list)
    out["phone"] = phones.map(lambda p: p[0] if p else "")
    out["other_phones"] = phones.map(lambda p: ";".join(p[1:]))
    out["n_specialties"] = out["specialties"].map(lambda s: len(split_list(s)))
    out["n_sources"] = out["sources"].str.count(r"\+") + 1
    # Age is measured from the download time, not from today, so a re-run gives the same numbers.
    snapshot = pd.to_datetime(load_manifest(ctx)["retrieved_at_utc"], format="%Y-%m-%dT%H:%M:%SZ", utc=True).max()
    updated = pd.to_datetime(out["last_updated_utc"], format="%Y-%m-%dT%H:%M:%SZ", utc=True, errors="coerce")
    out["record_age_days"] = (snapshot - updated).dt.days.clip(lower=0).astype("Int64")
    for column in ("lat", "lon", "distance_to_center_km"):
        out[column] = out[column].map(to_float)
    return out[FINAL_COLUMNS]


def link_table(df):
    """One row per facility-specialty pair (many-to-many), instead of a packed cell."""
    pairs = df[["facility_id", "specialty_origin"]].copy()
    pairs["specialty_origin"] = pairs["specialty_origin"].map(split_list)
    pairs = pairs.explode("specialty_origin").dropna(subset=["specialty_origin"])
    pairs[["specialty_code", "found_in"]] = pairs["specialty_origin"].str.split("=", expand=True).reindex(columns=[0, 1])
    pairs = pairs.drop_duplicates(["facility_id", "specialty_code"])      # same specialty from tag and name
    vocabulary = read_csv(ROOT / "config" / "specialty_vocab.csv")[["specialty_code", "label_en", "label_ar"]]
    links = pairs.merge(vocabulary, on="specialty_code", how="left", validate="many_to_one")
    return links[["facility_id", "specialty_code", "label_en", "label_ar", "found_in"]].sort_values(
        ["facility_id", "specialty_code"])


def count_table(facilities, links):
    """District x specialty: tidy (long) and wide."""
    joined = links.merge(facilities[["facility_id", "district"]], on="facility_id", how="left", validate="many_to_one")
    tidy = joined.groupby(["district", "label_en"]).size().reset_index(name="facilities")
    wide = tidy.pivot(index="district", columns="label_en", values="facilities")
    totals = facilities.groupby("district").agg(
        all_facilities=("facility_id", "size"), no_specialty_listed=("n_specialties", lambda n: int((n == 0).sum())))
    return tidy, totals.join(wide).fillna(0).astype(int).reset_index()


def run(ctx):
    df = read_csv(ctx.interim / "3_facilities_integrated.csv")
    facilities = facilities_table(ctx, df)
    links = link_table(df)
    tidy, wide = count_table(facilities, links)
    write_csv(facilities, ctx.interim / "4_facilities.csv")
    write_csv(links, ctx.interim / "4_links.csv")
    write_csv(tidy, ctx.interim / "4_district_specialty_tidy.csv")
    write_csv(wide, ctx.interim / "4_district_specialty_counts.csv")
    ctx.log.info("transform: %d facilities, %d facility-specialty pairs, %d districts",
                 len(facilities), len(links), len(wide))
    ctx.save_stage_logs("transform")
