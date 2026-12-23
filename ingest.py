"""Stage 1, ingest: read the raw snapshots into one common table per source.

Owners: member 1 (GeoNames file), member 2 (Overpass JSON), member 3 (Wikipedia HTML)
Values are copied as they are; nothing is cleaned here.
"""
import csv
import io
import json
import re
import zipfile

import pandas as pd
from bs4 import BeautifulSoup

from .common import COMMON_COLUMNS, write_csv
from .download import latest_files

# Used only to check the names parsed from the readme (or if the readme changes its layout).
GEONAMES_COLUMNS = [
    "geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude", "feature_class",
    "feature_code", "country_code", "cc2", "admin1_code", "admin2_code", "admin3_code", "admin4_code",
    "population", "elevation", "dem", "timezone", "modification_date",
]


def common_frame(rows):
    return pd.DataFrame(rows).reindex(columns=COMMON_COLUMNS).fillna("").astype(str)


# ---------------------------------------------------------------- OpenStreetMap
def first_tag(tags, *keys):
    return next((tags[k] for k in keys if tags.get(k)), "")


def parse_osm(paths):
    rows = []
    for path in paths:
        for item in json.loads(path.read_text(encoding="utf-8"))["elements"]:
            tags = item.get("tags", {})
            point = item if "lat" in item else item.get("center", {})
            rows.append({
                "record_id": f"osm:{item['type']}/{item['id']}",
                "source": "osm",
                "name": first_tag(tags, "name", "official_name"),
                "name_ar": first_tag(tags, "name:ar"),
                "name_en": first_tag(tags, "name:en", "int_name"),
                "alt_names": ";".join(tags[k] for k in ("alt_name", "old_name", "short_name", "alt_name:en",
                                                        "alt_name:ar") if tags.get(k)),
                "facility_type": tags.get("amenity", ""),
                "lat": point.get("lat", ""),
                "lon": point.get("lon", ""),
                "phone": ";".join(tags[k] for k in ("phone", "contact:phone", "contact:mobile", "mobile", "phone:mobile")
                                  if tags.get(k)),
                "website": first_tag(tags, "website", "contact:website", "url"),
                "address": " ".join(tags[k] for k in ("addr:full", "addr:housenumber", "addr:street") if tags.get(k)),
                "district": ";".join(tags[k] for k in ("addr:district", "addr:suburb", "addr:neighbourhood",
                                                       "addr:subdistrict", "addr:quarter", "addr:city") if tags.get(k)),
                "city": first_tag(tags, "addr:governorate", "addr:province", "addr:state", "addr:city"),
                "specialty": ";".join(tags[k] for k in ("healthcare:speciality", "healthcare:specialty",
                                                        "medical_specialty") if tags.get(k)),
                "emergency": tags.get("emergency", ""),
                "updated": item.get("timestamp", ""),
                "survey_date": first_tag(tags, "check_date", "survey:date"),
            })
    return common_frame(rows)


# ---------------------------------------------------------------- GeoNames
def columns_from_readme(text):
    """The readme lists 'column name : description' under "The main 'geoname' table"."""
    start = text.find("The main 'geoname' table")
    names = []
    for line in text[start:].splitlines()[1:] if start >= 0 else []:
        match = re.match(r"^([a-z][a-z0-9 ]*?)\s*:\s", line)
        if match:
            names.append(match.group(1).strip().replace(" ", "_"))
        elif names and not line.strip():
            break
    return names


def read_geonames(paths, member, log=None):
    archive = next(p for p in paths if p.suffix == ".zip")
    readme = next(p for p in paths if p.suffix == ".txt").read_text(encoding="utf-8", errors="replace")
    columns = columns_from_readme(readme)
    if columns != GEONAMES_COLUMNS:
        if log:
            log.warning("readme column names differ from the expected 19; using the built-in list")
        columns = GEONAMES_COLUMNS
    with zipfile.ZipFile(archive) as zf:
        text = zf.read(member).decode("utf-8")
    # QUOTE_NONE: a quote mark inside a name must not swallow the following rows
    return pd.read_csv(io.StringIO(text), sep="\t", names=columns, header=None, dtype=str,
                       keep_default_na=False, quoting=csv.QUOTE_NONE)


def geonames_to_common(hospitals):
    has_arabic = re.compile("[\u0600-\u06ff]")
    rows = []
    for row in hospitals.itertuples():
        alternates = [a.strip() for a in row.alternatenames.split(",") if a.strip()]
        arabic = [a for a in alternates if has_arabic.search(a)]   # Arabic is hidden in the packed cell
        rows.append({
            "record_id": f"geonames:{row.geonameid}", "source": "geonames",
            "name": row.name, "name_ar": arabic[0] if arabic else "", "name_en": row.asciiname,
            "alt_names": ";".join(a for a in alternates if not a.startswith("http")),
            "facility_type": "hospital" if row.feature_code == "HSP" else "clinic",
            "lat": row.latitude, "lon": row.longitude, "updated": row.modification_date,
        })
    return common_frame(rows)


# ---------------------------------------------------------------- Wikipedia
def split_list_item(item):
    """Return (name, rest) from one <li>. The name is the leading link, or text up to a comma."""
    children = [c for c in item.contents if str(c).strip()]
    text = " ".join(item.get_text(" ", strip=True).split())
    text = re.sub(r"\s+([,.;:)])", r"\1", text).replace("( ", "(")
    if children and getattr(children[0], "name", None) == "a":
        name = " ".join(children[0].get_text(" ", strip=True).split())
        rest = text[len(name):].strip() if text.startswith(name) else ""
        # "Company - Branch": both parts are needed to tell the entries apart
        links = item.find_all("a")
        if re.match(r"^[-–]\s", rest) and len(links) > 1:
            branch = " ".join(links[1].get_text(" ", strip=True).split())
            return f"{name} - {branch}", rest.lstrip("-– ")[len(branch):].strip(" ,")
        return name, rest.lstrip(",-– ").strip()
    match = re.match(r"^([^,(]+?)\s*(?:[,(]|\s[-–]\s)(.*)$", text)
    return (match.group(1).strip(), match.group(2).rstrip(") ").strip()) if match else (text, "")


def parse_wikipedia(html, stop_sections):
    """Walk headings and lists in page order.

    The city is not written on each hospital: it is the last <h2> seen above the list,
    so we remember it while walking and copy it onto every <li>.
    """
    soup = BeautifulSoup(html, "lxml")
    edited = soup.find(id="footer-info-lastmod")
    updated = edited.get_text(" ", strip=True) if edited else ""
    body = soup.find(class_="mw-parser-output") or soup
    for junk in body.select("sup, style, script, .mw-editsection, .navbox, .reflist, .references, .toc, "
                            "#toc, .Z3988, .hatnote, .metadata, .infobox, .sidebar, .mw-cite-backlink"):
        junk.decompose()
    section, subsection, rows = "", "", []
    for node in body.find_all(["h2", "h3", "li"]):
        text = " ".join(node.get_text(" ", strip=True).split())
        if node.name == "h2":
            section, subsection = text, ""
        elif node.name == "h3":
            subsection = text
        elif section and section not in stop_sections and text:
            for nested in node.find_all(["ul", "ol"]):
                nested.extract()                      # sub-items are visited on their own
            name, rest = split_list_item(node)
            rows.append({
                "record_id": f"wikipedia:{len(rows) + 1:03d}", "source": "wikipedia",
                "name": name, "detail": rest, "city": section,
                "facility_type": "clinic" if "clinic" in name.lower() else "hospital",
                "specialty": subsection if section == "Specialized hospitals" else "",
                "updated": updated,
            })
    return common_frame(rows)


# ---------------------------------------------------------------- stage
def run(ctx):
    files = {s: latest_files(ctx, s) for s in ("osm", "geonames", "wikipedia")}
    missing = [s for s, paths in files.items() if not paths]
    if missing:
        raise RuntimeError(f"no raw data for {', '.join(missing)}. Run: python -m src.pipeline --download")
    conf = ctx.cfg["sources"]

    osm = parse_osm(files["osm"])
    raw_counts = {"osm": len(osm)}
    repeated = osm["record_id"].duplicated()
    for _, row in osm[repeated].iterrows():
        ctx.reject(row, "same_osm_object_in_two_tiles", "object crosses a tile border")
    osm = osm[~repeated]

    everything = read_geonames(files["geonames"], conf["geonames"]["member"], ctx.log)
    raw_counts["geonames"] = len(everything)
    keep = (everything["feature_class"] == "S") & everything["feature_code"].isin(conf["geonames"]["hospital_codes"])
    for row in everything[~keep].itertuples():
        ctx.reject({"source": "geonames", "record_id": f"geonames:{row.geonameid}", "name": row.name},
                   "not_a_hospital_code", f"{row.feature_class}.{row.feature_code}")
    geonames = geonames_to_common(everything[keep])
    # Places are kept for one job: checking our district centres against GeoNames.
    places = everything[everything["feature_class"].isin(["P", "A"])]
    write_csv(places[["geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude", "feature_code"]],
              ctx.interim / "geonames_places.csv")

    wikipedia = parse_wikipedia(files["wikipedia"][0].read_bytes(), conf["wikipedia"]["stop_sections"])
    raw_counts["wikipedia"] = len(wikipedia)

    for source, frame in (("osm", osm), ("geonames", geonames), ("wikipedia", wikipedia)):
        write_csv(frame, ctx.interim / f"1_{source}_ingested.csv")
        ctx.log.info("ingest: %s raw=%d kept=%d", source, raw_counts[source], len(frame))
    write_csv(pd.DataFrame({"source": raw_counts.keys(), "raw_rows": raw_counts.values()}),
              ctx.interim / "raw_counts.csv")
    ctx.save_stage_logs("ingest")
