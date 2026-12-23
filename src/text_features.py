"""Text rules: Arabic normalisation, name keys, specialties and districts.

Owner: member 3 (scraping and text lead)
"""
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

from .common import ROOT, read_csv
from .phones import DIGITS

ARABIC = re.compile("[\u0600-\u06ff]")
DIACRITICS = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u0640]")  # harakat + tatweel
LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ؤ": "و", "ئ": "ي", "ء": "",
                         "ک": "ك", "ی": "ي"})


@lru_cache(maxsize=None)
def normalize(text):
    """Lower-case, no accents or diacritics, one form per Arabic letter, no punctuation."""
    text = DIACRITICS.sub("", str(text)).translate(LETTERS).translate(DIGITS).lower()
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    text = re.sub(r"['’`´]", "", text)              # children's -> childrens
    return " ".join(re.sub(r"[^\w]+|_", " ", text).split())


def split_scripts(name):
    """'مستشفى النيل Nile Hospital' -> (Arabic part, Latin part)."""
    arabic = " ".join(re.findall(r"[\u0600-\u06ff]+(?:[\s\d]+[\u0600-\u06ff]+)*", name))
    latin = " ".join(re.sub(r"[\u0600-\u06ff]+", " ", name).split()).strip(" -–/|()،,")
    return arabic.strip(), latin if re.search("[A-Za-z]", latin) else ""


# ---------------------------------------------------------------- comparing names
# Words that say "this is a health facility" and nothing about which one.
GENERIC = {"hospital", "hospitals", "clinic", "clinics", "center", "centre", "centers", "medical", "the", "of", "for",
           "and", "al", "el", "as", "dr", "doctor", "egypt",
           "مستشفي", "مستشفيات", "عياده", "عيادات", "مركز", "مراكز", "الطبي", "الطبيه", "طبي", "د", "دكتور", "و"}
# Words that DO tell two facilities apart, with one shared code for Arabic and English.
QUALIFIERS = {
    "university": "UNIV", "جامعه": "UNIV", "الجامعي": "UNIV", "جامعي": "UNIV",
    "specialized": "SPEC", "specialised": "SPEC", "التخصصي": "SPEC", "تخصصي": "SPEC",
    "international": "INTL", "الدولي": "INTL", "دولي": "INTL", "general": "GEN", "العام": "GEN", "عام": "GEN",
    "new": "NEW", "الجديد": "NEW", "الجديده": "NEW", "جديد": "NEW", "eye": "EYE", "oyoun": "EYE", "العيون": "EYE",
    "عيون": "EYE", "للعيون": "EYE", "dental": "DENT", "الاسنان": "DENT", "للاسنان": "DENT", "اسنان": "DENT",
    "children": "KIDS", "childrens": "KIDS", "pediatric": "KIDS", "الاطفال": "KIDS", "اطفال": "KIDS",
    "للاطفال": "KIDS", "heart": "HEART", "cardiac": "HEART", "القلب": "HEART", "للقلب": "HEART", "kidney": "KIDN",
    "الكلي": "KIDN", "للكلي": "KIDN", "dialysis": "DIAL", "fever": "FEV", "حميات": "FEV", "الحميات": "FEV",
    "cancer": "ONCO", "oncology": "ONCO", "الاورام": "ONCO", "اورام": "ONCO", "سرطان": "ONCO", "maternity": "MAT",
    "للولاده": "MAT", "الولاده": "MAT", "military": "MIL", "العسكري": "MIL", "insurance": "INS", "التامين": "INS",
    "ivf": "IVF", "psychiatric": "PSY", "النفسيه": "PSY", "chest": "CHEST", "الصدر": "CHEST",
    "cairo": "cairo", "القاهره": "cairo", "nile": "nile", "النيل": "nile", "egyptian": "egyptian", "المصري": "egyptian",
}
QUALIFIER_CODES = {c for c in QUALIFIERS.values() if c.isupper()}
PAIRS = [("sh", "$"), ("ch", "$"), ("kh", "x"), ("gh", "g"), ("th", "t"), ("ph", "f"), ("dh", "d")]
AR_CONSONANTS = str.maketrans({
    "ب": "b", "ت": "t", "ث": "t", "ج": "g", "ح": None, "خ": "x", "د": "d", "ذ": "z", "ر": "r", "ز": "z", "س": "s",
    "ش": "$", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": None, "غ": "g", "ف": "f", "ق": "k", "ك": "k", "ل": "l",
    "م": "m", "ن": "n", "ه": None, "و": None, "ي": None, "ا": None})


def name_tokens(name):
    """Distinctive words of a name; 'El Nozha', 'Al-Nozha' and 'Elnozha' keep only 'nozha'."""
    tokens = [t for t in normalize(name).split() if t not in GENERIC]
    return tokens or normalize(name).split()


def skeleton(token):
    """Consonants only, so 'Salam' and 'السلام' both give 'slm'."""
    if ARABIC.search(token):
        token = re.sub(r"^(?:ال|لل)(?=..)", "", token).translate(AR_CONSONANTS)
    else:
        for latin, one in PAIRS:
            token = token.replace(latin, one)
        token = token.replace("q", "k").replace("c", "k").replace("j", "g").replace("v", "f").replace("p", "b")
        token = re.sub(r"[aeiouywh]", "", token)
    return re.sub(r"(.)\1+", r"\1", token)


@lru_cache(maxsize=None)
def name_key(name):
    """Everything needed to compare a name, computed once."""
    tokens = name_tokens(name)
    words = [QUALIFIERS.get(t) or skeleton(t) for t in tokens]
    return {
        "arabic": bool(ARABIC.search(name)),
        "text": " ".join(sorted(tokens)),
        "latin": " ".join(sorted(w for w in words if w)),
        "qualifiers": frozenset(w for w in words if w in QUALIFIER_CODES),
        "numbers": frozenset(t for t in tokens if t.isdigit()),
    }


def ratio(a, b):
    return 100 * SequenceMatcher(None, a, b, autojunk=False).ratio()


@lru_cache(maxsize=None)
def compare_names(name_a, name_b):
    """Return (score 0-100, method, conflict). conflict = the words say these are different places."""
    a, b = name_key(name_a), name_key(name_b)
    if a["arabic"] == b["arabic"]:
        score, method = ratio(a["text"], b["text"]), "same_script"
    elif min(len(a["latin"]), len(b["latin"])) >= 4:
        score, method = ratio(a["latin"], b["latin"]), "arabic_vs_latin"
    else:
        score, method = 0.0, "too_short"
    conflict = a["qualifiers"] != b["qualifiers"] or a["numbers"] != b["numbers"]
    return round(score, 1), method, conflict


def best_name_match(names_a, names_b):
    """Best score over every spelling of two records (Arabic, English, alternates)."""
    def rank(r):
        return r[0], not r[2], r[1] == "same_script"

    best = (0.0, "none", False)
    for a in names_a:
        for b in names_b:
            result = compare_names(a, b)
            # on equal scores prefer no conflicting words, then a same-alphabet comparison
            if rank(result) > rank(best):
                best = result
    return best


# ---------------------------------------------------------------- specialties
def _keyword_pattern(keyword, arabic):
    word = re.escape(normalize(keyword)).replace(r"\ ", " ")
    # Arabic glues articles and prepositions to the word: العيون، للعيون، والعيون
    prefix = "و?(?:ال|لل|بال|ل)?" if arabic else ""
    word = word.replace(" ", " " + prefix) if arabic else word
    return re.compile(rf"(?<!\w){prefix}{word}(?!\w)")


@lru_cache(maxsize=1)
def vocabulary():
    rows = []
    for row in read_csv(ROOT / "config" / "specialty_vocab.csv").itertuples():
        for keyword in row.keywords_en.split("|"):
            rows.append((keyword, row.specialty_code, _keyword_pattern(keyword, False)))
        for keyword in row.keywords_ar.split("|"):
            rows.append((keyword, row.specialty_code, _keyword_pattern(keyword, True)))
    # longest first, so "أطفال أنابيب" (IVF) is taken before "أطفال" (paediatrics)
    return sorted(rows, key=lambda r: -len(r[0]))


def find_specialties(text, from_tag):
    """Text -> (codes in order, leftover text). from_tag=False means free text such as a name."""
    rest, codes = normalize(str(text).replace("_", " ")), {}
    for keyword, code, pattern in vocabulary():
        if keyword == "general" and not from_tag:
            continue            # "General Hospital" is a hospital type, not a specialty
        if pattern.search(rest):
            codes[code] = None
            rest = pattern.sub(" ", rest)
    return list(codes), " ".join(rest.split())


# ---------------------------------------------------------------- districts
@lru_cache(maxsize=1)
def district_table():
    table = read_csv(ROOT / "config" / "districts.csv")
    table["lat"], table["lon"] = table["lat"].astype(float), table["lon"].astype(float)
    return table


@lru_cache(maxsize=1)
def _district_patterns():
    pairs = [(normalize(alias), row.district) for row in district_table().itertuples()
             for alias in [row.district, row.district_ar, *row.aliases.split("|")]]
    # longest first, so "Shubra El Kheima" wins over "Shubra"
    return [(re.compile(rf"(?<!\w){re.escape(a)}(?!\w)"), d) for a, d in sorted(set(pairs), key=lambda p: (-len(p[0]), p))]


def find_district(text):
    text = normalize(text)
    return next((district for pattern, district in _district_patterns() if pattern.search(text)), "")
