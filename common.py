"""Shared plumbing: settings, folders, logging, the change log and rejected rows.

Owner: member 6 (validation and publishing lead)
"""
import hashlib
import logging
import math
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ["osm", "geonames", "wikipedia"]

# Every source is parsed into these columns, all kept as text until cleaning.
COMMON_COLUMNS = [
    "record_id", "source", "name", "name_ar", "name_en", "alt_names", "facility_type",
    "lat", "lon", "phone", "website", "address", "district", "city", "detail",
    "specialty", "emergency", "updated", "survey_date",
]
REJECT_COLUMNS = ["source", "record_id", "name", "reject_reason", "detail"]
CHANGE_COLUMNS = ["stage", "step", "column", "rule", "record_id", "before", "after"]


class Context:
    """Settings + folders + the running lists of changes and rejected rows."""

    def __init__(self, demo=False, config_path=None):
        self.demo = demo
        self.cfg = yaml.safe_load(Path(config_path or ROOT / "config.yaml").read_text(encoding="utf-8"))
        out = ROOT / "demo_output" if demo else ROOT
        self.out = out
        # Demo mode reads the invented sample and never touches the real folders.
        self.raw = ROOT / "sample_data" if demo else ROOT / "data" / "raw"
        self.manifest = self.raw / "MANIFEST.csv"
        self.interim = out / "data" / "interim"
        self.rejected = out / "data" / "rejected"
        self.final = out / "data" / "final"
        self.reports = out / "reports"
        self.figures = self.reports / "figures"
        self.logs = out / "logs"
        for folder in (self.raw, self.interim, self.rejected, self.final, self.figures, self.logs):
            folder.mkdir(parents=True, exist_ok=True)
        self.log = make_logger(self.logs / "pipeline.log")
        self.overrides_path = (out if demo else ROOT / "config") / "match_overrides.csv"
        self._changes, self._rejects = [], []

    # ---- change log: one line per changed cell, summarised later ----
    def change(self, step, column, rule, record_id, before, after):
        self._changes.append([None, step, column, rule, record_id, before, after])

    def reject(self, row, reason, detail=""):
        self._rejects.append([row["source"], row["record_id"], row.get("name", ""), reason, detail])

    def save_stage_logs(self, stage):
        """Write this stage's changes and rejects, replacing those of an earlier run."""
        changes = pd.DataFrame(self._changes, columns=CHANGE_COLUMNS)
        changes["stage"] = stage
        write_csv(changes, self.interim / f"row_changes_{stage}.csv")
        rejects = pd.DataFrame(self._rejects, columns=REJECT_COLUMNS)
        write_csv(rejects, self.rejected / f"rejected_{stage}.csv")
        for (source, reason), n in rejects.groupby(["source", "reject_reason"]).size().items():
            self.log.info("%s: rejected %d %s rows, reason=%s", stage, n, source, reason)
        self._changes, self._rejects = [], []


def make_logger(path):
    logger = logging.getLogger("pipeline")
    logger.setLevel(logging.INFO)
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)
    formatter = logging.Formatter("%(asctime)sZ %(levelname)s %(message)s", "%Y-%m-%dT%H:%M:%S")
    formatter.converter = time.gmtime  # UTC in the log file
    for handler in (logging.FileHandler(path, encoding="utf-8"), logging.StreamHandler()):
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def utc_now():
    return datetime.now(timezone.utc)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_csv(path):
    """Read as text with empty strings, so '057' or '19xxx' never turn into numbers."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def write_csv(df, path):
    # utf-8-sig lets Excel open Arabic correctly
    df.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n")


def to_float(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def distance_m(lat1, lon1, lat2, lon2):
    """Great-circle (haversine) distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371008.8 * math.asin(math.sqrt(a))


def split_list(text):
    return [part for part in str(text).split(";") if part]


def union(*texts):
    """Join ';' lists, keeping order and dropping repeats."""
    seen = {}
    for text in texts:
        for part in split_list(text):
            seen.setdefault(part, None)
    return ";".join(seen)


def md_table(df):
    """Small markdown table without extra libraries."""
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(map(cell, df.columns)) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(map(cell, row)) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)
