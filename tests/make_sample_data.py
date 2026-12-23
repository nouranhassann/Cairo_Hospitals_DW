"""Build sample_data/: INVENTED facilities in the exact format of the 3 sources.

Every name, phone and position is made up. It exists only to test the code and the GUI.
"""
import io
import json
import random
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from src.common import Context  # noqa: E402
from src.download import save_snapshot  # noqa: E402
from src.ingest import GEONAMES_COLUMNS  # noqa: E402
from src.text_features import district_table  # noqa: E402

random.seed(10)
WORDS = [("Lotus", "لوتس"), ("Yasmin", "ياسمين"), ("Marjan", "مرجان"), ("Zomorod", "زمرد"), ("Karnak", "كرنك"),
         ("Sondos", "سندس"), ("Rayhan", "ريحان"), ("Fanar", "فنار"), ("Kawkab", "كوكب"), ("Nesma", "نسمة"),
         ("Waha", "واحة"), ("Bostan", "بستان"), ("Safsaf", "صفصاف"), ("Marsa", "مرسى"), ("Handasa", "هندسة"),
         ("Banafseg", "بنفسج"), ("Morgana", "مرجانة"), ("Shoaa", "شعاع"), ("Rabwa", "ربوة"), ("Sanabel", "سنابل")]
KINDS = [("Hospital", "مستشفى {}", ""), ("Eye Hospital", "مستشفى {} للعيون", "ophthalmology"),
         ("Dental Clinic", "عيادة {} للأسنان", "dentist"), ("Children Hospital", "مستشفى {} للأطفال", "paediatrics"),
         ("Specialized Hospital", "مستشفى {} التخصصي", "general;surgery;cardiology"),
         ("Medical Center", "مركز {} الطبي", "internal;dermatology"), ("Kidney Center", "مركز {} للكلى", "nephrology")]
AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def phone(i):
    n = f"2000{i:04d}"                       # 02 2000xxxx: invented range
    return [f"+20 2 {n}", f"02-{n}", f"(02) {n}".translate(AR), n, f"0020{'2' + n}",
            f"02{n}; 0100000{i:04d}", f"02 {n} / 19{900 + i % 90}", f"02-{n[:5]}"][i % 8]


def osm_elements():
    districts = district_table().to_dict("records")
    items, truth = [], []
    for i in range(170):
        word, kind = WORDS[(i * 7) % len(WORDS)], KINDS[(i * 3 + i // 20) % len(KINDS)]
        d = districts[int(random.triangular(0, len(districts) - 1, 14))]
        lat, lon = d["lat"] + random.uniform(-.008, .008), d["lon"] + random.uniform(-.008, .008)
        en, ar = f"{word[0]} {kind[0]} {d['district']}", kind[1].format(word[1]) + " " + d["district_ar"]
        tags = {"amenity": "clinic" if "Clinic" in en else "hospital"}
        style = i % 5
        tags["name"] = ar if style in (0, 1) else en if style == 2 else f"{ar} {en}" if style == 3 else ar
        if style in (1, 4):
            tags["name:en"] = en
        if i % 3:
            tags[random.choice(["phone", "contact:phone"])] = phone(i)
        if kind[2] and i % 2:
            tags["healthcare:speciality"] = kind[2]
        if i % 4 == 0:
            tags["addr:suburb"] = d["district_ar"] if i % 8 else d["district"]
        if i % 6 == 0:
            tags["website"] = f"https://facility{i}.example"
        if i % 9 == 0:
            tags["check_date"] = ["2025-04-25", "2024-13-40", "15/03/2024", "last year"][i // 9 % 4]
        item = {"type": "node" if i % 3 else "way", "id": 900000 + i, "timestamp": f"20{18 + i % 8}-0{1 + i % 9}-1{i % 10}T08:3{i % 6}:00Z",
                "version": 1, "tags": tags}
        item.update({"lat": lat, "lon": lon} if item["type"] == "node" else {"center": {"lat": lat, "lon": lon}})
        items.append(item)
        truth.append((en, ar, lat, lon, d))
    def extra(n, name, lat, lon, **tags):
        items.append({"type": "node", "id": 990000 + n, "lat": lat, "lon": lon, "timestamp": "2024-05-05T10:00:00Z",
                      "tags": {"amenity": "hospital", **({"name": name} if name else {}), **tags}})
    extra(1, "", 30.05, 31.24, phone="0220009001")                                        # no name
    extra(2, "Far Desert Hospital", 29.60, 30.70)                                        # outside the box
    extra(3, truth[1][0], truth[1][2] + .0005, truth[1][3])                              # similar name within 200 m
    extra(4, "Alpha Tower Clinic", 30.0600, 31.3400, phone="0220009100")                 # same phone, other name, near
    extra(5, "عيادة برج ألفا", 30.0604, 31.3404, phone="٠٢٢٠٠٠٩١٠٠")
    extra(6, "Chain Branch Maadi", 29.9600, 31.2570, phone="0220009200")                 # chain: same phone, far apart
    extra(7, "Chain Branch October", 29.9600, 30.9200, phone="0220009200")
    items.append(dict(items[5]))                                                         # same object in two tiles
    return items, truth


def build():
    ctx = Context(demo=True)
    for old in ctx.raw.glob("*"):
        old.unlink()
    now = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    items, truth = osm_elements()
    half = len(items) // 2
    save_snapshot(ctx, "osm", [(f"osm_tile{k}_sample.json", json.dumps({"version": 0.6, "elements": part}, ensure_ascii=False, indent=1).encode(),
                                "invented", len(part), "INVENTED DATA") for k, part in ((1, items[:half]), (2, items[half:]))], now)

    lines = []
    def geo(gid, name, alternates, lat, lon, cls, code, date="2017-06-12"):
        lines.append("\t".join([str(gid), name, name, alternates, f"{lat:.5f}", f"{lon:.5f}", cls, code, "EG", "", "11", "", "", "",
                                "0", "", "30", "Africa/Cairo", date]))
    for k, i in enumerate(range(2, 170, 9)):
        en, ar, lat, lon, _ = truth[i]
        geo(700000 + k, en.replace("Hospital", "Hospital").replace("El ", "Al "), f"{en},{ar}", lat + .002, lon - .001, "S", "HSP" if k % 4 else "HSPC")
    for k in range(6):
        geo(710000 + k, f"Provincial \"Fever\" Hospital {k}", "", 24.1 + k, 32.0, "S", "HSP")
    for k in range(5):
        geo(715000 + k, f"Old Record Hospital {'ABCDE'[k]}", f"مستشفى قديم {'ابجده'[k]}", 30.0 + k / 50, 31.25, "S", "HSP", "2012-01-17")
    for k, d in enumerate(district_table().itertuples()):
        geo(720000 + k, d.district, d.district_ar, d.lat + .004, d.lon, "P", "PPLX")
    for k in range(120):
        geo(730000 + k, f"Mosque {k}", "", 30.0, 31.2, "S", "MSQE")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("EG.txt", "\n".join(lines) + "\n")
    readme = "The main 'geoname' table has the following fields :\n---\n" + "\n".join(
        f"{c.replace('_', ' ') if c not in ('modification_date',) else 'modification date'} : text" for c in GEONAMES_COLUMNS) + "\n\nend\n"
    save_snapshot(ctx, "geonames", [("geonames_EG_sample.zip", archive.getvalue(), "invented", len(lines), "INVENTED DATA"),
                                    ("geonames_readme_sample.txt", readme.encode(), "invented", len(readme.splitlines()), "INVENTED DATA")], now)

    def li(name, rest=""):
        return f'<li><a href="/w/index.php?title=x&amp;redlink=1">{name}</a>{rest}<sup>[1]</sup></li>'
    cairo = [li(truth[i][0].replace("Center", "Centre"), f", {truth[i][4]['district']}" if i % 2 else "") for i in range(4, 170, 6)]
    cairo += [li("Lonely Wiki Hospital", ", Zamalek"), li("Lonely Wiki Hospital"), li("Sharm El Sheikh Dialysis Center"),
              "<li>Plain Text Hospital (IVF&amp;ICSI)</li>", li("Group Co.", ' - <a href="#">Marsa Dialysis Center</a>')]
    head = lambda n, t: f'<div class="mw-heading mw-heading{n}"><h{n}>{t}</h{n}><span class="mw-editsection">[edit]</span></div>'  # noqa: E731
    html = ('<html><body><div class="mw-parser-output"><p>INVENTED DATA</p>' + head(2, "Cairo") + "<ul>" + "".join(cairo) + "</ul>"
            + head(2, "Alexandria") + "<ul>" + "".join(li(f"Seaside Hospital {c}") for c in "ABCDEF") + "</ul>"
            + head(2, "Specialized hospitals") + head(3, "Eye Diseases") + "<ul>" + li("Demo Vision Center", ", Giza") + li("Nowhere Eye Center") + "</ul>"
            + head(2, "References") + "<ul><li>Not a hospital</li></ul></div>"
            '<li id="footer-info-lastmod">This page was last edited on 20 November 2026, at 14:05 (UTC).</li></body></html>')
    save_snapshot(ctx, "wikipedia", [("wikipedia_hospitals_sample.html", html.encode(), "invented", html.count("<li"), "INVENTED DATA")], now)


if __name__ == "__main__":
    build()
