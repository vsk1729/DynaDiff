# DynaDiff

Review LS-DYNA crash deck changes from the command line, Python or a self-contained HTML report. Compare a baseline with a design revision before you submit the next solver job. DynaDiff runs locally on Python 3.10+ with no runtime dependencies.

## Quick start

From a checkout on Windows, Linux or macOS, run

```sh
python -m pip install .
dynadiff examples/crash/base.k examples/crash/revised.k --coverage --html review.html
```

Open `review.html` in a browser. The synthetic example returns **exit 1**, with 11 changed entities or blocks. Filter by **Contacts and walls** to review the interface and barrier. Expand **Comparison coverage and include tree** to inspect how each deck was read.

| Review question | Example result |
| --- | --- |
| Did mass scaling change? | DT2MS changed from −1e−6 to −2e−6 |
| Did the contact settings change? | Contact 50 changed FS from 0.18 to 0.22 and SOFT from 1 to 2 |
| Which nodes changed in the sensor set? | Set 40 lost node 3 and gained node 4 |
| Did restraint or damage inputs change? | Belt 501 changed SLEN from 25 to 26 and GISSMO 30 changed ECRIT from 0.21 to 0.23 |

The fixtures are deliberately incomplete comparison inputs. Values are illustrative, in deck units, and carry no recommendation for a physical crash simulation.

## Interactive 3D failure localization in v0.37.0

Use **Locate in 3D** on an investigation finding to isolate and fit its traced candidate element or part. **Show context** restores the surrounding preview. **Back to investigation** returns to the findings. Each jump clears part filters and clipping planes. Switch the geometry version to Baseline or Overlay to leave solver colouring.

Try the synthetic 78-element rail from a checkout. Choose a fresh directory and report name.

```sh
python examples/localization_demo.py rail
dynadiff rail/base/model.k rail/revised/model.k --investigate rail/base rail/revised --hg-limit 5 --html rail.html
```

Choose **Colour by** to review each mode separately. The same element can have several observations.

| Mode | Display |
| --- | --- |
| Negative volume | Red candidate elements. The demo opens here with solid 101 marked. |
| Timestep limiters | Amber elements from recognized timestep tables and controller messages. |
| Part hourglass energy | Teal to red by absolute peak MATSUM hourglass energy, in run units. |
| Part hourglass ratio | Teal to red by peak absolute hourglass energy divided by peak absolute internal energy, in percent. Available when at least one mapped ratio is positive. |
| Other solver messages | Cyan for other observations with traced candidate mesh references. |

The colours use the initial candidate geometry. They do not reconstruct deformation or the time of failure. Hourglass values apply to whole parts. Each scale runs from zero to the largest mapped value in the retained preview. Grey means no mapped value for this mode. A ring marks the projected mean corner position of a reported element, even through surrounding faces. Select a ring to isolate it. The overview displays up to 150 rings and five non-overlapping labels.

Only retained investigation findings can be mapped. The preview reserves space for explicitly referenced elements in rank order, then representatives of traced parts and other elements of those parts, before ordinary edits and context. Coverage counts compare displayed elements with matching candidate elements of supported types. If a link is unavailable, check the trace, missing node coordinates, `--investigation-limit` and `--preview-limit`. Raise the limits if appropriate. Reports created with `--no-3d` retain the evidence without location controls.

## Solver investigation in v0.36.0

Provide the two decks first, followed by their corresponding run directories in the same order. From a checkout run

```sh
dynadiff examples/investigation/base/model.k examples/investigation/revised/model.k --investigate examples/investigation/base examples/investigation/revised --hg-limit 5 --html investigation.html
```

In this synthetic example, the negative-volume message identifies solid 101. Its minimum initial scaled Jacobian changes from +1 to −1. Inspect node 7 and material 30 in the linked edits. The timestep table lists the same element at 2e−7 versus 8e−7 in the baseline. Part 20 reaches 9 units of hourglass energy at time 10 compared with 1 in the baseline, then drops to 2. The part links to an edited shell section. Select a lead to inspect candidate references, exact file locations and field changes. These associations guide investigation. They cannot establish the physical cause of a failure.

| Evidence | Scope |
| --- | --- |
| Solver messages | Direct ASCII d3hsp, messag and mesNNNN files. Recognized negative-volume messages, errors, warnings, error stops and timestep records. Repeated messages are grouped. Candidate-only means the matching record was absent from available baseline logs. |
| Mesh and properties | Explicit candidate solid, shell and beam references, changed connected nodes, part, section and material. Supported solid shapes use the existing initial geometry screen. A conflicting reported PID suppresses the element trace. Verify run identity and any renumbering. |
| MATSUM | Treat numeric IDs as PIDs. Confirm the mapping for your output. Rank nonzero complete histories by absolute peak hourglass energy. Interpolate the baseline at that time only within its coverage. The optional limit is 100 × peak absolute hourglass energy / peak absolute internal energy, with separate peak times. Missing or zero denominators leave the ratio unavailable. |

Errors, negative volumes and abnormal termination appear first. Parts above the configured limit follow, then timestep entries ordered by smallest reported value, other hourglass contributors and warnings. Within the first group candidate-only observations precede repeated ones and termination markers. The default has no hourglass threshold. The demo value of 5 is illustrative. Smaller reported timesteps do not establish which element controlled every cycle.

Use `--investigation-limit 100` to retain the first 100 leads (default), or 0 for all. The HTML list displays up to 250 matches per filter. Use `--json` for structured evidence. The comparison returns 1 for changed deck or recognized run data. Use `--gates` separately for acceptance decisions. Missing coverage and unsupported layouts can hide events. No solver or deformed-state database is read beyond the supported text files.

## Crash simulation acceptance gates in v0.35.0

Review one or more run directories against an explicit project configuration. This standalone mode uses ASCII GLSTAT and solver logs. The example limits in [limits.json](examples/gates/limits.json) are invented for software tests. Choose limits and required channels for your own load case before using them in a decision.

```sh
dynadiff --gates examples/gates/reference examples/gates/revision examples/gates/aborted --gate-config examples/gates/limits.json --html gates.html --json
```

The synthetic reference passes. The revision raises warnings. The aborted run fails because it stops at time 40, has an error termination and exceeds several limits. This command therefore writes the dashboard and JSON, then exits 1. Select any result to see the measured value, time or log location. Filter by run name or worst status.

| Configuration key | Measurement |
| --- | --- |
| `minimum_end_time` | Minimum required last GLSTAT time in run units. A single number. |
| `energy_ratio_error_pct` | Largest absolute deviation of the reported energy ratio from 1, multiplied by 100. |
| `energy_residual_pct` | Largest absolute difference between the change in total energy and the change in external work since the first sample, as a percentage of absolute first total energy. |
| `hourglass_pct` | 100 × peak absolute hourglass energy divided by peak absolute internal energy. Peaks may occur at different times. |
| `added_mass_pct` | Largest absolute reported percentage increase, in percentage points. |
| `added_mass` | Largest absolute added mass in input units. No conversion between mass and percentage. |
| `warnings` | Number of recognized warning headers across all logs. Repeated messages across ranks count separately. |

Except for minimum time, each key takes an object such as `{"warn": 2, "fail": 5}`. Measurements **above** the fail limit fail, otherwise those above the warning limit warn. Equality stays in the less severe band. Use finite, nonnegative limits with warn ≤ fail. Include only the checks you require. The configuration must contain at least one check. Unknown or duplicated keys are rejected.

Termination is mandatory. Include a recognized normal marker in at least one direct `d3hsp`, `messag` or `mesNNNN` file. Any recognized error, fatal header or abnormal termination overrides a normal marker. Use a clean directory per run. Requested GLSTAT checks require at least two time samples and complete channels. Missing evidence, invalid histories and zero denominators fail their checks. A normal marker alone cannot establish that the intended simulation time was reached. Set `minimum_end_time` accordingly. A pass covers the selected measurements and recognized text formats only.

### Continuous integration

The worst check determines run and batch status. Exit 0 allows PASS and WARN, exit 1 blocks FAIL, and exit 2 indicates invalid configuration, arguments or output errors. Use `--fail-on-warn` to block WARN while preserving its label. The JSON field `gates.blocked` reflects that decision. Use a new HTML path for each invocation.

Example GitHub Actions step after installing DynaDiff and staging the run directory and limits file

```yaml
- name: Check crash run
  run: dynadiff --gates run --gate-config limits.json --fail-on-warn --html acceptance.html --json > acceptance.json
```

## Multi-run crash comparison in v0.34.0

Compare one baseline with two or more ASCII history runs. From a checkout, create a new directory of synthetic NODOUT and SECFORC histories and generate the ranking.

```sh
python examples/variant_demo.py runs
dynadiff --variants runs/baseline runs/balanced runs/softer runs/stiffer runs/repeat runs/partial --goal "NODOUT 101/X/peak=lower" --goal "SECFORC 71/X/peak=lower" --goal-tolerance 2 --time-unit ms --accel-unit m/s2 --html variants.html --csv variants.csv
```

The example treats lower peak magnitudes as desirable for two illustrative goals. The softer variant reduces peak acceleration by 23.3% but increases section force by 12%. Select its force cell to see both values, the comparison window, lag, correlation and corridor coverage. The partial run ends before the baseline peak and stays unranked.

| Choice | Interpretation |
| --- | --- |
| No goals | Rank by lowest mean NRMSE across X, Y and Z components with nonzero baseline peaks. Resultants are excluded from the mean. A new signal on a zero baseline prevents a similarity-only rank. Closeness describes repeatability, not safety. |
| Repeat `--goal "SOURCE/AXIS/METRIC=lower"` or use `=higher` | Rank by fewest regressions, then most improvements, then lowest mean NRMSE. Equal scores share a rank. Other KPIs remain descriptive. Use exact source names such as `RCFORC 50 side A`. |
| `--goal-tolerance 2` | Treat changes up to 2% of the absolute baseline as neutral. Default 0. A zero baseline has zero tolerance and undefined percentage change. Signed change is candidate minus baseline. |
| Metrics | `peak` is absolute magnitude. `time` is the first absolute peak time, unavailable for zero peaks. `impulse` and `delta_v` are signed component integrals for forces and accelerations respectively. Use X, Y, Z or Resultant for peak and time. |
| Outputs | `--csv` writes one row per variant and baseline KPI. `--json` includes definitions, scores and coverage. `--html` offers a searchable heatmap with up to 250 matching rows visible at once. Choose new output paths. |

Supply distinct folders or individual history files with matching IDs, axes, units and time origins. Each baseline source sets its own full time window. Longer runs are clipped by interpolation. Missing, incomplete or shorter histories prevent ranking and retain available comparisons. Extra candidate sources are listed separately. Case numbers in CSV follow input order. The baseline must be complete. No automatic time shift is applied. This mode accepts `--cfc`, `--time-unit`, `--accel-unit`, `--corridor` and `--max-lag` as described below. Force units are unchanged. Without acceleration conversion, velocity change stays in acceleration × input time. Exit 1 indicates changed history data, independent of the chosen goals.

## Signal similarity in v0.33.0

Compare acceleration and force histories with a known reference. From a checkout, create a fresh synthetic example directory and open the resulting HTML report.

```sh
python examples/pulse_demo.py signals
dynadiff --histories signals/base signals/revised --similarity --cfc 60 --time-unit ms --accel-unit m/s2 --corridor 10 --max-lag 8 --html similarity.html
dynadiff --histories examples/histories/base examples/histories/revised --similarity --json
```

In the first example, select **NODOUT 101 → X**. The candidate pulse arrives 4 ms later and has 20% greater amplitude. After accounting for lag the correlation rounds to 1.0, while the original comparison has about 19% normalized error and spends about 59.5% of its time in the corridor. Rank channels by error, corridor coverage, zero-lag correlation or absolute lag. Select a source in the ranking to inspect its overlay or difference.

| Metric | Definition |
| --- | --- |
| Correlation and lag | Pearson correlation at zero lag and the highest signed Pearson correlation across integer grid shifts, centered separately on each overlap. Positive lag means the candidate trails. The smallest absolute lag wins ties within 1e−12, then the negative lag. |
| RMSE and NRMSE | Integrate squared error exactly for piecewise linear histories over the shared interval, divide by duration and take the square root. Divide RMSE by the baseline absolute peak for NRMSE. JSON stores a ratio and HTML displays a percentage. |
| Corridor | Green band around the baseline. Half-width is `--corridor` percent of its absolute peak (default 10, range 0–100). Coverage is the percentage of shared time inside the closed band, including interpolated crossings. |
| Peak errors | Candidate absolute peak minus baseline absolute peak, and candidate peak time minus baseline peak time. The first absolute maximum wins ties. |

Only correlation uses a uniform grid. It has as many points as the less densely sampled run supplies within the overlap, capped at 1001. The default lag search spans ±10% of the shared duration. Set `--max-lag` in input time units, capped at 25% and rounded down to whole steps. The report shows the effective limit and resolution. At least three points are required per correlation. Sparse sampling, narrow spikes or repeated patterns can make lag estimates unreliable.

Scores use the histories after any requested filtering and reference alignment. The best lag never shifts other metrics. Flat signals have undefined correlation. A zero baseline peak leaves NRMSE undefined and collapses the corridor to zero width. Incomplete or non-overlapping channels receive no scores. All comparable channels retain scores even when `--history-limit` omits plots. These descriptive metrics set no pass/fail limits and do not implement a standardized injury or correlation rating. Exit status continues to reflect changes in the original samples.

## Crash pulse filtering and alignment in v0.32.0

Run this synthetic example from the repository root. Choose a new folder name for each run.

```sh
python examples/pulse_demo.py pulses
dynadiff --histories pulses/base pulses/revised --cfc 60 --time-unit ms --accel-unit m/s2 --pulse-threshold 5 --align-node 101 --html filtered.html
```

Switch **Compare runs** to the raw versus filtered view for either run. The chart difference then means filtered minus raw. The summary table always compares candidate against baseline. The demo has X velocity changes of approximately −0.60 and −0.72 m/s.

| Option | Effect |
| --- | --- |
| `--cfc 60` | Choose 60, 180, 600 or 1000. Filter complete NODOUT components independently and recompute resultant magnitude. Forces stay raw. Requires `--time-unit s`, `ms` or `us`. |
| `--pulse-threshold 5` | Use a positive threshold in input acceleration units. Duration spans the first rising to last falling crossing of the sampled resultant over each full record, including intervening gaps below threshold. Starts and ends must be below threshold. |
| `--align-node 101` | Subtract the specified node’s first rising threshold time from every history in its run. Crossings use linear interpolation after optional filtering. Original times appear in the report. An incomplete reference or missing onset stops alignment. |
| `--accel-unit m/s2` | With a time unit, convert signed component velocity changes to m/s. Also accepts `mm/s2`, `mm/ms2` and `g` (9.80665 m/s²). Without an acceleration unit the integral stays in acceleration × input time. |

Any pulse option enables trapezoidal integration of acceleration components over the shared time range. No baseline or gravity correction is applied. Force impulse stays in input units. Change status always compares original samples. Inspect pre-impact noise and threshold crossings before interpreting alignment. A change in amplitude alone can shift the crossing. Only the history panel shifts time, leaving GLSTAT, MATSUM and diagnostic timestamps intact.

The CFC implementation uses a second-order Butterworth low-pass section forward and backward with a prewarped single-pass cutoff of 2.0775 × CFC Hz. It uses odd reflection for 10 ms rounded up to samples and steady endpoint initialization. DynaDiff requires at least 10 ms of samples, spacing within 0.1% of the mean and a sampling rate of at least 10 × CFC. Inspect edge effects and verify your processing requirements independently. These are engineering review tools without certification to a test standard.

## Crash pulse and force comparison in v0.31.0

```sh
dynadiff --histories examples/histories/base examples/histories/revised --html pulses.html
dynadiff --histories run_A/rcforc run_B/rcforc --json
dynadiff base.k revised.k --histories run_A run_B --results run_A run_B --html review.html
```

Open the report and select **RCFORC 50 side A** and **X**. The synthetic triangular force rises from a peak of 100 to 120. Both triangles have a base of 32 time units, so the signed impulse increases from 1600 to 1920. Side B has the opposite sign. Switch to the difference plot to inspect the largest pointwise change, which can differ from the difference between peaks.

| Direct ASCII file | Supported records |
| --- | --- |
| nodout | Node ID and translational X/Y/Z acceleration in `at time` blocks with a `nodal point` header and x-accl, y-accl and z-accl labels |
| rcforc | Contact ID with labeled time, x, y and z on one line. Slave/SURFA maps to A and master/SURFB to B. |
| secforc | Section header with section# followed by rows of ID, time, X, Y, Z and total force. Moment and centroid continuations are excluded. |

Use the same units, time origin, coordinate system and ID meanings in both runs. DynaDiff computes the resultant from each XYZ sample before linear interpolation. Each peak retains its sign and uses the earliest maximum absolute value on the shared interval. Time of peak is the run timestamp. Deltas are candidate minus baseline. Signed force impulse uses trapezoids with interpolated endpoints over a positive shared duration. No impulse is reported for acceleration or resultant magnitude.

File names ignore case. Individual paths can include a suffix such as .txt. A changed grid counts as a change. Missing IDs and incomplete histories are flagged against each file’s observed time grid. No interpolation is performed across a detected gap. Split restarts before comparison. Binary input is unsupported. Histories stay raw at their original times unless pulse options are selected. These readers are tested against synthetic layouts only.

`--history-limit 50` retains plots for the first 50 sources in file-type, ID and side order. All summaries remain in JSON and the CLI. Use 0 for all plots. The limit controls report size, not input memory.

## GLSTAT and MATSUM result comparison in v0.30.0

Compare two ASCII result folders, two individual histories of the same kind, or include results alongside deck and solver diagnostics.

```sh
dynadiff --results examples/results/base examples/results/revised --html energy.html
dynadiff --results run_A/glstat run_B/glstat --json
dynadiff base.k revised.k --results run_A run_B --diagnostics run_A run_B --html review.html
```

In the original synthetic example, the runs use different sampling intervals. At time 100 the global internal energy increases from 830 to 860. The three part contributions change by +100, −55 and −15. Select **Rail extension** to inspect part 10, change the plot to **Candidate − baseline**, and use the slider to read the signed difference over time. The numerical values are invented and have no assigned physical units.

| Review | Interpretation |
| --- | --- |
| GLSTAT | Compare kinetic, internal, hourglass and total energies, external work, reported energy ratio, added mass and other supported labels. Each channel shows its last shared time and signed candidate minus baseline delta. |
| Energy balance | The derived residual is the change in total energy minus the change in external work since each history's first sample. It requires complete total-energy and external-work histories. The reported energy ratio is read separately. Verify common start conditions and solver energy settings. |
| MATSUM | Match numeric output IDs and display legend names when available. Rank parts by absolute delta. Internal energy change is the end value minus the start value over the shared MATSUM window. It is a proxy for energy absorption and can include recoverable energy. The other rankings compare values at the shared end time. |
| Time alignment | Use linear interpolation at the union of time samples within the overlap. No extrapolation. The peak is the largest absolute difference with its original sign. A single shared instant supports an endpoint comparison only. Missing or incomplete channels are unavailable, never filled with zero. |

Use consistent units and time origins. Folder discovery reads only direct files named `glstat` and `matsum`, ignoring case. Either file can be used alone. Individual file names may include an extension. The reader accepts labeled text, common MATSUM fields such as `inten`, `kinen`, `hgeng` and `+mass`, and E, D and implicit Fortran exponents. Split duplicate or decreasing restart times before comparison. Binary output, custom layouts and automatic ID remapping are outside this reader. Verify ID meaning, coverage and run completion before interpreting changes. No acceptance thresholds are imposed.

Use `from dynadiff_results import compare_results` and `compare_results("run_A", "run_B", limit=50)`. The CLI JSON includes this dictionary under `results`. The default exports curves for the first 50 IDs ranked by internal energy change and keeps summaries for all parts. Use `--result-limit 0` for every curve. Search narrows the table, which displays up to 150 matches. Processing holds parsed histories in memory even with a plot limit. Exit 1 includes changes to supported values, IDs or sampling grids. Exit 0 means no recognized differences. Exit 2 covers usage and input errors.

Format references include the [LS-DYNA keyword manual](https://lsdyna.ansys.com/wp-content/uploads/2025/02/LS-DYNA_Manual_Volume_I_R12.pdf) and [CrashMetrics ASCII field documentation](https://vsk1729.github.io/crashmetrics/reference/lsdyna/). The reader is dependency-free and the bundled fixtures were generated from scratch.

## Solver diagnostic comparison in v0.29.0

Compare two run folders without loading a model, or attach the same panel to a deck review.

```sh
dynadiff --diagnostics examples/diagnostics/base examples/diagnostics/revised --html solver.html
dynadiff --diagnostics run_A/messag run_B/messag --json
dynadiff base.k revised.k --diagnostics run_A run_B --html review.html
```

In the original synthetic example, filter for **new** and open the candidate source reference for error 93001. The invented log reports a negative volume in solid 510. The count of initial penetrations rises from 2 to 5 and the smallest sampled cycle DT falls from 7.8e−7 to 3.7e−7. The candidate stops in error. A missing warning is therefore marked **not seen**.

- Supply a text file on each side or folders with `d3hsp`, `messag` and/or `mes0000`-style rank files. Folder discovery is nonrecursive and skips symlinks. Compare matching output types in the same units. Each family is grouped independently. Rank files are pooled and repeated occurrences count, so counts are not unique physical defects.
- Recognized records include warning, error and fatal headers, optional numeric and subsystem codes, short continuation blocks, explicit initial penetration counts and depths, contact-node moves, sampled cycle DT, labeled timestep minima and common four-column smallest-timestep tables. Scanning accepts E and D exponents. Table rows use element kind, EID and PID. The minimum observed cycle DT depends on output frequency.
- Groups use family, category, severity, code and normalized text or metric identity. Entity numbers are retained. Changed wording can split a group. Numeric rows compare maximum absolute penetration values or minimum timestep values. Other rows compare occurrences. Candidate minus baseline is the signed metric change. A lower DT can deserve review even if no warning was issued.
- A missing group is **resolved** only with a normal candidate marker and no detected shortening. Otherwise it is **not seen**. Missing families, changed rank coverage, decoding replacements and unrecognized files can make groups **unassessed**. Review warnings and original logs before drawing conclusions. An error marker takes priority across files. This parser does not certify completion, interpret every version or language, or correlate log IDs to renumbered decks.
- The CLI returns 1 for recognized changes including termination differences, 0 for no recognized changes and 2 for usage or input errors. Exit 0 alone does not establish solver success. A combined comparison also retains the deck exit rules. Use `--diagnostic-limit 0` for all groups. The default keeps 1,000 prioritized records with full counts. Input is read line by line and memory grows with distinct groups. Reports contain short log excerpts and file names. Review them before sharing.

Python callers can use `from dynadiff_diagnostics import compare_diagnostics` and `compare_diagnostics("run_A", "run_B", limit=1000)`. The CLI JSON places that dictionary under `diagnostics`. For background on timestep output see the [Ansys explicit model breakdown guide](https://lsdyna.ansys.com/wp-content/uploads/2025/11/220616_Webinar_Explicit_Model_Breakdown_LS-DYNA.pdf).

## Contact-aware shell penetration review in v0.28.0

```sh
dynadiff examples/contact-penetration/base.k examples/contact-penetration/revised.k --contact-penetration --strict --html interfaces.html
```

Open **Contact-aware shell conflicts** and search for CID 51. This original MIT fixture keeps the mesh fixed. Both revisions have three conflicts, but the set of affected shells changes. The ordinary diff reports three changes and returns exit 1.

| EID pair | Result | What changed |
| --- | --- | --- |
| 102 / 202 | New | The gap stays 1.5 while the required spacing increases from 1.0 to 1.6. |
| 100 / 200 | Worsened | The deficit increases from 0.4 to 1.0. |
| 104 / 204 | Entered scope | Shell 204 joins set 80. |
| 101 / 201 | Left scope | Shell 201 leaves set 80. |
| 103 / 203 | Left scope | Exclusion 90 removes this interaction from CID 51. The crossing is still present. |

Add `--penetration` to keep a separate all-geometry screen. Add `--contacts` for the existing declaration review. Use `--json` or `compare(a, b, contact_penetration=True)["contact_penetration"]` to inspect interface coverage and pair evidence. Click an EID to locate the shell in the corresponding 3D preview.

### Scope and assumptions

- The supported families are plain AUTOMATIC_SINGLE_SURFACE and AUTOMATIC_SURFACE_TO_SURFACE, including their ID forms. Results are keyed by family, CID and unordered shell EID pair. A pair can appear on several interfaces. Anonymous cards use occurrence order. Reordering or renumbering can change correspondence.
- Side types 0, 1, 2 and 3 use complete segment corner membership, shell lists, part lists and individual PIDs. Segment winding is ignored. Single-surface type 5 and zero ID with type 0 select all supported shells. Type 6 removes members of the specified part set. By default only distinct PIDs are checked. Add `--penetration-self` to include pairs within a PID. Shared-node pairs are always omitted.
- For SOFT=2, CONTACT_EXCLUDE_INTERACTION accepts repeated segment, shell or part set rows. A positive CID limits the rule to that interface. A missing or zero CID applies to all supported SOFT=2 interfaces. Surface-to-surface rules respect side order. Single-surface rules check both directions. One supplied set restricts its side, two require both matches. The excluded count covers nearby candidate pairs only.
- Physical thickness uses the uniform centered shell rule below. SFSAT/SFSBT scale it unless PART_CONTACT SFT is provided. With SSTHK zero or omitted, single-surface scaled thickness is capped at 40% of the shortest shell edge. Positive SAST/SBST replace that estimate and positive PART_CONTACT OPTT takes precedence. Single-surface shells use A settings. For overlapping sides the larger complete thickness sum wins. `--clearance N` replaces the thickness-based minimum with a fixed gap while keeping membership checks. Missing thickness still permits intersection checks.
- Read the coverage summaries before interpreting zero findings. Unsupported families, unresolved sets, duplicate IDs, box restrictions, nonzero birth/death fields and unsupported thickness settings can leave interfaces unassessed. Global TH/TH_SF, DEFINE_CONTACT_EXCLUSION, solver-specific exceptions, initialization adjustments, beam and solid surfaces are outside this screen. Use the solver's own diagnostics for confirmation.
- `--penetration-limit` bounds retained findings per report, with 1,000 by default and zero for all. The full search runs separately for each supported interface. Large or overlapping contact definitions can be expensive.

Implementation references for contact options include the [LS-DYNA R16 keyword manual](https://lsdyna.ansys.com/wp-content/uploads/2025/04/LS-DYNA_Manual_Vol_I_R16.pdf) and [contact thickness guidance](https://www.dynasupport.com/howtos/contact/contact-thickness). The examples use invented inputs and the project's own geometry.

## Initial penetration and intersection review in v0.27.0

```sh
dynadiff examples/penetration/base.k examples/penetration/revised.k --penetration --strict --html conflicts.html
```

Open **Initial shell conflicts**. Filter by **new** and **Intersections and touches** to inspect the crossing between EIDs 103 and 203. Click either EID in either revision to locate it in the available 3D preview. Filter by PID or EID using the exact number. The original MIT fixture has three baseline conflicts and four candidate conflicts. Two are new, one worsens, one persists and one resolves. The ordinary diff returns exit 1.

| Option | Use |
| --- | --- |
| `--penetration` | Compare supported shell pairs on different PIDs using half the sum of the two uniform thicknesses as the minimum midsurface gap. |
| `--clearance 0.5` | Replace the thickness rule with an absolute minimum spacing of 0.5 in common deck units. Use zero to check intersections and touching only. |
| `--penetration-self` | Include same-PID pairs. All modes skip pairs sharing any node ID, including pairs on different PIDs. |
| `--penetration-limit 0` | Export all findings. The default retains 1,000 prioritized rows. Full counts are independent of this limit and the 3D preview cap. |

The options above activate the check. Use `--json` or `compare(a, b, penetration=True)["penetration"]` to export counts, coverage and pair evidence. The screen uses the original coordinates in each deck, independent of alignment and mesh matching. It searches expanded bounding boxes, splits quads on diagonal 1–3, and checks edge crossings, vertex-to-face distances and interior edge-to-edge minima. Intersection includes coplanar contact and touching within numerical precision. A positive **deficit** measures missing clearance. It cannot measure how far a surface has travelled through another.

- **New / resolved** requires the same unordered EID pair to be clear on one side. **Added / removed** indicates a missing element, including possible renumbering. Reused IDs can join unrelated geometry.
- **Worsened / improved** prioritizes a transition into or out of midsurface intersection, then compares the clearance deficit. **Persistent** covers unchanged conflicts and repeated intersections with unavailable thickness. **Unassessed** flags a conflicting pair whose counterpart is invalid, excluded or has unknown clearance.
- Uniform positive element corner thickness overrides section values. Missing corner values use the corresponding section value or section T1. Nonuniform, missing, offset, composite and unsupported thickness cases receive intersection checks only unless fixed clearance is supplied. Invalid geometry and higher-order shells are excluded. Review the coverage counts and `--coverage` output.
- The search ignores contact membership, exclusions, tied and intentional overlaps, contact thickness scaling, normals and solver initialization. Confirm findings in the intended solver setup. Beam and solid faces are outside this screen. Dense overlapping geometry can generate many candidate pairs even with a small report limit.

## Interactive shell deviation heatmaps in v0.26.0

```sh
dynadiff examples/deviation/base.k examples/deviation/revised.k --align-parts 0.6 --deviation --strict --html gaps.html
```

Open **Shell deviation heatmap**. The original synthetic example rotates and moves a tapered panel, replaces 40 quads with 80 triangles and offsets four nodes. The largest offset introduced is 0.48 deck units. The fitted position absorbs some of the change, leaving a candidate peak near 0.4551. The 0.6 setting controls alignment eligibility. It is specific to this example.

- Use `--align-parts TOL --deviation` for automatically paired shell-only parts. Only unambiguous fits reach the map. A large local edit can prevent registration.
- Use `--deviation-pair 10 110` to compare baseline PID 10 and candidate PID 110 directly **in their supplied coordinates**. Repeat for more pairs. Explicit pairs take precedence over automatic selection and bypass fitting, even with `--align-parts`. This mode considers only supported shells on each PID. Use common units and a common frame.
- Drag to rotate, Shift-drag to pan, scroll to zoom or choose a principal view. Pick an element or a row under **Largest retained gaps** to see its peak sample position, nearest opposite EID and number of tied faces. Change the direction to check for missing coverage. Both directions share a colour scale. Enter a positive scale maximum to compare pairs visually or clear it to restore automatic scaling.
- Use `--json` for machine-readable results. Python callers can use `compare(a, b, align_parts=0.6, deviation=True)["deviation"]` or `compare(a, b, deviation_pairs=[(10,110)])["deviation"]`. Set `geometry=True` to include retained shell coordinates and peak locations. The CLI includes them with `--html` unless `--no-3d` is set.

Each colour represents the maximum unsigned nearest-surface distance sampled at a shell's corners and each triangle's edge midpoints and centroid. Quads split on diagonal 1–3. The search uses the complete opposite shell surface. RMS weights each source shell peak equally. A tied nearest EID is one representative. These samples can miss narrow features. They do not evaluate thickness, normals, penetration, strain or solver displacements.

`--preview-limit` retains the largest gaps across pairs separately for each direction (default 12,000 per direction). The map can have holes when truncated. The counts, maximum and RMS always use all supported source shells in each assessed pair. Each table lists up to 20 retained peaks. A missing node or invalid shell leaves the pair unassessed. Inspect parsing coverage for unsupported cards. Very large surfaces can take time to search even with a small display limit.

## Rigid alignment and shell remeshing in v0.25.0

```sh
dynadiff examples/alignment/base.k examples/alignment/revised.k --align-parts 0.001 --strict --html alignment.html
```

Open **Rigid alignment and shell remeshing** and expand **Fit details**. In this original synthetic fixture PID 10 becomes 110 after a 90° rotation about Z and translation by (12, 2, 5). Its MID also changes from 30 to 31. PID 20 becomes 120 after an out-of-plane rotation and a change from one quad to four triangles. The example returns exit 1 because the original deck records differ.

Use a positive tolerance in common deck length units, well below the shortest relevant edge. Export with `--json` or `compare(a, b, align_parts=0.001)["alignment"]`. This optional pass leaves the ordinary ID diff, preview positions, exit code and `--match` results intact.

| Result | Evidence |
| --- | --- |
| Rigid | A proper rotation and translation give unique node pairs within tolerance and identical element types and unordered connectivity with multiplicity. |
| Remesh candidate | Shell-only parts pass a 1% relative area gate and two-way surface sampling. Every vertex, triangle centroid and triangle edge midpoint must lie within tolerance of the opposite triangulated surface. Quads split on diagonal 1–3. |
| Ambiguous | Multiple part pairs or rotations fit. Both sides stay unpaired, even when a PID is unchanged. |
| Unresolved or unmatched | A part lacks usable geometry or the search found no verified fit. Each unpaired PID has its own row. |

The transform uses `candidate = R × baseline + translation`. Maximum and RMS gaps describe paired nodes for rigid matches and sampled distances for remesh candidates. Inspect the PART edits alongside the original cards. A remesh candidate supplies no element mapping or guarantee of continuous surface equality. Small holes, overlap, shell normal changes and altered material, thickness, contact or beam orientation definitions require separate review.

The search groups supported shell, beam and solid elements by standard PART. Shell-only parts use an area centroid, other parts use the mean of distinct node positions. Candidate radii must agree within twice the tolerance. The search builds frames from the farthest radial and perpendicular directions, with up to 32 tied frames per part. It can miss noisy, heavily reshaped or split parts. Single straight beams, coincident nodes and degenerate anchors remain unresolved. Unsupported element families and empty parts are outside the search. Many similarly sized parts can make pair testing expensive. Check `--coverage` before interpreting results.

## Failure and damage review in v0.24.0

```sh
dynadiff examples/failure/base.k examples/failure/revised.k --failure --strict --html failure.html
```

Select **Linked only**. The GISSMO card for MID 30 still points to LCSDG 90, but the candidate adds a point at X = 0.25. The interpolated baseline is 0.35 and the candidate is 0.26, so the largest absolute change has a signed value of −0.09. The affected input belongs to PID 10. Switch to **All cards** to inspect the separate MAT_024 FAIL and MAT_ADD_EROSION edits for MID 31.

- Search by MID, PID, keyword or source file. Use the plot selector to switch between overlays and candidate minus baseline. The slider visits knots from both curves within their shared interval.
- Use `--failure --json` or `compare(a, b, failure=True)["failure"]` for status counts and individual records. Added, removed and modified cards take precedence over linked series changes, then usage changes, then unchanged. Check each series' `changed` flag for simultaneous edits. Usage tracks direct part IDs and total supported shell, solid and beam counts. Counts can repeat across cards for one MID.
- Review explicit fields on GISSMO (including stochastic), DIEM, generalized damage and erosion (including OLD). Selected base inputs cover MAT_003, 015, 024, 081, 089, 098, 100, 123, 187 and 224. MAT_100 retains positional second-row fields. Run `--coverage` to identify text-only fallback blocks outside this review.
- Positive references in LCSDG, LCREGD, LCREG, LCSRS, LCSOFT, LCDLIM, LCFLD, LCEPS12, LCEPS13, LCEPSMX, LCDM, LCFAIL and LCID_D are checked against ordinary DEFINE_CURVE inputs. LCSDG also accepts simple DEFINE_TABLE rows matched by exact axis value. Table scaling, nested tables, signed reference conventions and unresolved expressions are outside this comparison. Other fields are compared as supplied.
- Warnings identify missing or ambiguous base materials, unsupported links and incomparable series. Differences use piecewise linear interpolation with no extrapolation. The review does not evaluate solver options, predict fracture or element deletion, or change the normal diff exit code.

## Solid and beam mesh quality in v0.23.0

```sh
dynadiff examples/solid-beam/base.k examples/solid-beam/revised.k --quality --min-beam-length 0.5 --strict --html quality3d.html
dynadiff examples/solid-beam/base.k examples/solid-beam/revised.k --quality --min-beam-length 0.5 --json > quality3d.json
```

Five node edits produce four new failures and one repair in this synthetic comparison. **Solid 101** still has positive signed volume (5.5), but its minimum sampled scaled Jacobian falls from 1 to −1. Solid 102 becomes too slender. Beam 201 gains a collinear orientation node, beam 202 shortens to 0.25 and beam 203 recovers. Select a row’s element button to focus the 3D preview when available.

| CLI option | Python quality_limits key | Geometric test |
| --- | --- | --- |
| `--max-solid-aspect` | `solid_aspect` | Longest physical edge divided by shortest, maximum 5 by default |
| `--min-solid-edge` | `solid_min_edge` | Shortest physical edge in deck units |
| `--min-volume` | `min_volume` | Signed volume in cubic deck units |
| `--min-jacobian` | `min_jacobian` | Smallest sampled normalized signed determinant, threshold from 0 to 1 |
| `--min-beam-length` | `min_beam_length` | N1–N2 distance in deck units |
| `--min-orientation` | `min_orientation` | Smaller angle between N1–N2 and N1–N3, from 0° to 90° |

Additional minimum thresholds are off by default. Nonpositive volume or sampled Jacobian, zero-length edges or beams and supplied collinear orientation vectors always trigger review. Equality at a positive threshold passes within relative roundoff. N3 is optional. The screen does not infer section-specific orientation rules. Review intentional zero-length connectors against the actual formulation.

- **Connectivity patterns.** Within an eight-slot ELEMENT_SOLID, the parser recognizes eight distinct IDs, tetrahedra `A B C D D D D D`, wedges `A B C C D E F F` and pyramids `A B C D E E E E`. Other repeated-ID patterns, missing nodes and numerical overflow are unassessed.
- **Sampling.** Tetrahedra use the signed triple product divided by six and normalized corner determinants. Other patterns use trilinear interpolation with 2 × 2 × 2 Gauss integration for volume. Scaled Jacobian divides the determinant by the product of the three derivative lengths. Sampling covers the integration points, center and, for eight distinct nodes, all eight corners. Collapsed reference corners are excluded on wedges and pyramids. Positive samples cannot establish validity everywhere or predict distortion during a crash.
- **Reports.** Use `compare(a, b, quality=True, quality_limits={"min_beam_length": 0.5})["quality"]`. Existing shell fields stay at the top level. The `solids` and `beams` entries contain per-PID counts, worst values, before/after metrics and prioritized rows. The default cap of 5,000 detailed rows applies separately to each family. Use `--quality-limit 0` for all rows. Counts cover the full parsed meshes regardless of node diff tolerance and 3D preview limits.
- **Compatibility.** Quality thresholds are screening choices. Existing exit codes and the shell-only risk scoring rules stay unchanged. Request `--quality` alongside `--risk` for all three element families.

## Advanced weld and tied-contact connectivity in v0.22.0

```sh
dynadiff examples/ties/base.k examples/ties/revised.k --connectivity --tie-gap 0.5 --strict --html ties.html
dynadiff examples/ties/base.k examples/ties/revised.k --tie-gap 0.5 --json > ties.json
```

Start with **Weld endpoint changes**, then switch to **Tied surface candidates** to inspect the nearest faces. The synthetic example leaves all three weld cards unchanged.

| Weld | Node | Review finding |
| --- | ---: | --- |
| 202 | 12 | Removed from set 50. The node has no direct shell or solid host and loses its only declared tie candidate. |
| 201 | 11 | The gap to shell 101 grows from 0.2 to 1.2, exceeding the illustrative 0.5 threshold. |
| 203 | 13 | The gap stays at 0.2 while the target shell moves from PID 10 to PID 30. |

Python callers can use `compare(a, b, connectivity=True, tie_gap=0.5)["connectivity"]`. Supplying a gap enables the review. The gap is a user-selected geometric screening limit in common deck units. Without it the report compares distances without classifying them against a threshold. Risk scoring and exit codes remain unchanged.

- **Coverage.** The review combines the existing weld and contact inventories. It screens TIED_NODES_TO_SURFACE, TIED_SURFACE_TO_SURFACE, TIED_SHELL_EDGE_TO_SURFACE and SPOTWELD contact families. Side A can be a node set or recognized weld element nodes on selected parts. Side B can be a segment set, shell set, part or part set. Only parsed shells contribute faces for target parts. See contact warnings for unavailable, ambiguous, invalid or restricted surfaces.
- **Geometry.** A bounding box tree finds the closest point on finite triangles, including edges and corners. Quads split along corners 1–3. Equal nearest faces are counted, with one representative face and all tied target PIDs. Explicit segments have no inferred host PID. Raw coordinates drive gap comparisons independently of the node diff tolerance.
- **Interpretation.** A candidate is geometric evidence only. This check does not reproduce solver search, shell thickness, offsets, activation, edge eligibility, contact failure or physical joint strength. Verify attachment with solver diagnostics. A removed contact can leave alternative candidates at the same node. Incomplete candidate coverage suppresses definitive loss labels.
- **Details.** File and entity matching use existing IDs and occurrence rules. Summary counts include all assessed node/contact pairs. The two detail lists separately retain the first 1,000 review records by default. Use `--connectivity-limit 0` or `connectivity_limit=0` for all changes and flagged candidates. Large selections increase memory and runtime.

## Dummy, seatbelt and airbag comparison in v0.21.0

```sh
dynadiff examples/restraints/base.k examples/restraints/revised.k --restraints --dummy-set 40 --strict --html restraints.html
dynadiff examples/restraints/base.k examples/restraints/revised.k --dummy-set 40 --json > restraints.json
```

The original synthetic example has three edits. Node 2 moves by (3, 4, 0), pretensioner 21 changes two fields, and curve 90 changes one ordinate. Select **indirect** to see four affected inputs. The landmark set, joint and belt share the moved node. Airbag 61 uses the edited curve.

| Review area | What to inspect |
| --- | --- |
| Dummy landmarks | Repeat `--dummy-set NSID` for each occupant node set. Review lost and gained IDs, the number moved and the ten largest Euclidean shifts with signed XYZ differences. The per-axis node tolerance is applied first. |
| Joints and rigid bodies | Review joint, stiffness and nodal rigid body edits and movement of supported node references. This group also includes vehicle hardware. |
| Seatbelts | Inspect webbing, material, section, sensor, slipring, retractor and pretensioner edits. Compare straight N1–N2 distance separately from SLEN. Review selected direct links between hardware cards and changes to loading, unloading and pretensioner curves. |
| Airbags | Inspect parsed airbag fields and selected curve links, including LCID on AIRBAG_LOAD_CURVE. Peak Δ is candidate minus baseline at the largest absolute ordinate difference on the shared interval of piecewise linear curves. |

Use `compare(a, b, restraints=True, dummy_sets=[40])["restraints"]` in Python. Set selection enables the review automatically. Counts include unchanged cards. Detailed records retain changes, warnings and all selected landmark groups. Missing nodes, unresolved references and text-only restraint blocks are flagged. No runtime dependencies are added. Existing exit codes and risk scores are unchanged.

**Scope.** Supply explicit node lists or supported generated ranges for dummy landmarks. The review matches by ID in the original coordinates without registration or automatic dummy identification. It follows selected links one hop and compares input curves before card-specific processing. Check positional labels for conditional sensors, stiffness curves and inflator options. This review cannot determine actual belt slack, firing, deployment, occupant kinematics or injury outcomes. Tests use invented input fragments without commercial dummy data or solver validation.

## Numeric parameters and expressions in v0.20.0

```sh
dynadiff examples/parameters/base.k examples/parameters/revised.k --parameters --loads --risk --mass-units tonne-mm --strict --html parameters.html
dynadiff examples/parameters/base.k examples/parameters/revised.k --parameters --json > parameters.json
```

In the synthetic example only GAUGE and FORCE are edited. Filter **Parameters and expressions** by **indirect** to find three formulas whose inputs changed. Select an input name to inspect its definition. Expand **Uses** to see where it feeds another formula or card field.

| Derived value | Baseline | Candidate | Affected input |
| --- | ---: | ---: | --- |
| THICK | 1.32 | 1.10 | Section 20, four shell thicknesses |
| YIELD | 225 | 265 | MAT24 30, SIGY |
| PEAK in patch.k | 400 | 480 | Curve 80, second ordinate |

Python callers can use `compare(a, b, parameters=True)["parameters"]`. Both decks resolve independently in read order before entity matching and optional analyses. Each definition retains its formula, numeric result, source, dependencies, use count and up to five examples per revision. A use is one dependent definition or substituted field. The ordinary change list includes numeric parameter definitions and resolved card edits. A formula edit stays visible even if its result is unchanged. Switching between equal-valued references in a card can disappear after substitution. Omit the option for the original symbolic comparison.

- Supported declarations are numeric R and I pairs on `*PARAMETER` and one expression per row on `*PARAMETER_EXPRESSION`. Single suffixes LOCAL, MUTABLE and NOECHO are recognized. Names are case insensitive. Local definitions are visible in nested includes and expire on return. Mutable revisions are numbered in read order. NOECHO values are visible in reports.
- Use whole fields such as `&thick` or `-&speed`, or comma-delimited inline expressions such as `<force/2>`. Prefer comma-delimited data. Short fixed-width substitution covers common numeric layouts. Expressions accept earlier names with or without `&`, parentheses, unary signs, `+`, `-`, `*`, `/`, `**`, and ABS, SQRT, MIN, MAX, EXP, LOG, LOG10, INT, SIN, COS, TAN, ASIN, ACOS, ATAN and ATAN2.
- Arithmetic uses finite floating-point values, radians and real division. Integer declarations require whole results with magnitude below 2^53. The interpreter limits expressions to 512 characters and 128 syntax nodes. It only evaluates the listed arithmetic constructs.
- Undefined or forward references, cycles, invalid arithmetic, character parameters, parameterized include paths and unsupported parameter directives stop resolution with a source diagnostic and exit 2. Check parser coverage for unsupported cards. This subset has synthetic regression tests and has not been validated against a solver run.

Syntax reference for parameter declarations and functions is the [LS-DYNA R16 Keyword Manual, Volume I](https://lsdyna.ansys.com/wp-content/uploads/2025/04/LS-DYNA_Manual_Vol_I_R16.pdf#page=3506). All example inputs are original MIT fixtures.

## Include hierarchy and dependencies in v0.19.0

```sh
dynadiff examples/includes/base/main.k examples/includes/revised/main.k --includes --strict --html includes.html
dynadiff examples/includes/base/main.k examples/includes/revised/main.k --includes --json > includes.json
```

Select **steel.k** in either tree to see its old and new parents. Follow **Referenced by** to **parts.k**, then **mesh.k**. Search for **sections.k** to see section 20 move into **properties.k** without changing its fields. The ordinary entity comparison sees only the failure-strain edit. The include review also finds the new hierarchy and changed section dependency.

| Review | How to read it |
| --- | --- |
| File identity | The two entry decks match as `.` regardless of filename. Other files match by resolved path relative to the entry deck directory. A renamed file appears as removed and added. |
| Hierarchy | Each tree preserves visits and parent line numbers. File summaries combine repeated visits. Parent and child counts, child order and resolved search directory lists are compared. Line shifts alone are ignored. |
| Content and ownership | Edits use the ordinary comparison and its tolerance. A relocation matches a parser key across files, including unchanged entities. Occurrence-based keys can shift when cards are reordered. |
| Dependencies | A consumer points to the file defining its referenced ID. Counts group supported cross-file references by consumer, provider and target family. Examples show up to five references or relocated keys per group. |
| Indirect | A file without direct changes includes or references an affected file. Follow the displayed links for one shortest route per revision. This file-level review can flag a consumer of an unchanged entity in a modified file. |

Python callers can use `compare(a, b, includes=True)["includes"]` for file summaries, dependencies, moves, unresolved counts and unsupported directives. The ordered visits are under `audit` for each deck. **With `--includes`, exit 1 also covers hierarchy or ownership differences when the ordinary diff is empty.** Without the option, normal exit codes are unchanged. Strict fallback and input errors retain exit 2.

- The review follows ordinary `*INCLUDE` with `*INCLUDE_PATH` and `*INCLUDE_PATH_RELATIVE`. Missing, cyclic, out-of-root and excessively deep includes stop parsing. Other include variants such as transforms are listed without expansion. Only loaded files are compared.
- References cover the existing impact analysis links plus shell, beam and solid PID and node slots. Counts are reference occurrences, including repeated node slots. A link with the same file pair, family and count can still refer to different IDs. Inspect the entity diff for those edits.
- Unresolved or ambiguous links are counted separately. Run `--integrity` for additional checks. File dependencies are a review aid and cannot establish physical load paths. Full mesh reference traversal adds work on large decks.

## Boundary conditions and load cases in v0.18.0

```sh
dynadiff examples/loads/base.k examples/loads/revised.k --loads --strict --html loads.html
dynadiff examples/loads/base.k examples/loads/revised.k --loads --json > loads.json
```

Select **indirect** in the report to find unchanged cards affected by a set or curve edit. In the synthetic example, node set 40 loses node 2 and gains node 3. Both the support and the nodal load reference that set. Curve 80 changes by +4 at X = 0.01. The load uses SF = 2 and the motion uses SF = −1, so their scaled input differences are +8 and −4. Five ordinary edits produce six load review records, including three indirect changes.

| Family | Supported keyword forms |
| --- | --- |
| Supports | `*BOUNDARY_SPC`, `_NODE`, `_SET` |
| Prescribed motion | `*BOUNDARY_PRESCRIBED_MOTION_NODE`, `_SET`, `_RIGID` |
| Initial velocity | `*INITIAL_VELOCITY`, `_NODE`, `_RIGID_BODY`, `_GENERATION` |
| Loads | `*LOAD_NODE_POINT`, `*LOAD_NODE_SET`, `*LOAD_RIGID_BODY`, `*LOAD_BODY_X/Y/Z`, `*LOAD_SEGMENT_SET`, `*LOAD_SHELL_SET` |
| Rigid walls | `*RIGIDWALL_PLANAR`, `*RIGIDWALL_PLANAR_MOVING` |

Use `compare(a, b, loads=True)["loads"]` for counts, records and skipped cards. Direct edits take precedence over indirect status. Each record retains set and curve evidence alongside field changes. Unchanged records appear only for warnings. Target/DOF keys such as `40/2` identify cards without explicit IDs. Changing a key can produce removal and addition. Repeated keys and unkeyed blocks use occurrence order. The option works alongside `--risk` and leaves scoring and exit codes unchanged.

- Membership counts use explicit node lists, shell lists and segment sets. Examples show up to ten lost and gained members. Generated ranges have a 250,000-entry expansion budget per set. Missing, repeated and unsupported sets are flagged. Inclusion and exclusion sets are reported separately. Implicit scope, boxes and generated velocity selectors are not expanded.
- For LCID and LCIDDR, the signed peak is candidate minus baseline at the largest absolute difference across the combined knots of two piecewise-linear curves on their shared interval. This uses the existing curve scale and offset handling and multiplies by card SF (default 1). Missing curves, invalid points and disjoint domains suppress the peak.
- Review declared inputs in common deck units. The comparison does not resolve coordinates, activation windows, solver defaults, superposed constraints or physical response. Check the ordinary diff for unsupported forms and text-only blocks.

## Engineering change review in v0.17.0

```sh
dynadiff examples/risk/base.k examples/risk/revised.k --risk --mass-units tonne-mm --strict --html risk.html
dynadiff examples/risk/base.k examples/risk/revised.k --risk --mass-units tonne-mm --json > risk.json
```

Start with the highest priority, filter by area or urgency, then follow the report links to the underlying checks. The synthetic example has seven edits and nine triggered rules. Removing weld 302 scores **95/100**. Changing set 90 also removes PID 20 from contact 50 (90), even though the contact card itself is unchanged.

The **review-v1** policy uses the highest triggered score for each area and for the whole deck. Repeated findings increase counts only. Urgent starts at 90, high at 70, medium at 40 and low at 1. Zero means no rule triggered. These weights are engineering review suggestions. They cannot predict crash outcomes, certify a deck or establish a probability of failure.

| Area | Rules and scores |
| --- | --- |
| Integrity | New missing reference 100, shared-node split 90, duplicate connectivity 75, mesh orphan 35 |
| Contacts | Removed 95, membership loss 90, other edits or additions 70 |
| Welds | Removed or reclassified 95, changed connections or new flags 85, other changes 60 |
| Materials | Removed 90, recognized damage or failure change 85, linked curve points changed 75, other material or MID edits 70 |
| Thickness | At least 10% change from a nonzero T1–T4 value 80, other gauge or part section assignment changes 65 |
| Mass | Absolute estimated model mass change at least 5% scores 80, at least 1% scores 55 |
| Timestep | Newly below scaling target 85, minimum estimate down at least 20% scores 80, control edits 70 |
| Mesh quality | Newly failing shells 85, added failing shells 80, degraded passing shells 35 |

Python callers can use `compare(a, b, risk=True, mass_units="tonne-mm")["risk"]`. The same JSON object includes policy, score, priority, area scores, warnings and ranked findings with counts, up to five examples per rule and suggested checks. Detail limits can reduce the evidence shown. The CLI keeps its usual exit codes, including 1 for differences.

Review coverage warnings and the full diff even at zero. Mass requires explicit common units, complete estimator coverage and a usable baseline. Unavailable estimates can appear as null. Text-only blocks and changes outside the rules need manual review. Matching still uses deck IDs, so check renumbering separately with `--match`. The option runs multiple analyses and can increase memory and runtime on large decks.

## Mesh matching after renumbering in v0.16.0

```sh
dynadiff examples/matching/base.k examples/matching/revised.k --match --strict --html matches.html
dynadiff examples/matching/base.k examples/matching/revised.k --match --match-limit 0 --json > matches.json
```

The original synthetic example produces 22 ordinary ID-based changes. Open **Mesh matching after renumbering** to review six node pairs, two shell pairs and two part pairs. Nodes 1 and 2 swap IDs. Filter by **Matched with edits** to find the bracket MID reassignment (30 → 31) and the reversed shell (102 → 902). Click either EID to locate that revision in the available 3D preview. **Ambiguous** shows the two coincident spare nodes on each side. They remain unpaired.

### Matching rules

- **Nodes.** Exact XYZ matching is the default. Use `--match-tol 0.01` to allow a Euclidean radius of 0.01 in deck units. A pair must be the only candidate in both directions. An exact hit inside a crowded radius remains ambiguous. The ordinary per-axis `--tol` option has no effect here. Coordinate changes inside the matching radius remain visible.
- **Shells, beams and solids.** Pair unique elements of the same type by the unordered multiset of translated node IDs. Duplicate candidates remain ambiguous. A missing or unpaired node prevents matching. Triangles accept an absent, zero or repeated third node in slot four. Any node order change, including a cyclic shift, is shown for review. Beam orientation nodes are checked separately. The order comparison displays both lists in candidate IDs.
- **Parts.** A standard PART with at least one supported element must have its entire supported element membership paired to exactly one candidate PART, and vice versa. Titles, MIDs and SECIDs can change. Partial membership, splits, merges and empty parts remain unresolved. Unverified PID or orientation references are flagged. A change to the literal ID on an unverified link needs manual review.

### Using the results

Use `compare(a, b, match=True, match_tol=0.0, match_limit=0)["match"]`. Each record contains the original IDs, source locations, reason, direct field edits and warnings. A missing side is null. Matched records can be both renumbered and edited. Ambiguous, unresolved and unmatched counts are reported independently for the baseline and candidate.

By default the detailed list retains up to 1,000 rows per entity kind. Edits and reference warnings come first, followed by unpaired records, renumbered pairs and unchanged IDs. Use `--match-limit 0` to export every pair and unpaired record. Search uses retained rows. Full counts are independent of this limit and the 3D preview cap. Large raw ID diffs and unlimited reports can require substantial memory.

The mapping is advisory. The original diff, other analysis panels, exit codes and input files remain unchanged. Use consistent units and a common coordinate system. Use the separate `--align-parts` pass for repositioned parts and shell remesh candidates. Material, section, curve, set and contact IDs are never translated. Check parsing coverage before interpreting matches. Coincident geometry alone cannot prove engineering equivalence.

## Deck integrity in v0.15.0

```sh
dynadiff examples/integrity/base.k examples/integrity/revised.k --integrity --strict --html integrity.html
dynadiff examples/integrity/base.k examples/integrity/revised.k --integrity --json > integrity.json
```

Open **Deck integrity**. In this deliberately incomplete synthetic example, part 20 points to undefined MID 31 and SECID 2, shell 105 repeats shell 101 in reverse order, and nodes 9 and 10 have lost their incident shells. Filter by **resolved** to see the stale reference to node 99 removed from set 90. Expand **Mesh connectivity** to see the original assembly split into two components. Click a shell, beam or solid ID to locate it in the available preview.

### What the checks cover

- **Missing references.** The check follows explicit element nodes and parts, standard part materials and sections, selected material and load curves, LCSS tables and their LCIDs, selected supports, node history, point masses, spotweld endpoints, seatbelt links and explicit contact surfaces with types 0–4. Checks include node, part, shell, beam and solid lists plus segment nodes. Generated sets support up to 250,000 entries per set. A matching number in a different reference family cannot satisfy a link. The check tests existence only. It does not establish section or material compatibility.
- **Duplicate connectivity.** Shells, beams and solids are grouped separately by their unordered node IDs across PIDs. Triangles accept a missing, zero or repeated third node in the fourth slot. Beam orientation nodes are excluded from the signature. Each additional element is flagged against the lowest EID in its group. A changed representative can change finding identity. Review intentional overlaps and different solid node orderings.
- **Mesh orphans.** A node is flagged when no parsed shell, beam or solid uses it, including beam orientation references. A node can still support loads, sensors, constraints or other elements. Do not delete nodes solely on this basis.
- **Components.** Elements connect through shared, defined node IDs. Beam orientation nodes never join components. A common missing node, coincident coordinates, tied contact and constraints do not join meshes in this check. Component representatives use the first element by keyword and EID. Retained element IDs identify splits and merges across revisions. Renumbering can obscure these events. Separate components may be intentional.

### Reading the results

Use `compare(a, b, integrity=True)["integrity"]` in Python. Findings match by check, record kind and ID, field and referenced target, independently of file and line. **Resolved** means the finding disappeared, including when the referring card was removed. A remaining reference can be flagged as **existing** even when the source line moved. Component changes are summarized separately.

Checks run across both parsed decks, independently of node tolerance and 3D preview limits. By default the report retains 1,000 findings, 1,000 largest components per revision and 1,000 split or merge events. Counts cover all findings. Use `--integrity-limit 0` or `integrity_limit=0` for complete detail. Search operates on retained findings. The terminal lists up to 20 findings. Inspect the skipped counts and parser coverage before relying on the review. Unsupported cards, implicit entities and symbolic references may produce incomplete results. Existing duplicate-ID parser errors still stop parsing.

Exit codes retain their normal diff meaning. Identical decks with existing findings can return 0. Exit 1 indicates differences. The integrity review does not certify a solver-ready deck.

## Initial shell timestep and mass-scaling review in v0.14.0

```sh
dynadiff examples/timestep/base.k examples/timestep/revised.k --timestep --strict --html timestep.html
dynadiff examples/timestep/base.k examples/timestep/revised.k --timestep --json > timestep.json
```

Open **Initial shell timestep**. In the original synthetic tonne–mm–s example the minimum moves from EID 101 at 0.90 µs to EID 102 at 0.54 µs, a 40% decrease. EID 102 itself falls from 1.44 to 0.54 µs (−62.5%). Select **Newly below target** and click the EID to locate it in the available 3D preview. The revised target is 0.90 µs. Exit 1 means deck differences were found.

**Scope.** This is an initial elastic shell estimate in consistent deck units. It does not run LS-DYNA or establish the actual global timestep, stability, runtime or added mass. Check the solver's controlling elements and mass histories before drawing conclusions. The two decks must use the same unit system.

- The screen follows the [LS-DYNA theory manual, section 26.3](https://lsdyna.ansys.com/wp-content/uploads/2025/04/LS-DYNA_Manual_Theory_R16.pdf#page=619) and [CONTROL_TIMESTEP definitions](https://lsdyna.ansys.com/wp-content/uploads/2025/02/LS-DYNA_Manual_Volume_I_R10.0.pdf#page=1377). It estimates plane-stress wave speed `c = sqrt(E / (RO × (1 − PR²)))`, raw step `L / c` and pre-scaling step `TSSFAC × L / c`.
- Triangles use the shortest altitude. Quads use vector area (half the magnitude of the diagonal cross product). Divide by the smaller of longest edge and longest diagonal for ISDO 0, or by longest diagonal for ISDO 1. Warped faces are approximations. Omitted ISDO uses 0. Omitted TSSFAC uses 0.9 with a warning. Explicit nonpositive or unresolved TSSFAC, other ISDO options and repeated control cards suppress estimates.
- The screen requires explicit PART links, noncomposite SECTION_SHELL form 2 or 16, and numeric RO, E and PR on MAT_001, MAT_003, MAT_024 or MAT_123. Check exclusions, example EIDs and parsing coverage. Higher-order or invalid shells, unsupported properties and missing nodes are excluded. Beams, solids, contact limits, bending, nonlinear stiffness, deformation, DTINIT and limiting curves are outside the calculation.
- For conventional negative DT2MS, the target is `TSSFAC × abs(DT2MS)`. The check compares pre-scaling steps with this target. MS1ST is reported, but only initial geometry is evaluated. For a shell below target, `density_ratio = (target / step)²` estimates the local density multiplier at fixed stiffness and geometry. It cannot be interpreted as vehicle mass added. Zero DT2MS means off in this screen. Positive DT2MS, selective scaling, other advanced scaling options and unresolved inputs suppress the target comparison.
- Use `compare(a, b, timestep=True)["timestep"]`. Each side includes control fields, coverage, per-PID minima, counts and the critical shell. Rankings cover both revisions, largest percentage reductions and matched EIDs newly below target. Added shells contribute to candidate totals separately from matched transitions. Minimum changes compare the two evaluated populations, which may differ. Review exclusions on each side.
- All parsed shells are screened independently of 3D limits and node diff tolerance. Rankings retain 100 rows each by default. Set `--timestep-limit 0` or `timestep_limit=0` to keep all rows, with higher memory and report costs. Search uses retained rows. The ordinary diff and exit codes are unchanged.

## Shell mesh quality regression in v0.13.0

```sh
dynadiff examples/quality/base.k examples/quality/revised.k --quality --min-edge 2 --html quality.html
dynadiff examples/quality/base.k examples/quality/revised.k --quality --min-edge 2 --json > quality.json
```

Open **Shell quality regression** and filter by **new failure**. All five shell cards are identical across revisions. Moving nodes makes EID 101 exceed the warpage limit and EID 102 exceed the aspect limit and fall below the minimum edge length. EID 103 degrades within limits, EID 104 recovers and EID 105 remains unchanged. Click an EID to center it in the 3D preview when available. Exit 1 indicates deck differences.

The defaults below are configurable DynaDiff screening choices. Use the limits and metric definitions required by your own project. Values equal to a limit pass.

| Check | Definition | Example override |
| --- | --- | --- |
| Aspect | Longest perimeter edge divided by shortest edge | `--max-aspect 5` |
| Warpage | Larger angle between consistently oriented triangle normals when splitting a quad along each of its two diagonals. Triangles have no warpage value. | `--max-warpage 15` |
| Skew | Largest absolute deviation of a 3D corner angle from 60° for triangles or 90° for quads | `--max-skew 45` |
| Minimum edge | Shortest perimeter edge in deck units. The check is off until specified. | `--min-edge 2` |

- Use `compare(a, b, quality=True, quality_limits={"aspect": 5, "skew": 45, "warpage": 15, "min_edge": 2})["quality"]`. Passing thresholds also enables the check. Both decks must use the same units. The three maximum checks default to the values shown. Angles are in degrees. Comparisons allow relative roundoff of 1e-12 and absolute angular roundoff of 1e-10 degrees.
- Full parsed ELEMENT_SHELL and ELEMENT_SHELL_THICKNESS meshes are matched by EID. The fourth node may be absent, zero or equal to the third for triangles. Shell checks use the original coordinates independently of node diff tolerance and 3D limits. Existing exit codes remain based on the ordinary diff and strict parsing.
- Zero edges, effectively collinear corners and quads with inconsistent winding in projection onto the mean plane fail geometry. Missing nodes, higher-order shells and numerical overflow are unassessed. Check parsing coverage for unsupported inputs. The separate solid and beam checks are described above. Element formulations, solver time steps and preprocessor-specific acceptance rules are outside this geometric check.
- A new failure is a matched shell with at least one newly failing check, even if another check was already failing. Persistent failures, repairs, added failing shells and removals are separate. For passing shells, any worsening takes precedence over improvements. Signed deltas are candidate minus baseline. Each metric can improve or worsen independently. A shorter edge counts as worsening even with the threshold off.
- JSON includes worst values and EIDs per revision, full counts and status totals by candidate PID (baseline PID for removals). Unchanged passing shells contribute to totals only. Detailed records default to 5,000, prioritizing new failures and then added failures, followed by other statuses in EID order within each group. Use `--quality-limit 0` or `quality_limit=0` for all review rows. Large reports require additional memory. Search and filters operate on retained rows only.

## Contact interaction review in v0.12.0

```sh
dynadiff examples/contacts/base.k examples/contacts/revised.k --contacts --strict --html contacts.html
dynadiff examples/contacts/base.k examples/contacts/revised.k --contacts --json > contacts.json
```

Open **Contact interaction review**. Contact 50 has identical input lines in both revisions. Editing part set 90 removes PIDs 11 and 12 from its barrier interaction and adds PID 30. PID 12 remains in contact 52. Only PID 11 disappears from all explicit part selections. Filter by **Penalty** to see contact 51's SOFT, SOFSCL and SFSB edits alongside the friction changes. The original MIT comparison fragments are deliberately incomplete. Exit 1 indicates differences.

- Use `compare(a, b, contacts=True)["contacts"]` for the same review in Python. Record matching follows keyword and ID, with occurrence matching flagged for anonymous or repeated records. A keyword or ID change can appear as a removal and addition. Indirect membership changes update the contact review independently of the ordinary change list. Existing exit codes and 3D preview limits are unchanged.
- Explicit SURFA and SURFB types 0–4 use ordered segment node tuples, shell IDs, part sets, individual parts and node sets respectively. Lists use distinct members. Duplicate list entries, segment factors and other set field edits remain available in the ordinary diff. Triangles accept a missing, zero or repeated third node in the fourth slot. Supported positive generated ranges are inclusive and limited to 250,000 generated entries per set before deduplication.
- Review each side's source, membership loss and gain, unresolved references and missing definitions. A missing definition is flagged separately from removal of an ID from a list. Undefined IDs remain in the declared counts. Missing or ambiguous sets, unsupported selectors and incompatible domains suppress affected membership deltas and deck-wide PID totals. Implicit all-part and exclusion selections are not expanded. Box filters are flagged and left unevaluated.
- `lost_pids` and `gained_pids` compare the union of explicit PID selections. They do not include indirect coverage through nodes, segments or shell sets. For two resolved PID sides, potential pairs are oriented A → B and exclude equal PIDs. A supported single-surface selection with no B uses unordered distinct pairs within A. Counts are per contact. Up to ten examples per direction are shown. HTML previews up to 40 changed members per side and direction. JSON includes the full supported membership differences.
- Friction and penalty filters group direct field changes on matched cards, including FS, FD, DC, SFSA, SFSB, SOFT and SOFSCL. Inspect the underlying cards for defaults, curves, specialized formulations and text fallback. This is a review of declared inputs only. It cannot establish actual surface proximity, activation, contact forces, penetration or solver coverage.

## Spotweld connectivity in v0.11.0

```sh
dynadiff examples/connectivity/base.k examples/connectivity/revised.k --welds --strict --html welds.html
dynadiff examples/connectivity/base.k examples/connectivity/revised.k --welds --json > welds.json
```

Both synthetic decks have four weld records. **Beam 201** keeps nodes 1 and 5, but the shell at node 5 moves from PID 20 to PID 30. Filter by **Host PID changes** to see it. Choose **New flags** to find beam 202 and constraint 303 sharing the same two nodes in reverse order. Constraint 301 now ends at node 9, which has no direct mesh host. These three flags require review.

- Use `compare(a, b, welds=True)["welds"]` for revision totals, status counts, flagged record counts, PID pairs and per-weld records. The check uses the entire parsed deck even when the 3D preview is capped. The option leaves ordinary changes and exit codes intact. A flag can exist in identical decks.
- Match constrained welds by WID or unordered node pair and MAT100 beam or solid candidates by element type and EID. Losing a MAT100 link can remove a record from the weld inventory while the element still exists. Reversals are distinguished from changed node sets. Repeated plain unordered constraint pairs are rejected by the existing parser.
- Compare node coordinates, two-node lengths, shared host PIDs, record fields and linked MAT100 and section edits. Movement follows the per-axis node tolerance. Lengths and movement distances use the original deck coordinates and units. Identical unordered node lists flag possible duplicates across records, with up to five matching IDs shown per record.
- Host PIDs come from explicit shared nodes on parsed shells and non-weld solids. Check the coverage report for unsupported cards. Missing nodes, repeated nodes, coincident endpoints, ambiguous or absent hosts, same-PID links and unexpected weld section forms prompt review. A free weld node may be intentional with a tied contact.
- Pair totals include each two-node record with both nodes present and exactly one host PID at each end. They include duplicates and same-PID pairs. Eight-node weld solids show per-node attachments only. These are record counts. They cannot establish physical weld counts, contact or constraint attachment, joint strength or solver validity. Renumbered welds are not matched by proximity.

## Material properties and curves in v0.10.0

```sh
dynadiff examples/materials/base.k examples/materials/revised.k --materials --html materials.html
dynadiff examples/materials/base.k examples/materials/revised.k --materials --json > materials.json
```

Open the offline report and choose **MID 30 → LCSS**. At plastic strain 0.10, the synthetic stress changes from 450 to 480 in deck units. Although the curve ID changes from 80 to 81, the curves are paired by their role. Select **Candidate − baseline** and move the slider to inspect the signed difference at each shared-domain knot. Switch to **LCSR** for the rate multiplier or **MID 31** for the inline points. Changed cards appear first with a dot. Exit 1 means the decks differ.

- Use `compare(a, b, materials=True)["materials"]` for the same data in Python. Cards are matched by parsed material type and MID. Each entry includes source locations, explicit PART IDs per side, input fields and linked curves. A change of material type appears as removal and addition. Field deltas are arithmetic differences for numeric inputs except known curve links. Treat changes to codes and other identifiers as categorical.
- Links cover MAT_024 and MAT_123 LCSS and LCSR, MAT_057 LCID and MAT_ADD_DAMAGE_GISSMO LCSDG, LCREGD and LCSRS. Inline hardening points are used when LCSS is absent or zero. Simple unscaled LCSS DEFINE_TABLE rows match by exact numeric table value. No interpolation between rates is performed.
- Ordinary DEFINE_CURVE inputs use `(X + OFFA) × SFA` and `(Y + OFFO) × SFO`. Omitted offsets and scales default to zero and one respectively. Zero scales, nonzero DATTYP, unresolved links and ambiguous table references are flagged. Only explicit points are reviewed. Check the comparison coverage for cards that fell back to text.
- For two strictly increasing X series, the peak is the largest absolute vertical difference, with its sign and X retained. DynaDiff uses piecewise linear interpolation at the union of both sets of knots within their common interval. Ties use the first X. Missing, disjoint, single-point or non-increasing series have no peak. There is no extrapolation, unit conversion, solver resampling or constitutive response prediction. Use consistent deck units.

## Mass, centre of gravity and inertia in v0.9.0

Supply the **input mass and length units** for both decks. Omit `--mass-units` to skip the calculation. Units are never inferred. Both files must use the same units. Choose `tonne-mm`, `kg-mm`, `g-mm`, `kg-m`, `kg-cm`, `g-cm` or `lbm-in`. For example, density 7.85e-9 in the synthetic rail represents tonnes per cubic millimetre.

```sh
dynadiff examples/impact/base.k examples/impact/revised.k --mass-units tonne-mm --impact --html mass.html
dynadiff examples/impact/base.k examples/impact/revised.k --mass-units tonne-mm --json > mass.json
```

Open **Mass properties by part or assembly** and select PID 11. In the rail example, increasing this zone from 1.2 to 1.8 mm adds 0.036126 kg. The assembly changes from 0.451677 to 0.487803 kg and its CG moves +5.150 mm along X. The mass change follows from the developed strip area times the thickness change and density. Exit 1 indicates a deck difference.

- Outputs are mass in kg, global CG in mm and a symmetric inertia tensor in kg·m² about each revision's own CG in global axes. Off-diagonal entries are negative products of inertia. Changes are candidate minus baseline. Tensor changes compare the two centroidal tensors, each about its own centre.
- The calculation uses the full parsed model independently of preview limits and node tolerance. Added or removed parts use zero for the absent side's mass. CG and inertia changes require two resolved centres. Material totals exclude added mass, which is reported separately.
- In Python use `compare(a, b, mass_units="tonne-mm")["mass"]`. The `baseline`, `candidate` and `delta` objects include `mass_kg`, `cg_mm`, `inertia_kg_m2`, `added_kg`, `parts` keyed by PID and `materials_kg` keyed by MID. Inspect `partial`, each side's `issues`, `included` and `fallback_blocks` before using a delta. Unknown totals are null.

### Calculation scope

| Input | Estimate |
| --- | --- |
| Ordinary PART and material | Positive explicit RO via MID, and matching section via SECID. |
| Three or four corner shells | Element corner thickness overrides its section value. Absent section corners use T1. Uniform parallelograms use a closed form. Other shells use 3 × 3 surface quadrature with interpolated thickness, local through-thickness inertia, average-thickness NLOC offset and MAREA as a sheet at the midsurface. Triangles repeat the last corner. Warped shells are approximate. |
| Eight-node solids | Trilinear brick with 3 × 3 × 3 volume integration. Four-node tetrahedra with nodes 4–8 repeated use analytic volume moments. Nonpositive sampled Jacobians are rejected. |
| Selected beams and trusses | Uniform line mass along the two end nodes. Explicit area for forms 2 and 3, or uniform explicit rectangular or circular dimensions for 1 and 9. Includes supported NSM. Cross-section rotary inertia is excluded. |
| ELEMENT_MASS | Positive point masses at node coordinates. A missing PID is grouped under unassigned. |
| Assembly | Combines element moments into part and model tensors via the parallel-axis theorem. |

**Scope warning** — These are geometric estimates of supported initial inputs. They do not reproduce LS-DYNA mass lumping, solver mass scaling or inertia overrides. The partial-coverage banner flags excluded records, missing inputs and text fallback. Unsupported cases include distributed ELEMENT_MASS_PART, composite layups, explicit inertia cards and unhandled element families. A clean report still requires an independent coverage check. Validate against solver output before making engineering decisions.

## Engineering change impact in v0.8.0

Use `--impact` to trace explicit references to changed definitions in both revisions. The option works with the terminal, JSON and offline reports. It adds no runtime dependencies. The standard comparison and exit codes are unchanged.

```sh
dynadiff examples/impact/base.k examples/impact/revised.k --impact --html impact.html
dynadiff examples/impact/base.k examples/impact/revised.k --impact --json > impact.json
```

Exit 1 is expected. Open the HTML and select **DEFINE_CURVE 80** under **Engineering change impact**. Read the baseline and candidate paths side by side. **Linked parts** colours matching parts orange. Geometry mode determines whether the highlight uses baseline links, candidate links or their union in Overlay. Existing clipping, part and visibility filters still apply.

| Changed definition in the synthetic rail | What to review |
| --- | --- |
| Curve 80 | MAT24 30 uses the curve in LCSS. Its parts 10 and 20 contain 71 shells together. |
| MAT24 30 | The FAIL edit reaches the same 71 shells. Contact 50 references part 20 directly and part 10 through part set 90. |
| Shell section 2 | The four thickness edits reach another 14 shells on part 11. |
| Node set 40 | The set is used by BOUNDARY_SPC_SET. No part is inferred from shared nodes. |

The total is **85 unique shells** per deck. The counts include all parsed core shells, beams and solids on a linked PID, even when geometry is omitted or a shell has explicit corner overrides. Five representative element IDs at most are listed per part. The preview prioritises edited elements, then linked parts, then other context.

### Supported reference paths and limits

- Keyed materials and material extensions using MID, sections using SECID, and parts with explicit properties. A definition with the same numeric ID in a different reference family does not by itself establish a link.
- Positive literal curve references in MAT24 and MAT123 (LCSS/LCSR), MAT57 (LCID), GISSMO (LCSDG/LCREGD/LCSRS) and selected prescribed motions and loads. Review overloaded curve/table fields against your solver version.
- Explicit SET_PART_LIST membership, contact sides with decoded SURFA/SURFB and explicit types 0–4, and selected node set links in supports, rigid bodies, extra nodes, rigid walls, loads and prescribed motions. A changed part list includes its members per revision. Following a single part through a set to a contact does not pull in sibling parts.
- Read the trace as a review list. A title edit can have many references without changing physics. Results do not establish an effective property change, validate the model, estimate mass or predict a crash response. Review unsupported cards, parameters, generated memberships, implicit defaults, duplicate identifiers and ambiguous references manually. Only explicitly supported roots are traced. A missing link is inconclusive.

Python callers can use `compare(a, b, impact=True, geometry=True)`. In JSON, `impact.roots` lists each changed definition and its source, PIDs, element count and reference edges for each side. A null side indicates an absent definition. `impact.summary` holds unique parts and counts per deck. `impact.untraced` counts changed records outside the supported root types. The ordinary change list remains available for all records.

## Interactive 3D comparison

Try the original synthetic hat rail in a fresh report.

```sh
python -m dynadiff examples/view/base.k examples/view/revised.k --html rail.html
```

Open `rail.html` locally with JavaScript enabled. Exit 1 means differences were found. Drag to rotate, Shift-drag to pan and scroll to zoom. Use Fit to reset. Choose a part to isolate it and switch between Overlay, Baseline and Candidate. Click a face, beam or movement vector to inspect IDs and values in deck units.

**Component search** — Type a PID or part of a name in **Find PID or part name**. The list searches both revisions of the preview, including removed parts. Select a result or press Enter for a single match. Press Escape in the search field to restore all parts. Try `mounting` in the rail example.

**Component tree** — Open **Components** to browse Baseline and Candidate by nested include file and PID. A part appears under its defining file, or the element source if the part is missing. The number after each PID is the preview element count in that revision. Click a part or **Isolate file** to focus on its PIDs, including matching descendants. Search narrows the tree. Isolation applies across revisions, so switch the view to Baseline to see a removed part. **Show all parts** clears isolation.

**Clipping planes (phase 4)** — Open **Clipping planes** and drag a slider or enter a coordinate in deck units. Choose **Lower** to keep coordinates at or below the plane or **Upper** to keep those at or above it. Combine X, Y and Z to inspect a region. For example, isolate PID 20 in the rail demo and set X ≤ 34 to cut through the mounting tab. Uncheck an axis to pause it or click **Reset planes** to clear all three. Coordinates stay fixed across rotation, part isolation and revision switches. The range comes from the full preview. Clipping trims visible faces, beams and movement vectors without capping cut solids or changing the diff counts.

**Shell thickness contours (phase 5)** — Under **Colour by**, choose **Baseline thickness**, **Candidate thickness** or **Thickness change**. The geometry selector remains independent. Try **Thickness change** on PID 11 in the rail demo. Fourteen shells increase from 1.2 to 1.8 (+0.6 deck units). Click a shell for the corner values, means and signed difference.

Each shell gets the arithmetic mean of its resolved corner thicknesses. Missing, nonpositive or nonfinite corners make that mean unavailable. Grey indicates N/A, including beams, solids and shells missing from either revision for a difference. The absolute scale spans both revisions of the preview. The difference scale is symmetric about zero with blue for thinning, off-white for unchanged and red for thickening. Both scales stay fixed while filtering, isolating and clipping. Layer checkboxes still control visibility. Opposing corner edits can cancel in the mean, so check individual corners when reviewing tapered shells.

**Rendering** — The label beside **3D comparison** shows the active renderer. WebGL draws depth-tested shell and solid surfaces and picks the visible face at the cursor. Beams, movement vectors, outlines of previous geometry and selection highlights use a Canvas overlay and can be visible through surfaces. The viewer switches to Canvas if WebGL is unavailable or the context is lost. Both paths run offline.

| Layer | What to inspect in this example |
| --- | --- |
| Blue · Modified | Nine shells connected to moved nodes. Connectivity, PID and part record edits also trigger this layer. |
| Yellow · Moved nodes | Four nodes. Select node 153 to see Z move from 42 to 54. The per-axis `--tol` applies. |
| Red · Removed | Select PID 20 and switch from Baseline to Candidate to see the mounting tab disappear. |
| Green · Added | PID 21 appears in the revision. |
| Purple · Thickness | Fourteen shells on PID 11 inherit a section edit. Click a shell for its corner values. |
| Grey · Context | Hide surrounding mesh to focus on changes. |

Layer totals count preview objects across both decks. One changed section can affect many shells. In **Change type**, purple takes priority over blue for overlapping changes. Toggle purple off to see the blue layer underneath. The table counts changed records independently.

**Scope and limits** — The preview uses corner geometry from the core shell, two-endpoint beam and eight-node solid readers. It matches IDs. The Canvas fallback approximates visibility by sorting faces by average depth. It does not reconstruct unsupported cards, apply solver defaults, render physical thickness or infer deformation. Explicit shell corner values take precedence over corresponding `*SECTION_SHELL` values via the part SECID, with section T1 as fallback. A question mark indicates unavailable thickness. Check the table and coverage before drawing engineering conclusions.

### Larger offline previews in v0.7.0

Set `--preview-limit` to a positive integer. The default is 12,000 elements and separately 12,000 moved nodes. Investigation targets take priority when present, followed by changed elements and context. The banner reports omissions and unresolved connectivity. The limit affects only the 3D preview. CLI JSON and the comparison table still describe the full diff.

```sh
dynadiff baseline.k candidate.k --html review.html --preview-limit 100000
```

In Python use `compare(a, b, geometry=True, preview_limit=100000)`. Treat the returned scene as read-only because elements can share coordinate lists. Reports can contain unchanged geometry and part titles. Use `--no-3d` to omit the mesh. Changed coordinates can still appear in the table.

The HTML embeds a base64-encoded, little-endian binary block (DGM1) alongside JSON for the change table and metadata. Node IDs and XYZ positions are stored once per distinct combination, so a moved node has two positions. Connectivity references these shared positions by index. Identical revisions of an element share one record. Coordinates and thickness values use 64-bit floats. The report needs no server, external data files or network access.

**Initial v0.7.0 size check** — On a synthetic 317 × 317 shell grid with a 100,000-element preview, the HTML file shrank from 46,192,349 bytes (previous JSON viewer with its cap raised to match) to 12,466,150 bytes, a 73% reduction. Both previews omitted 489 shells. The decoded scenes matched and the new report opened in the Canvas fallback. Measure the current report size with `python tools/benchmark.py --side 318 --html --preview-limit 100000`. Sizes depend on mesh connectivity, revisions and metadata. Large previews still allocate browser memory and rendering buffers. Increase the limit gradually. This test did not measure frame rates or million-element rendering.

### GPU clipping and navigation detail

WebGL clips shell and solid surfaces directly in the fragment shader, including during depth picking. Slider motion updates the plane uniforms and reuses the same indexed buffers. The viewer packs each face vertex into 24 bytes and splits draw calls into groups of at most 16,384 faces. Canvas clips beams, vectors and outlines, and handles all geometry on systems without WebGL.

When more than 30,000 surface faces are visible before clipping, **Reduce detail in motion** retains every changed face and samples unchanged faces while dragging, zooming, using the arrow keys or sliding a cut. It samples up to 12,000 context faces in WebGL or 6,000 in Canvas, with small Canvas faces drawn as marks. Sampling is deterministic and can leave gaps. The full preview redraw starts after 200 ms of inactivity. Picking requests full detail immediately. Uncheck the option to keep all preview faces during motion. Neither setting changes the comparison or retrieves geometry omitted by `--preview-limit`.

### Million-element rendering benchmark

Generate an instrumented, self-contained report from two original synthetic grids. The default grid has 1,000,000 shells, 1,002,001 nodes and two planted edits. Use a fresh filename. For a smaller test add `--side 201`.

```sh
python tools/render_benchmark.py million.html
```

Open the file in a foreground tab and leave it untouched until the title shows PASS or FAIL. The probe reports the first full frame since page navigation, alternates left and right rotation for two warm-up and 20 timed frames with a pixel readback, then checks that the full face count and original pixel coverage return. Restore time includes the idle delay. PASS checks rendering and restoration, with no minimum FPS requirement.

| Canvas run | First full frame | Navigation FPS | Full detail restored |
| --- | ---: | ---: | ---: |
| 1 | 17.924 s | 26.58 | 4.257 s |
| 2 | 20.436 s | 25.05 | 5.238 s |
| 3 | 13.787 s | 23.69 | 3.845 s |

All three runs displayed 1,000,000 shells before and after navigation. **Median navigation speed was 25.05 FPS at 6,001 faces** (one changed shell plus 6,000 context shells). The 30 FPS goal remains unverified on a CAE workstation. These measurements used headless Qt WebEngine on Linux x86-64, Intel Xeon Platinum 8573C, a 990 × 359 canvas, GPU disabled and a 4 GiB JavaScript heap setting. Browser memory requirements and timings will vary with geometry, display size and the proportion of changes.

A separate software OpenGL ES check replayed the viewer's packed buffers and shaders with Mesa llvmpipe. It drew 2,000,000 triangles at full detail, 24,002 in motion and 2,000,000 again. Reversing an X cut switched the pickable side. This is a shader and buffer check only. Browser WebGL performance and hardware GPU frame rates were not measured.

## How much of my deck is covered?

```sh
dynadiff --list-keywords CONTACT
dynadiff --list-keywords > keyword-index.txt
dynadiff baseline.k revised.key --tol 0.001 --json --coverage --strict > changes.json
```

The keyword catalog includes **3,621 names** across dedicated readers, field layouts and presence-only flags. This counts aliases, option variants and directives. It is an inventory, not a count of verified solver implementations. See [keyword coverage](COVERAGE.md) for matching rules and limits.

| Report mode | Comparison |
| --- | --- |
| Core | Dedicated reader for mesh, part, curve, material, weld and include data |
| Keyed | Field layout with ID, node pair, target/DOF or another explicit key |
| Layout | Named fields or presence flags matched by occurrence within that keyword |
| Text | Unrecognized or unmapped block compared by data line, preserving internal spacing |

**Check the coverage before accepting a comparison.** A field label can be inaccurate if an optional record is omitted or a different solver release uses another layout. Strict mode returns 2 on text fallback. It does not certify solver equivalence.

JSON `changes` contains entity identifiers, source locations, status and field values ordered as `[before, after]`. Missing values appear as null. Modified membership lists show only removals and additions. The `audit` object records keyword counts, fallback reasons and include hierarchy separately for both decks. The legacy `skipped` key counts blocks skipped by field parsing. Starting in 0.4, their text changes are also reported.

| Exit | Meaning |
| --- | --- |
| 0 | No differences detected under these comparison rules |
| 1 | Differences detected |
| 2 | Input error or text fallback in strict mode |

## Beam and solid spotwelds

```sh
python -m dynadiff examples/weld-a.k examples/weld-b.k --strict --html weld-review.html
```

The example changes beam 210 at both endpoints and solid 220 at N8. Exit code 1 means differences were found. Open the HTML locally and filter by SPOTWELD_BEAM or SPOTWELD_SOLID.

DynaDiff resolves each element's PID through PART to its material and section after processing includes. A MAT_100 or MAT_SPOTWELD link identifies a weld candidate. The report distinguishes the common beam ELFORM 9 and solid ELFORM 1 combinations from cases requiring section review. See the [LS-DYNA R16 materials reference, MAT_100](https://lsdyna.ansys.com/wp-content/uploads/2025/04/LS-DYNA_Manual_Vol_II_R16.pdf#page=748). No external decks were copied.

- Plain ELEMENT_BEAM records and single-line or two-line eight-node ELEMENT_SOLID records are compared by EID. Ordinary elements remain in the results under their original type. Missing part or material links prevent classification. ELFORM alone never identifies a weld.
- Numeric short-format SECTION_BEAM, SECTION_SOLID and MAT_100 records support optional _TITLE. The first MAT100 line and section ELFORM have named fields. Further values are compared by card and slot. Do not rely on positional comparison for blank continuation lines or specialized variants.
- A weld link on either side puts the change in the weld category. JSON includes the classification basis on both sides. Material coefficient changes appear at the material level. Node motion appears under NODE. This is an input comparison, without physical joint validation, clustering of multiple weld elements, or geometric matching across renumbered IDs.

## Data policy and validation

All included input decks are original synthetic fixtures released under MIT. See [provenance and contribution rules](examples/README.md). Use only data you have permission to process. Keep restricted inputs and reports outside the repository.

### One million shell elements per deck

The [phase 5 comparison engine](https://github.com/vsk1729/DynaDiff/commit/e0a8af07d32cd3d7132e44946b12c1f41debb323) compared two original synthetic grids with **1,000,000 quadrilateral shells and 1,002,001 nodes each**. All four runs reported exactly the two planted edits (node 1 Z from 0 to 1 and shell 1 PID from 1 to 2), with no skipped blocks.

| Run | Elapsed | Peak process RSS |
| --- | ---: | ---: |
| Compare 1 | 25.363 s | 1,347.0 MiB |
| Compare 2 | 23.983 s | 1,347.0 MiB |
| Compare 3 | 26.138 s | 1,347.1 MiB |
| Compare and write offline HTML | 38.052 s | 1,385.3 MiB |

Median comparison time was **25.363 s**. The separate HTML run wrote 5,355,032 bytes. The 3D preview retained the edited shell and movement vector, showed 12,000 shells and flagged 988,000 omitted shells. The comparison covers the entire grid. Browser rendering and frame rates were not measured.

To reproduce, run the first command three times, then the second once. Use a fresh process each time.

```sh
python tools/benchmark.py --side 1001
python tools/benchmark.py --side 1001 --html
```

The side length counts nodes, so 1,001 nodes across produce 1,000 shell columns. The generator writes temporary decks (106,329,934 bytes combined). Timing starts after generation and includes reading and comparing both files. The HTML run also builds preview geometry and writes a temporary report. Peak RSS covers the entire Python process. Runs used Linux x86-64, CPython 3.12.16, an Intel Xeon Platinum 8573C and memory-backed temporary storage. These sparse edits on a regular grid do not establish performance for mixed vehicle assemblies, large revisions or network storage.

### Earlier grid measurements

Run `python tools/benchmark.py --side 100` for a quick check. The generator creates a pair of temporary grids and verifies the exact two expected edits. The table shows individual Linux runs with Python 3.12 and `--side 1000`. Each deck contains 1,000,000 nodes and 998,001 shells. Both versions detected exactly the two planted changes. Timing excludes grid generation.

| Version | Comparison time | Peak process RSS |
| --- | ---: | ---: |
| 0.3.0 | 104.3 s | 2,845 MiB |
| 0.4.0 | 21.0 s | 1,345 MiB |

Version 0.4.0 caches each relative filename and packs ordinary node and shell records during comparison. Both decks remain in memory. The results describe a regular grid with sparse changes. Performance on real vehicle assemblies and dense edits will vary.

For an optional browser test, install Playwright and its Chromium browser in a development environment and run `python tools/browser_check.py`. The checks cover the tree, picking, layers, automatic rendering, forced Canvas fallback and table filters at 390 and 1100 pixels. Add `--require-webgl` to fail if the automatic path falls back. Software WebGL is sufficient for this check. Wide tables scroll inside the page.

## Interactive report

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
- **Spotwelds** match `*CONSTRAINED_SPOTWELD_ID` by WID on its own line followed by the weld record. Plain `*CONSTRAINED_SPOTWELD` uses an unordered node pair as a string ID. Reversing endpoints changes N1 and N2. Replacing an endpoint on an anonymous weld gives a removal and an addition. Duplicate pairs without IDs are errors. Filtered-force variants and weld failure simulation are outside this release.

## Python API

```python
from dynadiff import compare

report = compare("examples/baseline.k", "examples/modified.k", tol=0.001)
print(report["audit"]["candidate"]["coverage"])
for change in report["changes"]:
    print(change["kind"], change["id"], change["fields"])
```

## Development

Run `python -m unittest discover -s tests -v`. Use synthetic or redistribution-approved fixtures for contributions.

MIT licensed. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY.md) for the MIT-licensed PyDyna metadata.
