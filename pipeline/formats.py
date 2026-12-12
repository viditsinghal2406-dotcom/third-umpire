"""What differs between formats. Pick one with the FMT environment variable (default: the IPL).

International matches are men's only. ODIs and T20Is are limited to games between full member nations, because
sides further apart in strength would make one batter's record incomparable with another's. Afghanistan is on the
list, but Cricsheet publishes none of its matches, so none reach the site.
"""
import os

FULL_MEMBERS = {"Afghanistan", "Australia", "Bangladesh", "England", "India", "Ireland", "New Zealand",
                "Pakistan", "South Africa", "Sri Lanka", "West Indies", "Zimbabwe"}
INTL_SEASONS = {"cuts": [1999, 2009, 2015, 2020, 2030], "labels": ["2001-09", "2010-15", "2016-20", "2021-26"]}

T20 = {
    "overs": 20, "phases": ["powerplay", "middle", "death"], "phase_edges": [-1, 5, 14, 19],
    "rrr_cuts": [8, 10, 12], "contexts": ["1st innings", "chase <8", "chase 8-10", "chase 10-12", "chase 12+"],
    "death_from": 15, "death_min": 150, "dot_bins": [("0", 0, 0), ("1-2", 1, 2), ("3-5", 3, 5), ("6+", 6, 999)],
    "per_max": 8, "trend_cap": 10,
    # balls a batter has already faced, used to compare like with like
    "bf_edges": [-1, 9, 24, 100000], "bf_labels": ["0-9", "10-24", "25+"],
    # chasing: how far behind is measured as required rate minus current rate
    "chase": {"from_over": 1, "ratio": False, "edges": [-1e9, 0, 2, 4, 1e9], "slip": 2, "easy": 0, "min_need": 0,
              "bands": ["ahead (<0)", "0 to 2", "2 to 4", "4+ behind"]},
    "boundary": 0.02,  # smallest gap worth caring about, in proportion to how often boundaries are hit
}

FORMATS = {
    "ipl": {**T20, "label": "IPL", "zip": "ipl_json.zip", "members_only": False,
            "seasons": {"cuts": [2007, 2012, 2017, 2022, 2030], "labels": ["2008-12", "2013-17", "2018-22", "2023-26"]},
            "cases": [1, 2, 3, 4, 5, 6, 7, 8]},
    "t20i": {**T20, "label": "T20 internationals", "zip": "t20s_male_json.zip", "members_only": True,
             "seasons": INTL_SEASONS, "cases": [1, 2, 3, 4, 5, 6, 8], "matchup_min_expected": 3},
    "odi": {"label": "ODIs", "zip": "odis_male_json.zip", "members_only": True, "seasons": INTL_SEASONS,
            # plain over blocks: fielding restrictions have changed too often to call these powerplays
            "overs": 50, "phases": ["overs 1-10", "overs 11-40", "overs 41-50"], "phase_edges": [-1, 9, 39, 49],
            "rrr_cuts": [5, 6, 8], "contexts": ["1st innings", "chase <5", "chase 5-6", "chase 6-8", "chase 8+"],
            "death_from": 40, "death_min": 300, "cases": [1, 2, 3, 4, 5, 6, 8], "matchup_min_expected": 3,
            # a "long" run of dots is one about as rare as six in a row is in T20
            "dot_bins": [("0", 0, 0), ("1-3", 1, 3), ("4-9", 4, 9), ("10+", 10, 999)], "per_max": 14, "trend_cap": 15,
            "bf_edges": [-1, 9, 29, 100000], "bf_labels": ["0-9", "10-29", "30+"],
            "chase": {"from_over": 10, "ratio": True, "edges": [0, 1, 1.15, 1.3, 1e9], "slip": 1.3, "easy": 1, "min_need": 15,
                      "bands": ["ahead (<1)", "1 to 1.15", "1.15 to 1.3", "1.3+ behind"]},
            "boundary": 0.01},
    # no over limit, so no required rate, death overs or true chase
    "test": {"label": "Tests", "zip": "tests_male_json.zip", "members_only": False, "seasons": INTL_SEASONS,
             "overs": None, "phases": ["overs 1-20", "overs 21-80", "after over 80"], "phase_edges": [-1, 19, 79, 100000],
             "contexts": ["1st innings", "2nd innings", "3rd innings", "4th innings"],
             "dot_bins": [("0", 0, 0), ("1-5", 1, 5), ("6-17", 6, 17), ("18+", 18, 999)], "per_max": 24, "trend_cap": 30,
             "bf_edges": [-1, 9, 29, 79, 100000], "bf_labels": ["0-9", "10-29", "30-79", "80+"],
             "boundary": 0.0075, "cases": [1, 2, 3, 4], "matchup_min_expected": 3},
}

NAME = os.environ.get("FMT", "ipl")
F = FORMATS[NAME]
LIMITED = F["overs"] is not None
