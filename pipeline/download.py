"""Fetch Cricsheet ball-by-ball JSON for each format, and the people register, into data/raw/."""
import io
import sys
import zipfile
from pathlib import Path

import requests

import formats

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
BASE = "https://cricsheet.org/downloads/"
PEOPLE = "https://cricsheet.org/register/people.csv"


def main(names=None):
    RAW.mkdir(parents=True, exist_ok=True)
    for name in names or [formats.NAME]:
        out = RAW / name
        out.mkdir(exist_ok=True)
        got = requests.get(BASE + formats.FORMATS[name]["zip"], timeout=600)
        got.raise_for_status()
        zipfile.ZipFile(io.BytesIO(got.content)).extractall(out)
        print(name, len(list(out.glob("*.json"))), "files")
    (RAW / "people.csv").write_bytes(requests.get(PEOPLE, timeout=600).content)


if __name__ == "__main__":
    main(sys.argv[1:])
