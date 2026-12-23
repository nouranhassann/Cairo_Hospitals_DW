"""Egyptian phone numbers -> one international format (E.164, +20...).

Owner: member 3 (scraping and text lead)
Try it: python -m src.phones "٠٢-٢٥٢٤٠٢٥٠"
"""
import re
import sys

# Arabic-Indic (U+0660..) and Persian (U+06F0..) digits -> 0-9
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

MOBILE = re.compile(r"1[0125]\d{8}")         # +20 1X XXXXXXXX
CAIRO = re.compile(r"2[23]\d{7}")            # +20 2 XXXXXXXX (Cairo, Giza, Qalyubia; starts with 2 or 3)
OTHER_AREA = re.compile(r"(?:13|15|4[05678]|50|55|57|6[245689]|8[24568]|9[23567])\d{7}")
HOTLINE = re.compile(r"1[5-9]\d{3}")         # 5-digit short numbers such as 19xxx
E164 = re.compile(r"^\+20(?:1[0125]\d{8}|2[23]\d{7}|"
                  r"(?:13|15|4[05678]|50|55|57|6[245689]|8[24568]|9[23567])\d{7})$")

SEPARATORS = re.compile(r"[;/,،؛|\n]|\s+(?:or|and|أو|او)\s+|\s[-–]\s", re.IGNORECASE)


def to_national(digits):
    """Strip 0020 / 20 / 0 in front. '+20 (0)2 ...' also ends here as '2...'."""
    for prefix in ("0020", "020", "20"):
        # '020...' is only a country code when a full number follows it
        if digits.startswith(prefix) and len(digits) - len(prefix) >= 9:
            digits = digits[len(prefix):]
            break
    return digits.lstrip("0")


def parse_one(text):
    """One written number -> ('phone', '+20...'), ('hotline', '19xxx') or ('invalid', reason)."""
    digits = re.sub(r"\D", "", text.translate(DIGITS))
    if not digits:
        return "invalid", "no digits"
    if HOTLINE.fullmatch(digits):
        return "hotline", digits
    national = to_national(digits)
    if MOBILE.fullmatch(national) or CAIRO.fullmatch(national) or OTHER_AREA.fullmatch(national):
        return "phone", "+20" + national
    # Eight digits starting with 2 or 3 is a Cairo landline written without the area code
    if len(digits) == 8 and digits[0] in "23":
        return "phone", "+202" + digits
    return "invalid", f"{len(digits)} digits"


def parse_phones(text):
    """A whole cell -> (phones, hotlines, problems). A cell may pack several numbers."""
    phones, hotlines, problems = {}, {}, []
    for part in SEPARATORS.split(str(text)):
        part = part.strip()
        if not part:
            continue
        kind, value = parse_one(part)
        if kind == "invalid":
            # two numbers separated only by a space
            found = [parse_one(m) for m in re.findall(r"0(?:1[0125]\d{8}|2[23]\d{7})(?!\d)",
                                                     re.sub(r"[-().]", "", part.translate(DIGITS)))]
            if found:
                phones.update((v, None) for _, v in found)
            else:
                problems.append(f"{part} ({value})")
        else:
            (phones if kind == "phone" else hotlines)[value] = None
    return list(phones), list(hotlines), problems


if __name__ == "__main__":
    for argument in sys.argv[1:] or ["٠٢-٢٠٠٠٠٠٠١"]:
        print(argument, "->", parse_phones(argument))
