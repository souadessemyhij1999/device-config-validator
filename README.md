# devcheck: a test-driven validator for appliance configuration files

**Souad Essemyhij**, MSc Robotics and Autonomous Systems, Universität zu Lübeck
[LinkedIn](https://www.linkedin.com/in/souad-essemyhi-742a9520b/)

[![ci](https://github.com/souadessemyhij1999/device-config-validator/actions/workflows/ci.yml/badge.svg)](https://github.com/souadessemyhij1999/device-config-validator/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.10%20to%203.13-3776ab)
![tests](https://img.shields.io/badge/tests-307%20passing-0aac23)
![coverage](https://img.shields.io/badge/branch%20coverage-99%25-0aac23)
![mutation score](https://img.shields.io/badge/mutation%20score-96%25-257de0)
![dependencies](https://img.shields.io/badge/runtime%20dependencies-none-666666)
![licence](https://img.shields.io/badge/licence-MIT-666666)

![devcheck in a terminal](assets/demo.gif)

`devcheck` reads the JSON configuration files of home appliances (washing machines, dishwashers, ovens,
fridge-freezers) and tells you, before the file goes anywhere near a device or a test bench:

- what is missing, has the wrong type or sits outside its limits
- which settings are fine on their own but impossible together, like the wool programme with a 1,200 rpm spin
- whether the unit is set up for the wrong mains supply, would trip its fuse, or runs firmware that is too old
  or was withdrawn

Every finding has a stable code, the exact field and line, a plain message and a hint on how to fix it.

I built it test-first, red, green, refactor, and the git history shows it: every feature commit, and all but one
bug fix, is preceded by a commit that only adds failing tests. After the features were done I used two harder checks than coverage,
fault injection and mutation testing, to find what my tests were still missing.

## Why I built this

Configuration files are the quiet way products break. A spin speed typed as `"1200"` instead of `1200`, a
US-market unit set to 230 V, a steam feature switched on with firmware that does not support it: none of these
are code bugs, the file looks reasonable, and the mistake only shows up on the test bench or at a customer.

I wanted to practise test-driven development on something with real edge cases rather than a toy, and a
validator is a good fit because its whole job is boundaries. Is 800 rpm allowed for wool or only 799? Is 220 V
still inside the German supply range? A validator that is wrong at a boundary is worse than none, because people
trust it.

## What it checks

| code | what it means | example from the samples |
|---|---|---|
| E001 to E003 | the file cannot be read: broken JSON (with line and column), not an object, not readable | a trailing comma on line 4 |
| E010, E011 | `device_type` missing or unknown, with a "did you mean" | `"fridge"` → did you mean `fridge_freezer`? |
| E101 | a required field is missing | no `model` |
| E102 | wrong type | `"salt_enabled": "yes"` instead of `true` |
| E103 | wrong format | firmware `v3.2.0` instead of `3.2.0` |
| E201, E202 | below the minimum / above the maximum (limits are inclusive) | a 90 l oven cavity, maximum 80 l |
| E203 | not an allowed value, with a suggestion | `grill_plus` → did you mean `grill`? |
| E301 | incompatible settings (rules in the rule files) | wool at 1,200 rpm, maximum 800 |
| E302 | voltage or frequency does not match the market | a US unit on 230 V / 50 Hz |
| E303 | heater plus base load exceeds voltage × current | 2,400 W heater on 230 V × 10 A |
| E304 | a feature needs newer firmware | steam needs 3.0.0, unit has 2.5.0 |
| E305 | firmware below the supported minimum, or withdrawn | 2.0.1 was recalled for DW-14S |
| W401 | unknown field, usually a typo, with a suggestion | `temprature_c` → did you mean `temperature_c`? |
| W501, W502 | firmware could not be verified (catalog offline, model unknown) | model FF-999 not in the catalog |

`devcheck explain E303` prints the long explanation of any code.

## How it works

```mermaid
flowchart LR
    F[config.json] --> L["load<br/>E001 to E003"]
    L --> D{"device_type<br/>known?"}
    D -- no --> E["E010 / E011<br/>with a suggestion"]
    D -- yes --> R[("rule file<br/>rules/*.json")]
    R --> C1["field checks<br/>E101 to E203, W401"]
    C1 --> C2["cross-field rules<br/>E301"]
    C2 --> C3["system checks<br/>E302 to E305"]
    CAT[("firmware catalog")] -.-> C3
    C3 --> REP["Report<br/>issues with code, path,<br/>message, hint"]
    REP --> O1[terminal]
    REP --> O2[JSON]
    REP --> O3[JUnit XML]
    REP --> O4[GitHub annotations]
    REP --> O5[HTML report]
```

A few decisions shaped the design:

**Rules are data, not code.** Each appliance has one JSON rule file in
[`src/devcheck/rules/`](src/devcheck/rules) with its fields (type, required, limits, unit, allowed values, format)
and its cross-field rules:

```json
{"id": "WM-R01", "when": {"program.name": {"in": ["wool", "delicates"]}},
 "then": {"program.spin_rpm": {"max": 800}, "program.temperature_c": {"max": 40}},
 "message": "wool and delicates are washed at 40 °C or less and spun at 800 rpm or less"}
```

Changing a limit is a reviewable data change, and a meta-test checks every rule file: each rule only refers to
fields that exist, minimums are below maximums, rule ids are unique. Only four checks need code (market supply,
power budget, firmware per feature, firmware catalog), in [`checks/system.py`](src/devcheck/checks/system.py).

**One mistake, one report.** If a spin speed of 2,000 rpm is already "above the maximum of 1,600", it should not
also be "too fast for wool". Rules and system checks only look at values that passed their own field check. This
rule did not exist in my first version; the fault injection run below is what showed me I needed it.

**Never crash on bad input.** A config validator that throws a stack trace on a broken file is useless. Every way
a file can be wrong becomes an issue, including invalid JSON, a missing file and a firmware catalog that cannot be
reached (a warning, the rest is still checked). The only exceptions are for bugs in the rule files themselves,
which should fail loudly.

**Point at the line.** Issues carry a dotted path (`program.spin_rpm`), and a small scanner finds its line in the
original file, so the terminal shows `program.spin_rpm:16` and GitHub annotations land on the right line of a
pull request.

**No runtime dependencies.** Standard library only, Python 3.10 to 3.13, tested on Linux and Windows.

## How I built it: red, green, refactor

```mermaid
flowchart LR
    T["write a test<br/>for the next behaviour"] --> RED(["run: it fails"])
    RED --> G["write the least code<br/>that makes it pass"]
    G --> GREEN(["run: all pass"])
    GREEN --> RF["refactor<br/>tests stay green"]
    RF --> T
    GREEN -. "after the features" .-> FI["fault injection<br/>5,600 configs"]
    GREEN -. "after the features" .-> MU["mutation testing<br/>219 planted bugs"]
    FI -- "new failing test" --> T
    MU -- "new tests" --> T
```

Every feature went through the same loop, and each step is its own commit. `scripts/tdd_history.py` checks out
every commit and runs its tests, which produces this chart from the real history:

![tests per commit](assets/tdd_history.png)

The red bars are tests that existed before the code they test. The one fix without its own red commit is the
golden file moving out of `samples/`, where the test and the move had to land together. Two of my own test
expectations were wrong along
the way, and I kept those corrections in the history rather than hiding them: Python 3.13 reports a trailing
comma at the comma itself (column 8), older versions one column later, so the test now accepts both.

The test suite has 267 unit tests and 40 integration tests. They use the pytest features the brief asks for:

- **fixtures**: `valid_config("oven_fr_steam", **{"mode.name": "fan"})` returns a fresh copy of a sample with
  changes, `tmp_path` for files
- **parametrization**: every limit is tested at the boundary and one step past it, every operator of the rule
  engine has its own case
- **mocking**: the firmware catalog is replaced with `unittest.mock` to simulate an unreachable update server
  and to assert which model was looked up
- **integration**: golden files (every sample must produce exactly its expected codes), and the CLI end to end
  including exit codes, `NO_COLOR` and the installed entry point

## Data and licensing

There is no external dataset. Everything is in this repository and MIT licensed:

- [`samples/`](samples): 22 hand-written configs. `valid/` (6 files) must pass, `invalid/` (15) each break one
  thing on purpose, `warnings/` (1) passes with a warning. The exact codes each must produce are in
  [`tests/golden/expected_issues.json`](tests/golden/expected_issues.json).
- [`src/devcheck/rules/`](src/devcheck/rules): rule files for four appliance types. The limits are realistic
  but invented by me for this project; they are not taken from any manufacturer's documents.
- [`src/devcheck/data/firmware_catalog.json`](src/devcheck/data/firmware_catalog.json): an example firmware
  catalog, also invented.
- [`scripts/fault_injection.py`](scripts/fault_injection.py): generates the 5,600 configs for the evaluation from
  a fixed seed. Its value ranges are written out by hand, not read from the rule files, so the evaluation is not
  the rules checking themselves.

## Install and run

```bash
git clone https://github.com/souadessemyhij1999/device-config-validator.git
cd device-config-validator
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

python -m pytest                   # 307 tests, under a second
python -m pytest --cov             # with branch coverage
```

Using it:

```bash
devcheck validate samples/valid                    # exit code 0: everything passed
devcheck validate samples/invalid                  # exit code 1: something failed
devcheck validate samples --quiet                  # only files with problems
devcheck validate samples --strict                 # warnings fail too
devcheck validate samples -f json -o result.json   # also: junit, github
devcheck report samples -o report.html             # the HTML report below
devcheck rules oven                                # fields, limits and rules for one appliance
devcheck explain E301
devcheck validate my.json --no-catalog             # skip the firmware catalog
devcheck validate my.json --catalog fleet.json     # use another catalog
```

Exit codes: `0` all files passed, `1` at least one failed, `2` usage problem (no files found, unknown code).

From Python:

```python
from devcheck import Validator

report = Validator().validate_file("samples/invalid/dw_typos.json")
for issue in report.sorted_issues():
    print(issue.code, issue.path, issue.message, issue.hint)
```

The evaluation:

```bash
python scripts/fault_injection.py --per-device 100   # 5,600 configs, about 10 s
python scripts/mutation_test.py                      # 219 mutants, about 1 min on 2 cores
python scripts/tdd_history.py                        # replays the git history
python scripts/make_figures.py                       # the charts in assets/
```

## How I evaluated it

Line coverage says which lines ran, not whether anything checked what they did, so I measured three things:

| metric | what it answers |
|---|---|
| **branch coverage** | which code paths the tests execute |
| **mutation score** | of 219 small bugs planted in the code one at a time (`<` to `<=`, `and` to `or`, `True` to `False`, `800` to `801`, `+` to `-`), how many make at least one test fail |
| **fault detection** | in 5,200 generated configs with one known mistake each, how often the right code is reported on the right field |
| **exact reports** | how often that mistake is the *only* thing reported (no duplicate or follow-on noise) |
| **false alarms** | how many of 400 clean generated configs get an error |
| **speed** | time per file, loading and line lookup included |

## Results

| | |
|---|---|
| tests | 307 passing (267 unit, 40 integration), under 0.5 s |
| branch coverage | 99% |
| mutation score | **96.4%** (211 of 219 mutants killed), up from 76.7% |
| fault detection | **100%** of 5,200 injected faults, right code on the right field |
| exact reports | **100%**, up from 94.1% before the fix |
| false alarms | **0** of 400 clean configs |
| speed | 0.09 ms per file (median), 0.24 ms at the 95th percentile; the CLI checks the 22 samples in 0.1 s including Python start-up |

The more interesting numbers are the "up from" ones, because each came from a check that told me something my
tests had not.

**Fault injection found duplicate reports.** In the first run every fault was detected, but only 94% were
reported exactly once. A model code in the wrong format got E103 *and* "model not in catalog". A 2,000 rpm spin
on wool got "above 1,600" *and* "wool needs 800 or less". A water hardness of 80 °dH (above the 50 limit) also
triggered "hard water needs salt". I wrote failing tests for each case, then changed the rules and system checks
to only judge values that passed their own field check:

![fault injection before and after](assets/fault_injection.png)

**The validator also found bugs in my generator.** The first full run flagged 7 of the 400 "clean" generated
configs, all fridge-freezers, with E303. I checked: my generator had given them a 350 W defrost heater on a 2 A
supply at 240 V (480 W available, 500 W needed); an earlier, smaller run had the same problem with 3 A at 120 V. The validator was right and the generator was wrong,
so I fixed the generator. False alarms are 0 with the corrected generator, both before and after the validator
fix.

**Mutation testing showed what 98% coverage did not.** With 98% branch coverage, 51 of 219 mutants still survived.
Most were boundaries nobody checked exactly (is 220 V inside the German range? is firmware equal to the minimum
enough?), hint texts no test read, and the line scanner's handling of escaped quotes. I added 50 tests aimed at
the survivors:

![mutation score per module](assets/mutation_score.png)

The 8 mutants that still survive do not change behaviour that matters, and I left them on purpose:

- 3 change the upper supply voltage in Europe from 240 to 241 V, which the field limit of 240 V already blocks
- 2 change how many "did you mean" candidates are computed (only the first is used)
- 2 move the similarity cut-off of the "did you mean" suggestions, a tuning choice rather than a rule
- 1 changes how the line scanner handles a file truncated right after a backslash

**The visuals found two more bugs.** The screenshot of the HTML report showed it checking
`expected_issues.json` as if it were a config (the golden file lived in `samples/`), and saying "1 errors".
Recording the terminal GIF showed that with colours on, the columns no longer lined up, because the padding
counted the invisible colour codes. Each got a test, then a fix.

## The HTML report

`devcheck report samples -o report.html` writes a single self-contained page (no external fonts or scripts,
light and dark mode) that can be attached to a CI run. [Example](reports/example_report.html):

![HTML report](assets/html_report.png)

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request:

1. ruff and the full test suite with coverage on Python 3.10, 3.11, 3.12 and 3.13 (Linux) and 3.12 (Windows),
   uploading JUnit results and coverage
2. `devcheck validate samples/valid --strict --format github` as a gate: a broken sample would show up as an
   annotation on the line in the pull request
3. an HTML report of all samples as a build artifact and a summary on the run page
4. mutation testing on demand (Run workflow → tick "mutation")

## Limitations and failure cases

- **The rule files are mine.** The limits are plausible, not real product data. The tool is as good as the rule
  files, and a wrong limit in a rule file is not something it can detect.
- **The fault injection measures known kinds of mistakes.** 100% detection means every fault type I thought of is
  caught; real files will contain mistakes I did not think of, and several at once. It also only tells you the
  validator agrees with my generator, which is why the generator is written independently of the rules.
- **Only flat settings.** There are no arrays (for example a list of cooking stages), no units in the values
  (`"230 V"`), and no versioned rule files for different model generations.
- **One mistake, one report has a cost.** If a value is out of range, rules that depend on it stay quiet until it
  is fixed, so fixing one error can reveal another on the next run.
- **"Did you mean" is string similarity.** It suggests `bagel` for `bagle` but cannot know that `max_temp` was
  meant to be `max_temperature_c`.
- **The firmware catalog is a local file.** The interface allows a remote service (and the tests simulate one
  being down), but there is no real network client.

## Next improvements

1. Rule files with versions per model generation, and a `rules lint` command for people editing them
2. Arrays of objects (cooking stages, wash phases) with per-item rules
3. Property-based tests (Hypothesis) to generate configs instead of my hand-written generator
4. A pre-commit hook so broken configs never reach a commit
5. Export the rule files as JSON Schema, so editors can autocomplete and underline mistakes while typing

## Project layout

```
src/devcheck/
  rules/*.json        one rule file per appliance
  data/               example firmware catalog
  checks/             fields.py, crossfield.py, system.py
  reporters/          text, json, junit, github, html
  validator.py        runs the checks and builds a Report
  cli.py              devcheck validate | report | rules | explain
samples/              valid, invalid and warning example configs
tests/unit/           267 tests
tests/integration/    40 tests: golden samples and the CLI
tests/golden/         the codes every sample must produce
scripts/              fault injection, mutation testing, history replay, figures, demo GIF
results/              raw results of the evaluation (CSV and JSON)
assets/               the images in this README
```

## Licence

MIT, see [LICENSE](LICENSE).
