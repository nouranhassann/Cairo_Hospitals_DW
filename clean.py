"""Stage 2, clean: names, coordinates, phones, dates, specialties, districts, duplicates.

Owner: member 4 (cleaning lead). Uses phones.py, text_features.py, dates.py and dedupe.py.

Missing-value policy: a value we do not know stays empty and is never guessed. The only
rows dropped for a missing value are those without any name, or map records without coordinates.
"""
import re

import pandas as pd

from . import dedupe
from .common import ROOT, SOURCES, distance_m, read_csv, to_float, write_csv
from .dates import to_utc
from .phones import parse_phones
from .text_features import ARABIC, district_table, find_district, find_specialties, normalize, split_scripts

# Cities whose name inside an entry means it is not in Greater Cairo, whatever heading it sits under.
OTHER_CITIES = re.compile(
    r"\b(alexandria|sharm el sheikh|hurghada|ass?i?y?o?ut|asyut|mansoura|zagazig|tanta|luxor|aswan|port said|suez|"
    r"ismailia|damietta|minya|sohag|qena|beni suef|fayoum)\b|الاسكندريه|شرم الشيخ|الغردقه|اسيوط")
SPECIALIZED_SECTION = "Specialized hospitals"


def in_box(lat, lon, box):
    south, west, north, east = box
    return south <= lat <= north and west <= lon <= east


# ---------------------------------------------------------------- one function per rule
def clean_names(ctx, df):
    aliases = read_csv(ROOT / "config" / "name_aliases.csv").set_index("raw_name")
    for i, row in df.iterrows():
        raw = row["name"]
        name = " ".join(raw.split())
        arabic, latin = split_scripts(name)
        if name in aliases.index:
            latin, arabic = aliases.at[name, "name_en"], aliases.at[name, "name_ar"]
        name_ar, name_en = " ".join(row["name_ar"].split()) or arabic, " ".join(row["name_en"].split()) or latin
        if name_en and ARABIC.search(name_en):            # Arabic typed in the English field
            name_en = split_scripts(name_en)[1]
        if arabic and latin and raw:
            ctx.change("names", "name", "split mixed Arabic and English name", row["record_id"], raw, f"{arabic} | {latin}")
        if name_ar and not row["name_ar"]:
            ctx.change("names", "name_ar", "fill Arabic name from the general name", row["record_id"], "", name_ar)
        if name_en and not row["name_en"]:
            ctx.change("names", "name_en", "fill English name from the general name", row["record_id"], "", name_en)
        df.loc[i, ["name_ar", "name_en"]] = [name_ar, name_en]
        df.at[i, "name"] = name or name_en or name_ar
    empty = df["name"].str.strip() == ""
    for _, row in df[empty].iterrows():
        ctx.reject(row, "no_name", "no name in any language")
    return df[~empty]


def filter_city(ctx, df):
    """Wikipedia only: keep the Greater Cairo groups."""
    allowed = ctx.cfg["sources"]["wikipedia"]["greater_cairo_cities"]
    keep = []
    for i, row in df.iterrows():
        text = f"{row['name']} {row['detail']}"
        other = OTHER_CITIES.search(normalize(text))
        if row["city"] not in allowed + [SPECIALIZED_SECTION]:
            ctx.reject(row, "city_outside_greater_cairo", row["city"])
        elif other:
            ctx.reject(row, "name_says_other_city", f"listed under {row['city']} but mentions {other.group(0)}")
        else:
            keep.append(i)
            if row["city"] == SPECIALIZED_SECTION:
                # This section is grouped by disease, so the heading is not a city.
                words = normalize(text)
                governorate = dict(zip(district_table()["district"], district_table()["governorate"]))
                city = ("Giza" if "giza" in words.split() else "Cairo" if "cairo" in words.split()
                        else governorate.get(find_district(text), "Unknown"))
                df.at[i, "city"] = city
                ctx.change("city", "city", "disease section: take the city from the entry text", row["record_id"],
                           row["city"], city)
    return df.loc[keep]


def clean_coordinates(ctx, df):
    box, center = ctx.cfg["greater_cairo_bbox"], ctx.cfg["center"]
    keep = []
    for i, row in df.iterrows():
        lat, lon = to_float(row["lat"]), to_float(row["lon"])
        if row["source"] == "wikipedia":
            keep.append(i)                               # the page gives no coordinates
        elif lat is None or lon is None:
            ctx.reject(row, "no_coordinates", "")
        elif not in_box(lat, lon, box):
            ctx.reject(row, "outside_greater_cairo", f"{lat:.4f}, {lon:.4f}")
        else:
            keep.append(i)
            df.at[i, "distance_to_center_km"] = f"{distance_m(lat, lon, *center) / 1000:.2f}"
    return df.loc[keep]


def clean_phones(ctx, df):
    df["phones"], df["hotlines"] = "", ""
    for i, row in df[df["phone"] != ""].iterrows():
        phones, hotlines, problems = parse_phones(row["phone"])
        df.at[i, "phones"], df.at[i, "hotlines"] = ";".join(phones), ";".join(hotlines)
        if ";".join(phones) != row["phone"]:
            ctx.change("phones", "phone", "convert to +20 international format", row["record_id"], row["phone"],
                       ";".join(phones + hotlines))
        for problem in problems:
            ctx.change("phones", "phone", "drop a number that cannot be valid", row["record_id"], problem, "")
    return df


def clean_dates(ctx, df):
    local = ctx.cfg["dates"]["local_timezone"]
    for source_col, new_col, zone in (("updated", "last_updated_utc", "UTC"), ("survey_date", "surveyed_utc", local)):
        df[new_col] = ""
        for i, row in df[df[source_col] != ""].iterrows():
            value, problem = to_utc(row[source_col], zone)
            df.at[i, new_col] = value
            if problem:
                ctx.log.warning("invalid date in %s, %s: %r (%s)", row["record_id"], source_col, row[source_col], problem)
                ctx.change("dates", source_col, f"invalid date emptied: {problem}", row["record_id"], row[source_col], "")
            elif value != row[source_col]:
                ctx.change("dates", source_col, "explicit format converted to UTC", row["record_id"], row[source_col], value)
    return df


def clean_specialties(ctx, df):
    """Tags first, then words in the name or the Wikipedia heading, all mapped to the vocabulary."""
    df["specialties"], df["specialty_origin"] = "", ""
    unmapped = []
    for i, row in df.iterrows():
        found = {}
        for value in re.split(r"[;,،/|]", row["specialty"]):
            codes, rest = find_specialties(value, from_tag=True)
            for code in codes:
                found.setdefault(code, "tag" if row["source"] == "osm" else "heading")
            if not codes and rest:
                unmapped.append({"record_id": row["record_id"], "value": value.strip()})
        text = " ; ".join([row["name"], row["name_ar"], row["name_en"], row["detail"]])
        for code in find_specialties(text, from_tag=False)[0]:
            found.setdefault(code, "name")
        df.at[i, "specialties"] = ";".join(found)
        df.at[i, "specialty_origin"] = ";".join(f"{c}={o}" for c, o in found.items())
        if found:
            ctx.change("specialties", "specialty", "map Arabic and English words to the vocabulary", row["record_id"],
                       row["specialty"] or row["name"], ";".join(found))
    write_csv(pd.DataFrame(unmapped, columns=["record_id", "value"]), ctx.interim / "unmapped_specialties.csv")
    return df


def nearest_district(lat, lon, max_km):
    table = district_table()
    best = min(((distance_m(lat, lon, r.lat, r.lon) / 1000, r.district) for r in table.itertuples()))
    return best[1] if best[0] <= max_km else ""


def assign_district(ctx, df):
    """1) address tag or text after the name, 2) nearest district centre, 3) Unassigned."""
    governorate = dict(zip(district_table()["district"], district_table()["governorate"]))
    df["district_method"], df["governorate"], raw = "", "", df["district"].copy()
    for i, row in df.iterrows():
        lat, lon = to_float(row["lat"]), to_float(row["lon"])
        district, method = find_district(row["district"]), "address_tag"
        if not district and row["detail"]:
            district, method = find_district(row["detail"]), "text_after_name"
        # A name is weak evidence ("Ain Shams University Hospital" is in Abbasia), so
        # it is used only when there are no coordinates and it is not a university.
        if not district and lat is None and "university" not in row["name"].lower():
            district, method = find_district(row["name"]), "words_in_name"
        if not district and lat is not None:
            district = nearest_district(lat, lon, ctx.cfg["districts"]["nearest_center_max_km"])
            method = "nearest_center"
        if not district:
            district, method = "Unassigned", "none"
        city_text = row["city"] if row["city"] in ("Cairo", "Giza") else "Unknown"
        df.loc[i, ["district", "district_method", "governorate"]] = [
            district, method, governorate.get(district, city_text)]
        ctx.change("districts", "district", f"standard district from {method}", row["record_id"], raw[i], district)
    return df


# ---------------------------------------------------------------- stage
def run(ctx):
    for source in SOURCES:
        df = read_csv(ctx.interim / f"1_{source}_ingested.csv")
        df["distance_to_center_km"] = ""
        before = len(df)
        df = clean_names(ctx, df)
        if source == "wikipedia":
            df = filter_city(ctx, df)
        df = clean_coordinates(ctx, df)
        df = clean_phones(ctx, df)
        df = clean_dates(ctx, df)
        df = clean_specialties(ctx, df)
        if source == "osm":
            (ctx.interim / "unmapped_specialties.csv").replace(ctx.interim / "unmapped_specialties_osm.csv")
        df = assign_district(ctx, df)
        df["source_records"] = df["record_id"]
        df = dedupe.within_source(ctx, df.reset_index(drop=True), source)
        write_csv(df, ctx.interim / f"2_{source}_clean.csv")
        ctx.log.info("clean: %s %d -> %d rows", source, before, len(df))
    (ctx.interim / "unmapped_specialties.csv").unlink(missing_ok=True)
    ctx.save_stage_logs("clean")
