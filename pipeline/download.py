"""Fetch Cricsheet IPL ball-by-ball JSON and the people register into data/raw/."""
import io
import sys
import zipfile
from pathlib import Path

import requests

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
SOURCES = {
    "ipl": "https://cricsheet.org/downloads/ipl_json.zip",
    # T20Is later: "t20i": "https://cricsheet.org/downloads/t20s_json.zip"
}
PEOPLE = "https://cricsheet.org/register/people.csv"


def main(leagues=("ipl",)):
    RAW.mkdir(parents=True, exist_ok=True)
    for name in leagues:
        out = RAW / name
        out.mkdir(exist_ok=True)
        data = requests.get(SOURCES[name], timeout=120).content
        zipfile.ZipFile(io.BytesIO(data)).extractall(out)
        print(name, len(list(out.glob("*.json"))), "files")
    (RAW / "people.csv").write_bytes(requests.get(PEOPLE, timeout=120).content)


if __name__ == "__main__":
    main(sys.argv[1:] or ("ipl",))
