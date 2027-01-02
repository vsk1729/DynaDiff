# Example provenance

All keyword files under this folder were written from scratch for DynaDiff and are distributed under the [repository MIT license](../LICENSE). They contain invented values for software comparison tests. They contain no imported geometry, vehicle data, material calibrations or solver test decks.

| Files | Origin and purpose |
| --- | --- |
| baseline.k, modified.k | Original four-node patch. One corner, part MID and section change. |
| rail-a.k, rail-b.k, rail-nodes.k | Original seven-node comparison fixture for MAT24, curve, thickness and constrained weld changes. |
| weld-a.k, weld-b.k, weld-links.k | Original nine-node fixture for two connectivity edits using illustrative MAT100 links. |
| crash/base.k, crash/revised.k, crash/structure.k | Original partial impact setup for comparing controls, output requests, contact, rigid links, damage, sets, initial conditions and belt geometry. |
| localization_demo.py | Original MIT generator of a synthetic 78-element rail using the DynaDiff investigation properties, changed node, messages and energy fixtures. For visualization only. |
| investigation/base and investigation/revised (model.k, messag, d3hsp, matsum) | Original MIT synthetic fragments reusing the brick geometry from the DynaDiff solid-beam fixture. Invented logs, property changes and energy histories for investigation tests. No external solver output. |
| gates/limits.json and gates/{reference,revision,aborted}/{glstat,messag} | Original MIT synthetic ASCII fixtures with invented thresholds and messages for PASS, WARN and FAIL. No solver data or recommended engineering limits. |
| variant_demo.py | Original MIT synthetic triangular acceleration and section force pulses for ranking, trade-off and short coverage tests. No solver or vehicle data. |
| pulse_demo.py | Original MIT generator of mathematical acceleration pulses with invented timing, amplitude and node ID. No imported data. |
| histories/base and histories/revised (nodout, rcforc, secforc) | Original MIT synthetic triangular pulses with invented IDs, sample times and values. No solver data. |
| results/base/glstat, results/base/matsum, results/revised/glstat, results/revised/matsum | Original MIT synthetic ASCII histories generated from mathematical curves with invented IDs, labels and values. No commercial model or solver output. |
| diagnostics/base/d3hsp, diagnostics/base/messag, diagnostics/revised/d3hsp, diagnostics/revised/messag | Original MIT synthetic text fixtures. Codes, entities, values and message wording are invented for parser tests. No real solver output or engineering data. |
| contact-penetration/base.k, contact-penetration/revised.k, contact-penetration/assembly.k | Original MIT example reusing the synthetic penetration panel with invented set, exclusion and thickness edits. |
| penetration/base.k, penetration/revised.k | Original MIT synthetic separated shell pairs with invented spacing edits and an interior crossing. |
| deviation/base.k, deviation/revised.k | Original MIT synthetic tapered shell panel with invented rotations, a quad-to-triangle remesh and local offsets. |
| alignment/base.k, alignment/revised.k | Original MIT synthetic gusset and flange with invented rotations, offsets, remeshing and MID edit. |
| failure/base.k, failure/revised.k, failure/assembly.k | Original MIT synthetic two-strip shell fixture with invented damage curves and erosion inputs. |
| solid-beam/base.k, solid-beam/revised.k, solid-beam/mesh.k | Original MIT synthetic brick, tetrahedron and beam fragments with invented node edits for geometric screening. |
| ties/base.k, ties/revised.k, ties/assembly.k | Original MIT shell patches with invented MAT100 beam welds, a changed tie set, gap and target PID. |
| restraints/base.k, restraints/revised.k, restraints/setup.k | Original MIT comparison fragments with invented landmark coordinates, belt geometry, pretensioner settings and airbag curve. No commercial dummy data. |
| parameters/base.k, parameters/revised.k, parameters/patch.k | Original MIT synthetic numeric parameters and a shell patch with invented thickness, material and force expressions. |
| includes/base/*.k and includes/revised/*.k | Original MIT synthetic bracket assembly with a relocated section, nested material and edited failure strain. |
| loads/base.k, loads/revised.k, loads/setup.k | Original MIT synthetic supports, velocity, wall, load and motion inputs with a shared node set and curve. |
| risk/base.k, risk/revised.k, risk/assembly.k | Original MIT shell patches with invented thickness, failure, contact, weld, shape and timestep edits for priority scoring. |
| matching/base.k, matching/revised.k | Original MIT shell patches with swapped IDs, coincident spare nodes, a reversed face and a material reassignment. |
| integrity/base.k, integrity/revised.k, integrity/assembly.k | Original MIT patches with an intentionally removed bridge, duplicate connectivity, orphan nodes, missing definitions and a repaired node set. |
| timestep/base.k, timestep/revised.k, timestep/patches.k | Original MIT synthetic shell patches with invented elastic constants, a shorter bracket and a changed mass-scaling target. |
| quality/base.k, quality/revised.k, quality/patches.k | Original MIT triangle and quad patches with invented coordinate edits for geometric regression tests. |
| contacts/base.k, contacts/revised.k, contacts/assembly.k | Original MIT comparison of invented part sets and contact inputs with a shared contact definition. |
| connectivity/base.k, connectivity/revised.k, connectivity/stack.k | Original MIT two-patch assembly with invented beam and constraint links, host PID reassignment and duplicate connectivity. |
| materials/base.k, materials/revised.k | Original MIT material fragments with invented inline and linked MAT24 hardening and rate data. |
| impact/base.k, impact/revised.k, impact/assembly.k | Original MIT hat rail adapted from view/base.k with invented properties, sets, a contact and a support for reference tracing. |
| view/base.k, view/revised.k | Original synthetic hat rail mesh with moved nodes, a replaced bracket and a section thickness edit. |

The inline test fragments in tests/ and the grids created by tools/benchmark.py are also original and MIT licensed. The examples are intentionally incomplete solver inputs. Do not use their numerical values for design decisions.

## Rules for contributors

- Prefer original synthetic data. Never upload employer, customer or restricted project files, including renamed or anonymized excerpts.
- Accept third-party data only after verifying explicit rights for the intended use, modification and redistribution. Public access alone does not establish permission. Record the original URL, author, version, license, attribution and changes here before adding any files. Keep required notices alongside the data. If rights are unclear, leave it out.
- Register every tracked deck in SHA256SUMS with its repository-relative path. Hash the UTF-8 bytes with LF line endings. Review the provenance and content before updating a digest. The test checks inventory and changes, not ownership.
- Do not include real comparison reports or solver output in commits. They can disclose source paths and engineering data.
