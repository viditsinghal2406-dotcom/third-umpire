# Third Umpire

A hypothesis-testing lab for cricket: the IPL, and men's T20 internationals, ODIs and Tests. It takes things people say about cricket, tests them on ball-by-ball data, and gives a verdict in plain English.

Live: https://viditsinghal2406-dotcom.github.io/third-umpire/

![The case book page](docs/screenshot.png)

## The verdicts

On IPL matches from 2008 to 31 May 2026. The site shows the other formats' verdicts.

| Claim | Verdict | What the numbers say |
|---|---|---|
| "He can't play left-arm spin" | Can't tell | No testable batter-and-style pair shows a dismissal weakness after correction; a few score clearly differently |
| "Batters choke in the nineties" | Some evidence | Scoring is about 10% slower than expected; batters are not clearly out more often |
| "One boundary brings another" | Some evidence | 0.7 percentage points above shuffled order: detectable, too small to matter |
| "Dot balls build pressure" | Can't tell | Odds ratio 1.11 after six or more dots, interval includes 1 |
| "Some bowlers own the death overs" | Strong evidence | Narine, Bumrah and Malinga beat expectation clearly |
| "Some chasers freeze" | Can't tell | No batter is clearly slower than the rest when behind; three are clearly quicker |
| "Scores jumped after the Impact Player rule" | Some evidence | About 16 runs above the old linear trend; about 12 above a curved one, with a range that includes zero |
| "You chase at that ground" | Can't tell | No ground of 13 clears the bar after correction |

## Formats

The site has a format switch: IPL, T20 internationals, ODIs and Tests. Each is analysed entirely on its own, with its own league averages and its own corrections for checking many players. A player's record in one says nothing here about another. The player page puts all four side by side, with no combined verdict.

- **Men's cricket only.**
- **ODIs and T20 internationals** count matches between today's full member nations only. Sides further apart in strength would make records hard to compare. Rain-shortened matches are left out.
- **No Afghanistan.** Cricsheet [does not publish](https://cricsheet.org/withheld-matches) matches involving the Afghanistan men's team or the Afghanistan Premier League, so eleven of the twelve full members appear, and Afghan players show a record only from the IPL or other countries' competitions.
- **Tests** have no over limit, so the death-over, chasing, ground and Impact Player claims do not apply.
- **What changes by format:** phases, what counts as a long run of dot balls (6 in T20, 10 in ODIs, 18 in Tests; each follows fewer than 1 ball in 100), balls-faced bands, how far behind a chase is (a ratio in ODIs, from the eleventh over), and the smallest boundary effect worth caring about.
- **Outside the IPL**, bowling-type expectations also allow for Asian or other conditions and for early or late in a match, and a test needs three expected dismissals, not sixty balls.
- **Direction matters.** For claims 1 to 5 (on getting out, for claim 1) and for every call on a player page, an effect the opposite way to the claim (wickets becoming less likely after dot balls in Tests, say) never counts as evidence for it. Claims 6 to 8 are tested both ways, and the text says which way.
- **Limits:** grounds tests outside the IPL do not separate home advantage or team strength. Dot streaks run across breaks in play, which the data does not record, and wides are skipped rather than ending a streak. Declarations are not treated specially. A bowling style is known for at least 98.9% of deliveries in every format; the rest are left out of bowling-type comparisons. Cricsheet lists matches it does not have, and early seasons are the thinnest.

## Check a player

Search any player from any format. Their page is a table of claims against formats; tap a result to see the numbers behind it. Only some claims can be asked of one person. The counts below are for the IPL.

| Claim | Per player | How often it holds |
|---|---|---|
| Bowling type (left-arm spin and the rest) | Batters | None of 850 batter-and-type pairs on getting out, which is what decides the call. Scoring is shown beside it: 15 pairs clearly slower |
| Boundary after boundary | Batters | 0 of 182 |
| Death overs | Bowlers | 6 of 117 |
| Freezing in a chase | Batters | 0 of 137 |
| Nineties, dot balls | Batters; dot balls for bowlers too | In the IPL nobody has enough balls: the most faced in the nineties is 48, and 60 would be needed. Longer formats have players who do |
| Impact Player, chasing at a ground | No | About the league or a ground, not a person |

Because anyone can be looked up, each test is corrected across every player it was run on. A verdict for one player has a direction: a clear difference the opposite way does not count as support.

## In plain words

Every page carries a column that says what it is doing in everyday language: what the question is, how it was checked, what it says now, and what the unusual words mean. It sits beside the page on wide screens, above it on tablets, and folds to one line on phones.

## Run it

Python 3.11 and Node 22 or later.

```
pip install -r requirements.txt
python pipeline/run.py          # downloads Cricsheet data, rebuilds every format (several hours)
python pipeline/run.py ipl      # or just one: ipl, t20i, odi, test
python -m pytest                # data checks, stats tests, null calibration

cd site
npm ci
npm test
npm run dev                     # or: npm run build && npm run preview
```

`python pipeline/run.py --styles` also rebuilds the bowling-style tables from Wikidata and Wikipedia. It is slow and rate limited, so the CSVs are committed. To screenshot every page, run `npm run preview -- --port 4199` and then `npx playwright install chromium && npm run shots`.

## Data and gaps

- **Ball by ball:** [Cricsheet](https://cricsheet.org), under the [Open Data Commons Attribution License](https://opendatacommons.org/licenses/by/1-0/). 1,243 matches, 295,557 deliveries. Cricsheet lists the matches it is missing on its site.
- **Player IDs:** the Cricsheet people register.
- **Bowling style and batting hand:** Cricsheet has neither. They come from the English Wikipedia cricketer infobox, found through Wikidata, plus three hand-entered rows. Each row in `data/styles.csv` and `data/batters.csv` carries its source. These two files are derived from Wikipedia text and are shared under [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/).
- **Coverage (IPL):** 552 of 576 bowlers have a style (98.9% of deliveries) and 769 of 804 batters have a batting hand. The rest are "unknown" and left out of style comparisons. Wikipedia can be wrong, and a bowler who changed style has only one label.
- **No line, length or shot direction** in the source, so there are no pitch maps or true wagon wheels.
- **Spot checks:** Kohli (9,336 runs) and Rohit Sharma (7,329) match Wikipedia's figures as of 31 May 2026 exactly. Dhoni's balls faced (3,957), Bumrah's wickets (187) and Rashid Khan's (179) match figures seen in search summaries whose pages I did not open, so treat those three as unconfirmed.
- **Venues:** three renamed grounds are merged (Feroz Shah Kotla with Arun Jaitley, Sardar Patel with Narendra Modi, and the two names of the Mohali ground).

## Counting rules

Wides are not legal balls and are not faced by the batter. No-balls are not legal balls, but the batter faces them. Byes and leg-byes are not charged to the bowler. Super overs are excluded. A four flagged as all-run is not a boundary. Match 419155 has a seven-ball over that Cricsheet flags as an umpire's miscount.

## Methods

These describe the IPL; what changes in other formats is listed under Formats.

**Matchups.** For each batter I work out how often an average batter would be out on the same balls (same bowling style, phase and balls already faced, leaving this batter out). Given the batter's total dismissals, the split across styles is then binomial if style makes no difference. An exact test gates the claim. A beta-binomial model, with one strength per style fitted across batters, gives the shrunk figure. Scoring uses the same expectation, with uncertainty based on innings, not balls.

**Nineties.** Each score band counts balls faced while on that score by everyone who got there, so nobody is guaranteed to survive a band. The nineties are compared with what 70-89 predicts for the same phase and innings. Intervals come from resampling innings.

**Boundary clustering.** For consecutive balls faced by one batter in one over, I compare the boundary rate after a boundary and after anything else, then shuffle the order within batter, bowler, innings and phase. Only the gap above the shuffled average counts. Free hits and no-balls are dropped.

**Dot balls.** Logistic regression for a bowler's wicket on the next ball, with over, wickets down, balls the batter has faced, bowling style, innings, both players' records from other matches, and the venue-season scoring level. Errors are clustered by match.

**Death overs.** A linear model predicts the runs each delivery in overs 16-20 should cost from venue, season, over, innings and wickets down. Bowlers with 150 or more death balls are scored on runs above expected per over, with a t-test across their overs.

**Chasing.** Pressure is required rate minus current rate at the start of the over. Each batter's scoring two or more runs an over behind is compared with their scoring when ahead, relative to everyone else in the same phase, wickets and balls-faced situation.

**Impact Player.** Season average scores up to 2022 are fitted with a trend, allowing for seasons played outside India, and projected forward. Straight, curved and flat versions are all shown.

**Toss and venue.** Each ground's chase wins are compared with what the same seasons produced at other grounds. There is a second view using only matches where the chasing side lost the toss.

**Per player.** Bowling type, death overs and chasing reuse the case-file results. The boundary test compares each batter's gap with the gap in their own shuffled order, two-sided around that shuffled average, with Benjamini-Hochberg across batters and a minimum of 300 balls and 20 balls straight after a boundary.

**Many comparisons at once.** Pages that test many players or grounds apply Benjamini-Hochberg at a false discovery rate of 0.10, and widen intervals to match. The explorer checks one slice at a time and says so.

**Calibration.** Every test is run on synthetic data with no real effect, and the suite fails if it claims one much more often than it should. This caught the death-over and scoring tests being over-eager with a normal approximation; both now use t-tests.

## Verdict mapping

| Verdict | Rule |
|---|---|
| Strong evidence | Passes the gate (p < 0.05, or Benjamini-Hochberg when many are tested), and the whole interval is beyond the smallest effect worth caring about |
| Some evidence | Passes the gate, interval excludes zero, but part of it is below that size |
| Looks like a myth | Does not pass, and the top of the range, in the direction of the claim, is below that size |
| Can't tell | Does not pass, and the interval is wider than that |
| Not enough balls to say | Below the minimum sample |

Claims 1 to 5 and every player call have a direction: evidence means support for the claim, and "looks like a myth" covers both no effect and a clear effect the other way. Claims 6 to 8 and the explorer are two-sided.

| Test | Smallest effect worth caring about | Minimum sample |
|---|---|---|
| Matchup dismissals | odds ratio 1.5 | 15 dismissals, 300 balls; 60 balls against the style |
| Matchup scoring | 15% | as above |
| Nineties | 25% (dismissals), 10% (scoring) | 400 balls |
| Boundary clustering | 2 percentage points | 1,000 pairs |
| Dot balls | odds ratio 1.15 | 500 balls |
| Death overs | 0.5 runs an over | 150 balls |
| Chasing | 15% | 60 balls ahead and 60 behind |
| Impact Player | 5 runs an innings, 3 sixes a match | 4 post-rule seasons |
| Venue | 7 percentage points | 30 matches |

Matchup corrections count only pairs with 60 or more balls. In the explorer, ranges are widened by a design effect estimated from innings-to-innings variation. In the explorer the same rule is worded as a comparison ("Clearly different", "About the same"), with a 10% margin and a 60-ball minimum. Where a case file has several measurements, its headline verdict follows the rules in `site/src/pages/cases.ts`.

## What I learned

- A career is a small sample. Once you ask about one batter against one type of bowling, there are too few dismissals to say much.
- Head-to-head dismissal records add nothing detectable beyond how good the two players are in general.
- Where you set the baseline decides the answer. The nineties, the hot hand and the Impact Player rule all look bigger against a careless one.
- A test that has never been run on noise should not be trusted yet.
