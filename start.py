"""Used by START.bat: ask for the email once, get the real data once, open the GUI."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "config.yaml"


def ensure_email():
    text = CONFIG.read_text(encoding="utf-8")
    if "CHANGE_ME@example.com" not in text:
        return
    email = ""
    while not re.fullmatch(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", email):
        email = input("\nType your email, then press Enter: ").strip()
    CONFIG.write_text(text.replace("CHANGE_ME@example.com", email), encoding="utf-8")


def main():
    ensure_email()
    if not (ROOT / "data" / "final" / "facilities.csv").exists():
        print("\nDownloading the real data. This can take several minutes...\n", flush=True)
        if subprocess.call([sys.executable, "-m", "src.pipeline", "--download"], cwd=ROOT):
            print("\n*** It did not finish. Take a screenshot of this window. ***")
            return 1
    print("\nOpening the program. Keep this window open.\n", flush=True)
    return subprocess.call([sys.executable, "-m", "app.app"], cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
