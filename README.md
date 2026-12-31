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

## Scope of 0.1.0

- Matches nodes, four-entry shell connectivity, parts and shell sections by ID. Detects additions, removals and modifications. A renumbered ID appears as a removal and an addition.
- Reads plain `*NODE`, `*ELEMENT_SHELL`, `*PART`, `*SECTION_SHELL` and `*SECTION_SHELL_TITLE`. Use standard short fixed-width cards or comma-separated fields. Supply a nonempty part title, both shell section cards and all four shell node entries.
- Resolves simple `*INCLUDE` paths relative to the including file. Keep files within the top deck directory. Cycles, missing files and duplicate IDs within an entity type are errors.
- Ignores comments, deck titles and entity ordering. Compares part and section titles. The absolute tolerance applies independently to X, Y and Z in deck units. Other fields use exact comparisons. Blank and explicit default values may differ.

**Check coverage before interpreting a result.** Unknown keywords are skipped with a warning. Use `--strict` to fail on partial coverage. Material IDs on parts are compared, but material curves, contacts, weld definitions, parameters, transformations, long format and element-specific thickness cards are outside this version. No solver defaults or referenced properties are evaluated. Input must be UTF-8. Both decks are held in memory. Start with small components.

## Python API

```python
from dynadiff import compare

report = compare("examples/baseline.k", "examples/modified.k", tol=0.001)
print(report["skipped"])
for change in report["changes"]:
    print(change["kind"], change["id"], change["fields"])
```

## Development

Run `python -m unittest discover -s tests -v`. Use synthetic or redistribution-approved fixtures for contributions. Suggested next additions are element-specific thickness and MAT24 curve comparisons.

MIT licensed. See [LICENSE](LICENSE).
