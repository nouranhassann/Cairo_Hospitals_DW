"""Dates: explicit formats only, everything converted to UTC, invalid dates logged.

Owner: member 5 (dates and transformation lead)
"""
import re

import pandas as pd

from .phones import DIGITS

# (pattern, strptime format, what clock the source uses)
FORMATS = [
    (r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", "%Y-%m-%dT%H:%M:%SZ", "UTC"),   # Overpass "timestamp"
    (r"\d{1,2} [A-Z][a-z]+ \d{4}, at \d{2}:\d{2}", "%d %B %Y, at %H:%M", "UTC"),  # Wikipedia footer
    (r"\d{4}-\d{2}-\d{2}", "%Y-%m-%d", None),                                  # GeoNames, OSM check_date
    (r"\d{1,2}/\d{1,2}/\d{4}", "%d/%m/%Y", None),                              # day first, as written in Egypt
    (r"\d{4}-\d{2}", "%Y-%m", None),
]


def to_utc(text, default_zone):
    """Return (ISO UTC text, "") or ("", reason). default_zone is used when the text has no clock."""
    text = str(text).translate(DIGITS).strip()
    if not text:
        return "", ""
    footer = re.search(r"\d{1,2} [A-Z][a-z]+ \d{4}, at \d{2}:\d{2}", text)
    if footer:
        text = footer.group(0)
    for pattern, fmt, zone in FORMATS:
        if re.fullmatch(pattern, text):
            stamp = pd.to_datetime(text, format=fmt, errors="coerce")
            if pd.isna(stamp):
                return "", "impossible date"
            # Cairo's clock can jump at midnight in April, so 00:00 may not exist that day
            stamp = stamp.tz_localize(zone or default_zone, nonexistent="shift_forward", ambiguous=True)
            stamp = stamp.tz_convert("UTC")
            if stamp > pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1):
                return "", "date in the future"
            return stamp.strftime("%Y-%m-%dT%H:%M:%SZ"), ""
    return "", "unknown format"
