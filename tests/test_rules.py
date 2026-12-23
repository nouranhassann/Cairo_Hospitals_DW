"""Run: python -m pytest -q"""
import pandas as pd
import pytest

from src.common import Context
from src.dates import to_utc
from src.dedupe import within_source
from src.download import make_tiles
from src.ingest import GEONAMES_COLUMNS, columns_from_readme, parse_wikipedia
from src.phones import E164, parse_phones
from src.text_features import compare_names, find_district, find_specialties, normalize, split_scripts


@pytest.mark.parametrize("text, phones, hotlines", [
    ("٠٢-٢٥٠٠٠٠٠١", ["+20225000001"], []),                        # Arabic digits
    ("۰۱۰۰۰۰۰۰۰۰۲", ["+201000000002"], []),                       # Persian digits
    ("+20 (0)2 25000001", ["+20225000001"], []),
    ("0020 2 3500 0001", ["+20235000001"], []),
    ("+20 02 25000001", ["+20225000001"], []),
    ("25000001", ["+20225000001"], []),                            # Cairo number without area code
    ("+20 2 25000001;+20 100 000 0002", ["+20225000001", "+201000000002"], []),
    ("02 25000001 / 19900", ["+20225000001"], ["19900"]),
    ("0225000001 01000000002", ["+20225000001", "+201000000002"], []),
    ("0225000001 0225000001", ["+20225000001"], []),               # repeated
    ("040-3300001", ["+20403300001"], []),                         # Tanta landline
    ("201000000002", ["+201000000002"], []),
    ("2500001", [], []), ("123", [], []), ("call us", [], []), ("", [], []),
])
def test_phones(text, phones, hotlines):
    got = parse_phones(text)
    assert got[0] == phones and got[1] == hotlines
    assert all(E164.match(p) for p in got[0])


def test_arabic_normalisation():
    assert normalize("مُسْتَشْفَى الأطفـــال") == normalize("مستشفي الاطفال")
    assert normalize("٥٧٣٥٧") == "57357"
    assert split_scripts("مستشفى النيل Nile Hospital") == ("مستشفى النيل", "Nile Hospital")


@pytest.mark.parametrize("text, tag, codes", [
    ("dentist", True, ["dentistry"]), ("مستشفى النور للعيون", False, ["ophthalmology"]),
    ("مركز أطفال أنابيب", False, ["fertility"]), ("مستشفى والأطفال", False, ["paediatrics"]),
    ("Some General Hospital", False, []), ("general", True, ["general_medicine"]),
    ("Children's Cancer Hospital", False, ["oncology", "paediatrics"]), ("مستشفى عين شمس", False, []),
    ("Bone diseases", True, ["orthopaedics"]), ("Eye Diseases", True, ["ophthalmology"]), ("(IVF&ICSI)", False, ["fertility"]),
])
def test_specialties(text, tag, codes):
    assert sorted(find_specialties(text, tag)[0]) == sorted(codes)


def test_districts():
    assert find_district("شبرا الخيمة") == "Shubra El Kheima"
    assert find_district("Mohandesin, Giza (branch)") == "Mohandessin"
    assert find_district("Maddi") == "Maadi"


def test_names():
    assert compare_names("El Nozha Hospital", "Al-Nozha Hospital")[0] == 100
    score, method, conflict = compare_names("El Salam Eye Hospital", "مستشفى السلام للعيون")
    assert score == 100 and method == "arabic_vs_latin" and not conflict
    assert compare_names("Ain Shams University Hospital", "Ain Shams Specialized Hospital")[2]


@pytest.mark.parametrize("text, expected", [
    ("2024-05-05T10:00:00Z", "2024-05-05T10:00:00Z"),
    ("2024-01-15", "2024-01-14T22:00:00Z"),            # Cairo is UTC+2 in winter
    ("2024-07-15", "2024-07-14T21:00:00Z"),            # and UTC+3 in summer
    ("2024-04-26", "2024-04-25T22:00:00Z"),            # midnight does not exist: the clock jumps to 01:00
    ("15/03/2024", "2024-03-14T22:00:00Z"),
    ("This page was last edited on 3 December 2025, at 12:07 (UTC).", "2025-12-03T12:07:00Z"),
    ("2024-13-40", ""), ("last year", ""), ("2999-01-01", ""),
])
def test_dates(text, expected):
    assert to_utc(text, "Africa/Cairo")[0] == expected


# The same markup patterns and entries as the live page (checked on 23 December 2026).
WIKI = """<div class="mw-parser-output"><p>This is a list</p>
<div class="mw-heading mw-heading2"><h2 id="Cairo">Cairo</h2><span class="mw-editsection">[<a>edit</a>]</span></div><ul>
<li><a href="#">57357</a></li><li><a href="#">Adam International Hospital</a> (IVF&amp;ICSI)</li>
<li><a href="#">Ain Shams Specialized Hospital</a>, Abbasia<sup>[1]</sup></li><li>Al Salam Hospital</li>
<li><a href="#">Egyptian Medical Services Co. (EMS)</a> - <a href="#">Cairo Dialysis Center</a></li>
<li><a href="#">Dar el Hekma Hospital</a>, <a href="#">Nasr City</a></li></ul>
<h2><span class="mw-headline">Zagazig</span></h2><h3>Private hospitals</h3><ul><li><a href="#">Al Salam Hospital</a></li></ul>
<h2>Specialized hospitals</h2><h3>Eye Diseases</h3><ul><li>Dr Khalil Eye Clinic, <a href="#">Eye of Cairo</a></li>
<li><a>Parent</a>:<ul><li><a>Child</a></li></ul></li></ul>
<h2>References</h2><ul><li>Not a hospital</li></ul></div>
<li id="footer-info-lastmod">This page was last edited on 3 December 2025, at 12:07 (UTC).</li>"""


def test_wikipedia_keeps_the_city_of_each_heading():
    df = parse_wikipedia(WIKI, ["References"]).set_index("name")
    assert df.at["57357", "city"] == "Cairo"
    assert df.loc["Al Salam Hospital", "city"].tolist() == ["Cairo", "Zagazig"]
    assert df.at["Ain Shams Specialized Hospital", "detail"] == "Abbasia"
    assert df.at["Dar el Hekma Hospital", "detail"] == "Nasr City"
    assert "Egyptian Medical Services Co. (EMS) - Cairo Dialysis Center" in df.index
    assert df.at["Dr Khalil Eye Clinic", "specialty"] == "Eye Diseases"
    assert {"Parent", "Child"} <= set(df.index) and "Not a hospital" not in df.index


def test_readme_columns():
    readme = "The main 'geoname' table has the following fields :\n-----\n" + "\n".join(
        f"{c.replace('_', ' ')}   : something" for c in GEONAMES_COLUMNS) + "\n\nother : x"
    assert columns_from_readme(readme) == GEONAMES_COLUMNS


def test_tiles_cover_the_box():
    tiles = make_tiles([0, 0, 2, 4], 2, 2)
    assert len(tiles) == 4 and tiles[0] == (0, 0, 1, 2) and tiles[-1] == (1, 2, 2, 4)


def make_rows(*rows):
    base = dict.fromkeys(["name_ar", "name_en", "alt_names", "phones", "hotlines", "specialties", "specialty_origin", "website",
                          "address", "last_updated_utc", "city", "lat", "lon"], "")
    return pd.DataFrame([{**base, "record_id": f"osm:node/{i}", "source": "osm", "source_records": f"osm:node/{i}", **r}
                         for i, r in enumerate(rows)])


def test_shared_phone_rule(tmp_path):
    ctx = Context(demo=True)
    ctx.interim = tmp_path
    near = make_rows({"name": "Alpha Clinic", "phones": "+20225000001", "lat": "30.06", "lon": "31.34"},
                     {"name": "Totally Other", "phones": "+20225000001", "lat": "30.0604", "lon": "31.3404", "website": "x"})
    out = within_source(ctx, near, "osm")
    assert len(out) == 1 and out.at[0, "website"] == "x" and out.at[0, "source_records"].count("osm:") == 2
    far = make_rows({"name": "Chain Maadi", "phones": "+20225000001", "lat": "29.96", "lon": "31.25"},
                    {"name": "Chain October", "phones": "+20225000001", "lat": "29.96", "lon": "30.92"})
    out = within_source(ctx, far, "osm")
    assert len(out) == 2 and out["phones"].eq("").all() and out["shared_phones"].eq("+20225000001").all()
