"""Build data/styles.csv: one bowling style per bowler, each with a source URL.

Chain: Cricsheet people register (key_cricinfo) -> Wikidata (P2697) -> English Wikipedia article
-> infobox `bowling` text (CC BY-SA). Wikidata P2545 is a fallback. Anything else stays unknown.
Hand-filled rows live in data/styles_manual.csv, each with its own source_url.
"""
import re
import time
from pathlib import Path
from urllib.parse import unquote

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
    """Polite request: back off and retry when the API says slow down or sends something that is not JSON."""
    extra = kw.pop("headers", {})
    as_json = "json" in str(extra.get("Accept", "")) or "api.php" in url
    for wait in (5, 20, 60, 120, 240):
        try:
            r = requests.request(method, url, headers={**HEADERS, **extra}, timeout=300, **kw)
            if r.status_code not in (429, 500, 502, 503, 504):
                if as_json:
                    r.json()
                return r
            time.sleep(int(r.headers.get("Retry-After", wait)))
        except (requests.RequestException, ValueError):
            time.sleep(wait)
    raise RuntimeError("request kept failing: " + url)


def wikidata_table(cricinfo_ids):
    out = []
    for i in range(0, len(cricinfo_ids), 150):
        values = " ".join(f'"{c}"' for c in cricinfo_ids[i:i + 150])
        r = call("POST", "https://query.wikidata.org/sparql", data={"query": SPARQL % values},
                 headers={"Accept": "application/sparql-results+json"})
        out += [{"cricinfo": b["id"]["value"], "article": b.get("article", {}).get("value", ""),
                 "wd_style": b.get("styleLabel", {}).get("value", "")} for b in r.json()["results"]["bindings"]]
    return pd.DataFrame(out)


def infobox_fields(titles):
    """title -> (bowling text, batting text) from the infobox."""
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
            bowl = re.search(r"\|\s*bowling\s*=\s*(.*)", text)
            bat = re.search(r"\|\s*batting\s*=\s*(.*)", text)
            val = (bowl.group(1).strip() if bowl else "", bat.group(1).strip() if bat else "")
            out[back.get(page["title"], page["title"])] = out[page["title"]] = val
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


def hand_label(text):
    t = text.lower()
    return "LHB" if "left" in t else "RHB" if "right" in t else ""


def main():
    people = pd.read_csv(ROOT / "data/raw/people.csv", dtype=str).rename(columns={"identifier": "player_id"})
    # every format parsed so far; only players not already in the tables are looked up
    tables = sorted((ROOT / "data").glob("*/balls.parquet"))
    balls = pd.concat([pd.read_parquet(t, columns=["bowler_id", "batter_id"]) for t in tables])
    bowl_counts = balls.groupby("bowler_id").size().rename("balls")
    names = pd.concat([pd.read_parquet(t.with_name("players.parquet"))["name"] for t in tables])
    names = names[~names.index.duplicated()]
    read = lambda f, key: pd.read_csv(ROOT / "data" / f, dtype=str) if (ROOT / "data" / f).exists() else pd.DataFrame(columns=[key])
    old_bowl, old_bat = read("styles.csv", "bowler_id"), read("batters.csv", "batter_id")
    new_bowlers = set(balls.bowler_id) - set(old_bowl.bowler_id)
    new_batters = set(balls.batter_id) - set(old_bat.batter_id)
    everyone = sorted(new_bowlers | new_batters)
    print("to look up:", len(everyone), flush=True)
    if not everyone:
        return
    ids = (people[people.player_id.isin(everyone)]
           .melt(id_vars="player_id", value_vars=["key_cricinfo", "key_cricinfo_2", "key_cricinfo_3"], value_name="cricinfo")
           .dropna()[["player_id", "cricinfo"]])
    wd = wikidata_table(sorted(ids.cricinfo.unique()))
    wd = wd.assign(has=(wd.article != "") * 2 + (wd.wd_style != "")).sort_values("has", ascending=False).drop_duplicates("cricinfo")
    df = pd.DataFrame({"player_id": everyone}).merge(ids, on="player_id", how="left").merge(wd, on="cricinfo", how="left")
    df["has"] = df["has"].fillna(0)
    df = df.sort_values("has", ascending=False).drop_duplicates("player_id")

    def title_of(a):
        return unquote(a.rsplit("/", 1)[-1].replace("_", " ")) if isinstance(a, str) and a else ""

    boxes = infobox_fields([t for t in map(title_of, df.article) if t])
    bowl_rows, bat_rows = [], []
    for r in df.itertuples():
        title = title_of(r.article)
        bowl_raw, bat_raw = boxes.get(title, ("", ""))
        raw, src, how = "", "", ""
        if classify(bowl_raw):
            raw, src, how = bowl_raw, r.article, "wikipedia infobox"
        elif isinstance(r.wd_style, str) and r.wd_style and classify(r.wd_style):
            raw, src, how = r.wd_style, "https://www.wikidata.org/wiki/Property:P2545 via cricinfo id " + str(r.cricinfo), "wikidata P2545"
        cls = classify(raw) if raw else None
        if r.player_id in new_bowlers:
            bowl_rows.append({"bowler_id": r.player_id, "name": names.get(r.player_id, ""), "balls": bowl_counts[r.player_id],
                              "style": style_label(*cls) if cls else "unknown", "raw_text": raw, "source": how, "source_url": src})
        if r.player_id in new_batters:
            bat_rows.append({"batter_id": r.player_id, "batting_hand": hand_label(bat_raw) or "unknown",
                         "raw_text": bat_raw if hand_label(bat_raw) else "", "source_url": r.article if hand_label(bat_raw) else ""})
    out = pd.concat([old_bowl, pd.DataFrame(bowl_rows)], ignore_index=True)
    out["balls"] = out.bowler_id.map(bowl_counts).fillna(pd.to_numeric(out.balls)).astype(int)
    out = out.sort_values(["balls", "bowler_id"], ascending=[False, True])
    manual = ROOT / "data/styles_manual.csv"
    if manual.exists():
        m = pd.read_csv(manual, dtype=str).set_index("bowler_id")
        for bid, row in m.iterrows():
            out.loc[out.bowler_id == bid, ["style", "raw_text", "source", "source_url"]] = [
                row["style"], row["raw_text"], "manual (cited)", row["source_url"]]
    out.to_csv(ROOT / "data/styles.csv", index=False)
    pd.concat([old_bat, pd.DataFrame(bat_rows)], ignore_index=True).to_csv(ROOT / "data/batters.csv", index=False)
    known = out[out["style"] != "unknown"]
    print("bowlers known", len(known), "of", len(out), "| balls covered %.1f%%" % (100 * known.balls.sum() / out.balls.sum()))
    bats = pd.concat([old_bat, pd.DataFrame(bat_rows)], ignore_index=True)
    print("batters with hand", (bats.batting_hand != "unknown").sum(), "of", len(bats))


if __name__ == "__main__":
    main()
