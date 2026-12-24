"""Stage 6, publish: final files, data dictionary, reports, figures and README numbers.

Owner: member 6 (publishing), with member 1 (data quality report)
"""
import re

import pandas as pd

from .common import ROOT, SOURCES, distance_m, md_table, read_csv, write_csv
from .download import load_manifest
from .figures import draw_all, ingested, missing_share
from .text_features import district_table, normalize
from .validate import reconcile

DICTIONARY = [
    ("facility_id", "Stable id made from the first source record", "text"),
    ("name", "Name as written in the main source", "text"),
    ("name_ar", "Arabic name, empty if no source gives one", "text"),
    ("name_en", "English or Latin-script name, empty if unknown", "text"),
    ("facility_type", "hospital or clinic, as tagged by the source", "category"),
    ("district", "Standard district from config/districts.csv, or Unassigned", "category"),
    ("district_method", "How the district was found: address_tag, text_after_name, words_in_name, nearest_center, none", "category"),
    ("governorate", "Cairo, Giza or Qalyubia", "category"),
    ("lat", "Latitude, WGS84 degrees; empty for Wikipedia-only rows", "number"),
    ("lon", "Longitude, WGS84 degrees; empty for Wikipedia-only rows", "number"),
    ("distance_to_center_km", "Straight-line distance to Tahrir Square", "number, km"),
    ("phone", "First phone in +20 format; belongs to this facility only", "text"),
    ("other_phones", "More phones in +20 format, separated by ;", "list"),
    ("hotlines", "5-digit Egyptian short numbers, separated by ;", "list"),
    ("shared_phones", "Numbers used by several distant facilities (chain switchboards)", "list"),
    ("website", "Website as written in the source", "text"),
    ("address", "Street address as written in the source", "text"),
    ("emergency", "OSM emergency tag: yes, no or empty (unknown)", "category"),
    ("n_specialties", "Number of rows in the link table for this facility", "integer"),
    ("sources", "Sources that list the facility, joined by +", "category"),
    ("n_sources", "1, 2 or 3", "integer"),
    ("last_updated_utc", "Newest edit date among its source records", "UTC datetime"),
    ("surveyed_utc", "Date someone checked it on the ground (OSM), converted from Cairo time", "UTC datetime"),
    ("record_age_days", "Days between last_updated_utc and the download", "integer, days"),
    ("source_records", "Ids of all raw records behind this row, separated by ;", "list"),
]


def publish_tables(ctx):
    facilities, links = read_csv(ctx.interim / "4_facilities.csv"), read_csv(ctx.interim / "4_links.csv")
    counts = read_csv(ctx.interim / "4_district_specialty_counts.csv")
    vocabulary = read_csv(ROOT / "config" / "specialty_vocab.csv")
    write_csv(facilities, ctx.final / "facilities.csv")
    write_csv(links, ctx.final / "facility_specialty_links.csv")
    write_csv(counts, ctx.final / "district_specialty_counts.csv")
    write_csv(vocabulary, ctx.final / "specialty_vocabulary.csv")
    write_csv(facilities[facilities["n_sources"] == "1"][["sources", "facility_id", "name", "district", "source_records"]]
              .sort_values(["sources", "name"]), ctx.final / "single_source_facilities.csv")

    dictionary = pd.DataFrame(DICTIONARY, columns=["column", "meaning", "type"])
    assert list(dictionary["column"]) == list(facilities.columns), "data dictionary does not match the dataset"
    dictionary.insert(0, "table", "facilities")
    dictionary["missing_percent"] = [round(100 * facilities[c].eq("").mean(), 1) for c in dictionary["column"]]
    extra = pd.DataFrame([
        ("facility_specialty_links", "facility_id", "Points to facilities.facility_id", "text"),
        ("facility_specialty_links", "specialty_code", "Points to specialty_vocabulary.specialty_code", "text"),
        ("facility_specialty_links", "label_en / label_ar", "Specialty in English / Arabic", "text"),
        ("facility_specialty_links", "found_in", "tag (OSM), heading (Wikipedia) or name (read from the name)", "category"),
        ("district_specialty_counts", "all_facilities", "Facilities in the district", "integer"),
        ("district_specialty_counts", "no_specialty_listed", "Facilities with no known specialty", "integer"),
        ("district_specialty_counts", "one column per specialty", "Facilities offering it; one facility can count in several", "integer"),
    ], columns=["table", "column", "meaning", "type"])
    dictionary = pd.concat([dictionary, extra], ignore_index=True)
    write_csv(dictionary, ctx.final / "data_dictionary.csv")
    with pd.ExcelWriter(ctx.final / "hospital_directory.xlsx", engine="openpyxl") as book:
        numeric = facilities.copy()
        for column in ("lat", "lon", "distance_to_center_km", "n_specialties", "n_sources", "record_age_days"):
            numeric[column] = pd.to_numeric(numeric[column])
        counts_numeric = counts.set_index("district").apply(pd.to_numeric).reset_index()
        for sheet, table in (("facilities", numeric), ("specialty_links", links), ("district_counts", counts_numeric),
                             ("vocabulary", vocabulary), ("data_dictionary", dictionary)):
            table.to_excel(book, sheet_name=sheet, index=False)
            book.sheets[sheet].freeze_panes = "B2"
            book.sheets[sheet].auto_filter.ref = book.sheets[sheet].dimensions
    return facilities, links


def changelog(ctx):
    """step, column, rule, rows_affected and one real before/after example."""
    changes = pd.concat([read_csv(ctx.interim / f"row_changes_{s}.csv") for s in ("clean", "integrate")])
    changes["example"] = changes["before"].ne("")          # prefer an example that has a "before"
    changes = changes.sort_values("example", ascending=False, kind="stable")
    log = changes.groupby(["stage", "step", "column", "rule"], sort=False).agg(
        rows_affected=("record_id", "nunique"), example_record=("record_id", "first"),
        before_example=("before", "first"), after_example=("after", "first")).reset_index()
    write_csv(log, ctx.reports / "cleaning_changelog.csv")


def check_district_centres(ctx):
    """Compare our hand-made district centres with places of the same name in GeoNames."""
    places = read_csv(ctx.interim / "geonames_places.csv")
    south, west, north, east = ctx.cfg["greater_cairo_bbox"]
    places[["latitude", "longitude"]] = places[["latitude", "longitude"]].astype(float)
    places = places[places["latitude"].between(south, north) & places["longitude"].between(west, east)]
    index = {}
    for p in places.itertuples():
        for name in {p.name, p.asciiname, *p.alternatenames.split(",")}:
            index.setdefault(normalize(name), []).append((p.latitude, p.longitude))
    rows = []
    for d in district_table().itertuples():
        names = [normalize(a) for a in [d.district, d.district_ar, *d.aliases.split("|")]]
        gaps = [distance_m(d.lat, d.lon, *point) / 1000 for name in names for point in index.get(name, [])]
        rows.append([d.district, f"{min(gaps):.1f}" if gaps else "no place with this name"])
    return pd.DataFrame(rows, columns=["district", "km_to_same_name_in_geonames"])


def quality_report(ctx):
    raw = ingested(ctx)
    per_source = pd.DataFrame({s: raw[raw["source"] == s].drop(columns=["record_id", "source"]).eq("").mean() * 100
                               for s in SOURCES}).round(1).rename_axis("column").reset_index()
    rejects = pd.concat([read_csv(ctx.rejected / f"rejected_{s}.csv") for s in ("ingest", "clean", "integrate")])
    reasons = rejects.groupby(["source", "reject_reason"]).size().reset_index(name="rows")
    coords = raw[raw["lat"] != ""].assign(lat=lambda d: d["lat"].astype(float), lon=lambda d: d["lon"].astype(float))
    ranges = coords.groupby("source")[["lat", "lon"]].agg(["min", "max"]).round(3)
    ranges.columns = [" ".join(c) for c in ranges.columns]
    osm = raw[raw["source"] == "osm"]
    packed = pd.DataFrame([
        ("OSM names with Arabic and Latin letters together", int(osm["name"].str.contains(r"[\u0600-\u06ff].*[A-Za-z]|[A-Za-z].*[\u0600-\u06ff]").sum())),
        ("OSM phone cells with several numbers", int(osm["phone"].str.contains(r"[;/,،]").sum())),
        ("OSM phone cells with Arabic digits", int(osm["phone"].str.contains("[٠-٩۰-۹]").sum())),
        ("OSM specialty cells with several values", int(osm["specialty"].str.contains(";").sum())),
        ("Same name repeated inside OSM", int(osm.loc[osm["name"] != "", "name"].duplicated().sum())),
        ("GeoNames hospitals with an Arabic name in the packed cell", int((raw["source"].eq("geonames") & raw["name_ar"].ne("")).sum())),
    ], columns=["defect", "rows"])
    centres = check_district_centres(ctx)
    text = f"""# Data quality report

All numbers are computed by the pipeline from the raw snapshots.

## Records per source
{md_table(read_csv(ctx.interim / 'raw_counts.csv'))}

GeoNames raw rows are the whole Egypt file; only hospital codes go on.

## Missing values per source, before cleaning (% of rows)
{md_table(per_source)}

## Defects found
{md_table(packed)}

## Coordinate ranges before cleaning
{md_table(ranges.reset_index())}

## Rows rejected or merged, with reasons
{md_table(reasons)}

## Missing values before and after (%)
{md_table(missing_share(ctx).rename_axis('column').reset_index())}

![Missing values](figures/4_missing_values.png)
![Distance](figures/5_distance_before_after.png)

## Missing-value policy
1. An unknown value stays empty. Phones, specialties, websites and addresses are never guessed.
2. A map record without coordinates, or a record without any name, is rejected.
3. A missing district is estimated from the nearest district centre and marked `nearest_center`.
4. When two records are merged, empty cells are filled from the other record; filled cells are not overwritten.

## Check of the district reference table
The centres in `config/districts.csv` were typed by hand. This compares each one with a GeoNames place of the
same name. Correct any row above about 3 km before trusting the district counts.

{md_table(centres)}
"""
    (ctx.reports / "data_quality_report.md").write_text(text, encoding="utf-8")


def source_evaluation(ctx):
    raw = ingested(ctx)
    share = lambda s, c: 100 * raw.loc[raw["source"] == s, c].eq("").mean()  # noqa: E731
    rows = pd.DataFrame([
        ("OpenStreetMap (Overpass API)", "Medium: volunteer edits, each with a date", "High: JSON, documented tags",
         f"Low: {share('osm', 'phone'):.0f}% have no phone, {share('osm', 'specialty'):.0f}% no specialty tag",
         "High for the data; the public servers are sometimes busy, so there are two endpoints and retries"),
        ("GeoNames EG.zip", "Medium: points can be imprecise", "Medium: no header row, names packed in one cell",
         "Medium: consistent layout, but no phones or specialties", "High: long-running dump with a stable layout"),
        ("Wikipedia list", "Low: few citations; some entries sit under the wrong city", "Medium: free text in bullets",
         "Low: no coordinates, mixed spellings, one section grouped by disease", "Medium: the layout can change at any edit"),
    ], columns=["source", "reliability", "readability", "cleanliness", "longevity"])
    manifest = load_manifest(ctx)[["file", "source_url", "retrieved_at_utc", "rows"]]
    text = f"""# Source evaluation

{md_table(rows)}

## Snapshots used
{md_table(manifest)}

## Licences
OpenStreetMap: ODbL, credit "OpenStreetMap contributors". GeoNames: CC BY 4.0. Wikipedia: CC BY-SA 4.0.

## Ethics
One request per page, at least 1 second apart, robots.txt checked for the scraped page, a User-Agent with a contact
email, and every later run reads the saved copy. Editor names in the OSM metadata are left in the raw file only.
"""
    (ctx.reports / "source_evaluation.md").write_text(text, encoding="utf-8")


def update_readme(ctx, facilities, links, notes):
    """Fill the numbers between the AUTO markers, so none is typed by hand."""
    path = ROOT / "README.md"
    if ctx.demo or not path.exists():
        return
    text = path.read_text(encoding="utf-8")
    counts = (f"{md_table(reconcile(ctx))}\n\nFinal dataset: **{len(facilities)} rows, {len(facilities.columns)} columns** in "
              f"`data/final/facilities.csv`; {len(links)} facility-specialty pairs in `facility_specialty_links.csv`.\n"
              "raw = rejected + merged_as_duplicate + final, so `difference` must be 0.")
    figures = "\n\n".join(f"**{title}.** {finding}\n\n![{title}](reports/figures/{file})" for file, title, finding in notes)
    for marker, content in (("COUNTS", counts), ("FIGURES", figures)):
        text = re.sub(rf"(<!-- AUTO:{marker} -->).*?(<!-- /AUTO:{marker} -->)",
                      lambda m, c=content: f"{m.group(1)}\n{c}\n{m.group(2)}", text, flags=re.S)
    path.write_text(text, encoding="utf-8")


def run(ctx):
    checks = read_csv(ctx.interim / "validation_checks.csv")
    if checks["passed"].ne("PASS").any():
        raise RuntimeError("validation has failures; fix them before publishing")
    facilities, links = publish_tables(ctx)
    notes = draw_all(ctx)
    text = "# Visualization notes\n\n" + "\n\n".join(f"## {t}\n`figures/{f}`\n\n{finding}" for f, t, finding in notes) + "\n"
    (ctx.reports / "visualization_notes.md").write_text(text, encoding="utf-8")
    changelog(ctx)
    quality_report(ctx)
    source_evaluation(ctx)
    update_readme(ctx, facilities, links, notes)
    ctx.log.info("published %d facilities (%d columns), %d links, %d figures", len(facilities), len(facilities.columns),
                 len(links), len(notes))
