"""Stage 0 (needs internet): fetch the raw snapshots and record them in the manifest.

Owners: member 1 (files, manifest), member 2 (API), member 3 (scraper)

Each file is downloaded once. Later runs read the saved copy; `--refresh` adds a new
dated snapshot next to the old one and never overwrites it.
"""
import io
import json
import time
import zipfile
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests

from .common import read_csv, sha256, utc_now, write_csv

MANIFEST_COLUMNS = ["file", "source", "source_url", "retrieved_at_utc", "sha256", "rows", "notes"]
RETRY_STATUS = {406, 429, 500, 502, 503, 504}


class DownloadError(RuntimeError):
    pass


def user_agent(cfg):
    email = cfg["contact_email"]
    if "CHANGE_ME" in email or "@" not in email:
        raise DownloadError("Set contact_email in config.yaml first: the sites ask for a real contact.")
    return f"{cfg['project_name']}; contact: {email}"


def request_with_retries(ctx, method, url, **kwargs):
    """GET/POST with a timeout, retries and a growing wait. Returns the response."""
    http = ctx.cfg["http"]
    headers = {"User-Agent": user_agent(ctx.cfg), "Accept": "*/*"}
    last = ""
    for attempt in range(1, http["max_retries"] + 1):
        try:
            response = requests.request(method, url, headers=headers, timeout=http["timeout_s"], **kwargs)
            if response.status_code == 200:
                return response
            last = f"HTTP {response.status_code}"
            if response.status_code not in RETRY_STATUS:
                break                      # e.g. 403/404: trying again will not help
        except requests.RequestException as exc:
            response, last = None, type(exc).__name__
        if attempt == http["max_retries"]:
            break
        wait = http["backoff_s"] * 2 ** (attempt - 1)
        if response is not None and response.status_code in (406, 429):
            wait = max(wait, ctx.cfg["sources"]["overpass"]["wait_when_busy_s"])
        ctx.log.warning("%s: %s, attempt %d, waiting %d s", url, last, attempt, wait)
        time.sleep(wait)
    raise DownloadError(f"{url} failed: {last}")


# ---------------------------------------------------------------- manifest
def load_manifest(ctx):
    if ctx.manifest.exists():
        return read_csv(ctx.manifest)
    return pd.DataFrame(columns=MANIFEST_COLUMNS)


def latest_files(ctx, source):
    """Files of the newest snapshot of a source (Overpass has one file per tile)."""
    rows = load_manifest(ctx)
    rows = rows[rows["source"] == source]
    if rows.empty:
        return []
    newest = rows["retrieved_at_utc"].max()
    return [ctx.raw / name for name in sorted(rows.loc[rows["retrieved_at_utc"] == newest, "file"])]


def verify_manifest(ctx):
    """Re-hash every raw file. Returns a list of problems (empty = all good)."""
    rows = load_manifest(ctx)
    problems = [] if len(rows) else ["the manifest is empty: run the download first"]
    for row in rows.itertuples():
        path = ctx.raw / row.file
        if not path.exists():
            problems.append(f"{row.file}: missing")
        elif sha256(path) != row.sha256:
            problems.append(f"{row.file}: hash differs from the manifest")
    return problems


def save_snapshot(ctx, source, files, retrieved):
    """files: list of (name, bytes, url, rows, notes). Written together or not at all."""
    entries = []
    for name, content, url, rows, notes in files:
        path = ctx.raw / name
        if path.exists():
            raise DownloadError(f"{name} already exists; raw files are never overwritten")
        path.write_bytes(content)
        entries.append([name, source, url, retrieved.strftime("%Y-%m-%dT%H:%M:%SZ"), sha256(path), rows, notes])
        ctx.log.info("saved raw/%s (%s rows)", name, rows)
    table = pd.concat([load_manifest(ctx), pd.DataFrame(entries, columns=MANIFEST_COLUMNS)], ignore_index=True)
    write_csv(table, ctx.manifest)


# ---------------------------------------------------------------- Overpass API
def overpass_query(box, timeout, limit=""):
    s, w, n, e = box
    # nwr = nodes, ways and relations; "center" gives one point for buildings; "meta" gives timestamps
    return (f"[out:json][timeout:{timeout}];"
            f'nwr["amenity"~"^(hospital|clinic)$"]({s:.5f},{w:.5f},{n:.5f},{e:.5f});'
            f"out meta center {limit};")


def make_tiles(box, rows, cols):
    s, w, n, e = box
    dy, dx = (n - s) / rows, (e - w) / cols
    return [(s + r * dy, w + c * dx, s + (r + 1) * dy, w + (c + 1) * dx)
            for r in range(rows) for c in range(cols)]


def fetch_overpass(ctx, query):
    last = None
    for endpoint in ctx.cfg["sources"]["overpass"]["endpoints"]:
        try:
            response = request_with_retries(ctx, "POST", endpoint, data={"data": query})
            payload = json.loads(response.content)
            # Overpass can answer 200 with a "remark" when it timed out: that result is incomplete.
            if "remark" in payload:
                raise DownloadError(f"{endpoint}: {payload['remark']}")
            return endpoint, response.content, payload
        except (DownloadError, ValueError) as exc:
            last = exc
            ctx.log.warning("Overpass endpoint failed, trying the next one: %s", exc)
    raise DownloadError(f"every Overpass endpoint failed; last error: {last}")


def download_osm(ctx):
    conf = ctx.cfg["sources"]["overpass"]
    now = utc_now()
    files = []
    for i, tile in enumerate(make_tiles(ctx.cfg["query_bbox"], *conf["tiles"]), start=1):
        if i > 1:
            time.sleep(conf["wait_between_tiles_s"])
        query = overpass_query(tile, conf["server_timeout_s"])
        endpoint, content, payload = fetch_overpass(ctx, query)
        files.append((f"osm_tile{i}_{now:%Y%m%dT%H%M%SZ}.json", content, endpoint,
                      len(payload["elements"]), query))
    if sum(f[3] for f in files) == 0:
        raise DownloadError("Overpass returned no facilities at all; nothing saved")
    save_snapshot(ctx, "osm", files, now)


# ---------------------------------------------------------------- GeoNames file
def download_geonames(ctx):
    conf = ctx.cfg["sources"]["geonames"]
    now = utc_now()
    archive = request_with_retries(ctx, "GET", conf["url"]).content
    time.sleep(1)
    readme = request_with_retries(ctx, "GET", conf["readme_url"]).content
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        rows = sum(1 for _ in zf.open(conf["member"]))
    save_snapshot(ctx, "geonames", [
        (f"geonames_EG_{now:%Y%m%dT%H%M%SZ}.zip", archive, conf["url"], rows, "tab-separated, no header"),
        (f"geonames_readme_{now:%Y%m%dT%H%M%SZ}.txt", readme, conf["readme_url"],
         len(readme.splitlines()), "column names of EG.txt"),
    ], now)


# ---------------------------------------------------------------- Wikipedia page
def download_wikipedia(ctx):
    conf = ctx.cfg["sources"]["wikipedia"]
    agent = user_agent(ctx.cfg)
    robots = RobotFileParser()
    robots.parse(request_with_retries(ctx, "GET", conf["robots_url"]).text.splitlines())
    if not robots.can_fetch(agent, conf["url"]):
        raise DownloadError("robots.txt does not allow this page; not scraping it")
    delay = max(1.0, float(conf["delay_s"]), float(robots.crawl_delay(agent) or 0))
    ctx.log.info("robots.txt allows the page; waiting %.1f s before the request", delay)
    time.sleep(delay)
    now = utc_now()
    page = request_with_retries(ctx, "GET", conf["url"]).content
    if b"<li" not in page:
        raise DownloadError("the Wikipedia page has no lists; its layout may have changed")
    save_snapshot(ctx, "wikipedia", [
        (f"wikipedia_hospitals_{now:%Y%m%dT%H%M%SZ}.html", page, conf["url"], page.count(b"<li"),
         "rows = number of <li> tags on the whole page"),
    ], now)


DOWNLOADERS = {"osm": download_osm, "geonames": download_geonames, "wikipedia": download_wikipedia}


def download_all(ctx, refresh=False):
    if ctx.demo:
        raise DownloadError("demo mode uses the invented sample and never downloads")
    user_agent(ctx.cfg)
    failed = []
    for source, download in DOWNLOADERS.items():
        if latest_files(ctx, source) and not refresh:
            ctx.log.info("%s: already saved, using the cached copy", source)
            continue
        try:
            download(ctx)
        except (DownloadError, zipfile.BadZipFile, KeyError) as exc:
            ctx.log.error("%s: %s", source, exc)
            failed.append(f"{source}: {exc}")
    if failed:
        raise DownloadError("; ".join(failed) + ". Run the same command again: finished sources are kept.")


def download_sample(ctx, n):
    """For the defense: a live n-record API call, saved apart from the raw data."""
    query = overpass_query(ctx.cfg["greater_cairo_bbox"], 60, n)
    _, content, payload = fetch_overpass(ctx, query)
    folder = ctx.out / "data" / "sample_check"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"osm_sample_{utc_now():%Y%m%dT%H%M%SZ}.json"
    path.write_bytes(content)
    for item in payload["elements"]:
        ctx.log.info("sample %s/%s %s", item["type"], item["id"], item.get("tags", {}).get("name", "(no name)"))
    return path, len(payload["elements"])
