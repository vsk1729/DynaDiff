# DynaDiff

Review changes between two LS-DYNA keyword decks by entity ID. DynaDiff shows before and after values and points to the source file and line on both sides. It runs locally with Python 3.10+ and has no runtime dependencies.

## Try the example

From a checkout, run

```sh
python -m dynadiff examples/baseline.k examples/modified.k
```

The synthetic rail example contains three changes.

| Entity | Field | Baseline | Modified |
| --- | --- | ---: | ---: |
| Node 3 | Z coordinate | 0 | 0.5 |
| Part 10 | Material ID | 30 | 31 |
| Shell section 20 | T1 through T4 | 1.2 | 1.5 |

Exit code **1** is expected here. The examples are comparison fixtures and omit material definitions and solver controls.

## Install and automate

```sh
python -m pip install .
dynadiff old.k new.key --tol 0.001
dynadiff old.k new.key --json --strict > changes.json
```

JSON contains a changes list and skipped keyword counts for each deck. Field values are ordered as `[before, after]`. A missing value is represented by null.

| Exit | Meaning |
| --- | --- |
| 0 | No changes found in supported cards |
| 1 | Differences detected |
| 2 | Input error or skipped keywords in strict mode |

## Interactive report in 0.2.0

```sh
python -m dynadiff examples/rail-a.k examples/rail-b.k --html review.html --strict
```

Open the newly created file in a browser with JavaScript enabled. The report works offline. Filter by entity and status, search by field, ID, value or filename, and page through 50 entities at a time. The report contains model data, including source locations. Treat it with the same care as the input decks. Choose a fresh output name each time to prevent accidental overwrites. Combine with `--json` to save machine-readable results separately.

The synthetic rail comparison should return exit code **1** with four modifications, one removal and one addition.

| Entity | What changed |
| --- | --- |
| MAT24 30 | FAIL increased from 0.25 to 0.28 |
| Curve 80 | Second ordinate increased from 450 to 480 |
| Shell 101 | First two corner thicknesses decreased from 1.2 to 1.1 and 1.15 |
| Weld 501 | SN increased from 4000 to 4200 |
| Weld pairs | 2–6 removed and 3–7 added |

### Comparison rules

- **MAT24** accepts `*MAT_024`, `*MAT_24`, `*MAT_PIECEWISE_LINEAR_PLASTICITY` and their `_TITLE` forms. Matches MID, compares explicit properties, rate parameters, LCSS/LCSR references and inline EPS/ESS slots. Preserve the blank second line if using inline data without rate parameters.
- **Curves** match `*DEFINE_CURVE` and `*DEFINE_CURVE_TITLE` by LCID. Compares header fields and ordered point pairs by index, including curves unrelated to MAT24. Inserting a point can shift subsequent indices. No interpolation, table expansion or evaluation of scaled material response.
- **Shell overrides** match `*ELEMENT_SHELL_THICKNESS` to ordinary shells by EID. Each connectivity record takes one continuation line with up to four corner thicknesses. Adding an override is a modification. Missing values remain distinct from section defaults.
- **Spotwelds** match `*CONSTRAINED_SPOTWELD_ID` by WID on its own line followed by the weld record. Plain `*CONSTRAINED_SPOTWELD` uses an unordered node pair as a string ID. Reversing endpoints changes N1 and N2. Replacing an endpoint on an anonymous weld gives a removal and an addition. Duplicate pairs without IDs are errors. Beam/solid weld inference, filtered-force variants and weld failure simulation are outside this release.

## Supported input

- Matches nodes, four-entry shell connectivity, parts and shell sections by ID. Detects additions, removals and modifications. A renumbered ID appears as a removal and an addition.
- Reads plain `*NODE`, `*ELEMENT_SHELL`, `*PART`, `*SECTION_SHELL` and `*SECTION_SHELL_TITLE`. Use standard short fixed-width cards or comma-separated fields. Supply a nonempty part title, both shell section cards and all four shell node entries.
- Resolves simple `*INCLUDE` paths relative to the including file. Keep files within the top deck directory. Cycles, missing files and duplicate IDs within an entity type are errors.
- Ignores comments, deck titles and entity ordering. Compares part and section titles. The absolute tolerance applies independently to X, Y and Z in deck units. Other fields use exact comparisons. Blank and explicit default values may differ.

**Check coverage before interpreting a result.** Unknown keywords are skipped with a warning. Use `--strict` to fail on partial coverage. Contacts, parameter substitution, transformations and long format are unsupported. No solver defaults or referenced properties are evaluated. Input must be UTF-8. Both decks are held in memory. Start with small components.

## Python API

```python
from dynadiff import compare

report = compare("examples/baseline.k", "examples/modified.k", tol=0.001)
print(report["skipped"])
for change in report["changes"]:
    print(change["kind"], change["id"], change["fields"])
```

## Development

Run `python -m unittest discover -s tests -v`. Use synthetic or redistribution-approved fixtures for contributions.

MIT licensed. See [LICENSE](LICENSE).
