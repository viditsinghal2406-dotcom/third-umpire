"""Build data/styles.csv: one bowling style per bowler, each with a source URL.

Chain: Cricsheet people register (key_cricinfo) -> Wikidata (P2697) -> English Wikipedia article
-> infobox `bowling` text (CC BY-SA). Wikidata P2545 is a fallback. Anything else stays unknown.
Hand-filled rows live in data/styles_manual.csv, each with its own source_url.
"""
import re
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
HEADERS = {"User-Agent": "third-umpire-research/0.1 (open data project)"}
SPARQL = """
SELECT ?id ?article ?styleLabel WHERE {
  VALUES ?id { %s }
  ?p wdt:P2697 ?id .
  OPTIONAL { ?article schema:about ?p ; schema:isPartOf <https://en.wikipedia.org/> . }
  OPTIONAL { ?p wdt:P2545 ?style . }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}"""


def call(method, url, **kw):
    """Polite request: back off and retry when the API says slow down."""
    for wait in (5, 20, 60, 120, 240):
        r = requests.request(method, url, headers={**HEADERS, **kw.pop("headers", {})}, timeout=300, **kw)
        if r.status_code not in (429, 503):
            return r
        time.sleep(int(r.headers.get("Retry-After", wait)))
    r.raise_for_status()


def wikidata_table(cricinfo_ids):
    out = []
    for i in range(0, len(cricinfo_ids), 150):
        values = " ".join(f'"{c}"' for c in cricinfo_ids[i:i + 150])
        r = call("POST", "https://query.wikidata.org/sparql", data={"query": SPARQL % values},
                 headers={"Accept": "application/sparql-results+json"})
        out += [{"cricinfo": b["id"]["value"], "article": b.get("article", {}).get("value", ""),
                 "wd_style": b.get("styleLabel", {}).get("value", "")} for b in r.json()["results"]["bindings"]]
    return pd.DataFrame(out)


def infobox_bowling(titles):
    """title -> raw text of the infobox `bowling` field."""
    out = {}
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        r = call("GET", "https://en.wikipedia.org/w/api.php", params={
            "action": "query", "format": "json", "prop": "revisions", "rvprop": "content", "rvslots": "main",
            "titles": "|".join(chunk), "redirects": 1})
        data = r.json()["query"]
        back = {n["to"]: n["from"] for n in data.get("redirects", [])}
        for page in data["pages"].values():
            text = page.get("revisions", [{}])[0].get("slots", {}).get("main", {}).get("*", "")
            m = re.search(r"\|\s*bowling\s*=\s*(.*)", text)
            if m:
                out[back.get(page["title"], page["title"])] = out[page["title"]] = m.group(1).strip()
        time.sleep(1)
    return out


def classify(text):
    """Map free text to (arm, kind). Returns None when the text does not say."""
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text).lower()
    t = re.sub(r"<[^>]*>|\{\{[^}]*\}\}|&nbsp;|'''?", " ", t)
    arm = "left" if "left" in t else "right" if "right" in t else None
    for pat, kind in [(r"orthodox", "orthodox"), (r"unorthodox|chinaman|wrist", "wrist-left"),
                      (r"leg[ -]?break|leg[ -]?spin|googly", "legbreak"), (r"off[ -]?break|off[ -]?spin", "offbreak"),
                      (r"fast.medium|medium.fast", "medium-fast"), (r"medium|seam", "medium"), (r"fast|pace|quick", "fast")]:
        if re.search(pat, t):
            break
    else:
        return None
    if arm is None and kind in ("legbreak", "offbreak"):
        arm = "right"  # leg break and off break with no arm named are right-arm by convention
    if arm is None:
        return None
    if kind == "wrist-left":
        return "left", "wrist"
    return arm, kind


def style_label(arm, kind):
    return {("left", "orthodox"): "LA orthodox", ("left", "wrist"): "LA wrist",
            ("right", "legbreak"): "legbreak", ("right", "offbreak"): "offbreak",
            ("left", "legbreak"): "LA wrist", ("left", "offbreak"): "LA orthodox"}.get(
        (arm, kind), ("LA " if arm == "left" else "RA ") + {"fast": "fast", "medium-fast": "fast-medium",
                                                          "medium": "medium"}.get(kind, kind))


def main():
    people = pd.read_csv(ROOT / "data/raw/people.csv", dtype=str)
    balls = pd.read_parquet(ROOT / "data/balls.parquet", columns=["bowler_id", "legal"])
    bowlers = balls.groupby("bowler_id").size().rename("balls").reset_index()
    names = pd.read_parquet(ROOT / "data/players.parquet")["name"]
    people = people.rename(columns={"identifier": "bowler_id"})
    ids = people.merge(bowlers, on='bowler_id')[['bowler_id', 'key_cricinfo', 'key_cricinfo_2', 'key_cricinfo_3']].melt(id_vars="bowler_id", value_vars=["key_cricinfo", "key_cricinfo_2", "key_cricinfo_3"],
                      value_name="cricinfo").dropna()[["bowler_id", "cricinfo"]]
    wd = wikidata_table(sorted(ids.cricinfo.unique()))
    wd = wd.assign(has=(wd.article != "") * 2 + (wd.wd_style != "")).sort_values("has", ascending=False).drop_duplicates("cricinfo")
    df = bowlers.merge(ids, on="bowler_id", how="left").merge(wd, on="cricinfo", how="left")
    df["has"] = df["has"].fillna(0)
    df = df.sort_values(["balls", "has"], ascending=False).drop_duplicates("bowler_id")
    titles = [u.rsplit("/", 1)[-1].replace("_", " ") for u in df["article"].dropna() if u]
    from urllib.parse import unquote
    titles = [unquote(t) for t in titles]
    boxes = infobox_bowling(titles)
    rows = []
    for r in df.itertuples():
        title = unquote(r.article.rsplit("/", 1)[-1].replace("_", " ")) if isinstance(r.article, str) and r.article else ""
        raw, src, how = "", "", ""
        if title in boxes and classify(boxes[title]):
            raw, src, how = boxes[title], r.article, "wikipedia infobox"
        elif isinstance(r.wd_style, str) and r.wd_style and classify(r.wd_style):
            raw, src, how = r.wd_style, f"https://www.wikidata.org/wiki/Special:Search?search={r.cricinfo}", "wikidata P2545"
        cls = classify(raw) if raw else None
        rows.append({"bowler_id": r.bowler_id, "name": names.get(r.bowler_id, ""), "balls": r.balls,
                     "style": style_label(*cls) if cls else "unknown", "raw_text": raw, "source": how, "source_url": src})
    out = pd.DataFrame(rows)
    manual = ROOT / "data/styles_manual.csv"
    if manual.exists():
        m = pd.read_csv(manual, dtype=str).set_index("bowler_id")
        for bid, row in m.iterrows():
            out.loc[out.bowler_id == bid, ["style", "raw_text", "source", "source_url"]] = [
                row["style"], row["raw_text"], "manual (cited)", row["source_url"]]
    out.to_csv(ROOT / "data/styles.csv", index=False)
    known = out[out["style"] != "unknown"]
    print("bowlers known", len(known), "of", len(out), "| balls covered %.1f%%" % (100 * known.balls.sum() / out.balls.sum()))


if __name__ == "__main__":
    main()
