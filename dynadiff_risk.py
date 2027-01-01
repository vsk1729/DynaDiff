"""Explainable change-review priorities. Scores are policy choices, not probabilities."""
from math import isclose, isfinite

# Stable rule ID -> review area, priority, reason, suggested engineering check.
RULES = {
    "reference": ("Integrity", 100, "New missing references", "Resolve the target IDs and check include coverage."),
    "split": ("Integrity", 90, "Shared-node component split", "Inspect the removed connections, ties and welds."),
    "duplicate": ("Integrity", 75, "New duplicate connectivity", "Check for overlapping elements or intended layers."),
    "orphan": ("Integrity", 35, "New mesh orphans", "Check sensor and constraint use before deleting nodes."),
    "quality": ("Mesh quality", 85, "Newly failing shells", "Inspect the new checks and project quality limits."),
    "quality_added": ("Mesh quality", 80, "Added failing shells", "Review the new mesh before submission."),
    "degraded": ("Mesh quality", 35, "Passing shells deteriorated", "Inspect the largest geometric changes."),
    "contact_removed": ("Contacts", 95, "Contact removed", "Check for a replacement interaction or ID change."),
    "contact_loss": ("Contacts", 90, "Contact membership lost", "Verify the removed members and alternate interactions."),
    "contact_edit": ("Contacts", 70, "Contact inputs changed", "Review membership, friction and penalty settings."),
    "weld_removed": ("Welds", 95, "Weld removed or reclassified", "Check joint continuity and ID changes."),
    "weld_link": ("Welds", 85, "Weld connectivity or flags changed", "Inspect endpoints, host parts and tied connections."),
    "weld_edit": ("Welds", 60, "Other weld changes", "Review strength, section and placement."),
    "material_removed": ("Materials", 90, "Material definition removed", "Verify replacement material assignments."),
    "failure": ("Materials", 85, "Failure or damage inputs changed", "Check calibration, failure criteria and units."),
    "material": ("Materials", 70, "Material or MID changed", "Check elastic and plastic properties and part assignments."),
    "curve": ("Materials", 75, "Linked material curve changed", "Compare curve shapes, units and rate dependence."),
    "section": ("Thickness", 65, "Shell thickness or section assignment changed", "Review affected PIDs and nominal gauge."),
    "gauge": ("Thickness", 80, "Thickness changed by at least 10%", "Confirm gauge and local thickness overrides."),
    "mass_large": ("Mass", 80, "Absolute model mass change at least 5%", "Verify units, density and added mass."),
    "mass": ("Mass", 55, "Absolute model mass change at least 1%", "Check mass deltas by PID."),
    "step_drop": ("Timestep", 80, "Estimated minimum fell by at least 20%", "Inspect the controlling shells and material data."),
    "scaling": ("Timestep", 85, "Shells newly below the scaling target", "Check the target and solver added-mass history."),
    "controls": ("Timestep", 70, "Timestep controls changed", "Review TSSFAC, DT2MS and scaling options."),
}
AREAS = tuple(dict.fromkeys(rule[0] for rule in RULES.values()))
GAUGE = {"t1", "t2", "t3", "t4"}
FAILURE = {"fail", "tfail", "epsf", "ecrit", "efmin", "efmax", "dcrit", "erosion"}


def band(score):
    if score >= 90:
        return "urgent"
    if score >= 70:
        return "high"
    if score >= 40:
        return "medium"
    return "low" if score else "no rule triggered"


def at_least(value, threshold):
    return value > threshold or isclose(value, threshold, rel_tol=1e-12)


def preview(fields):
    def show(value):
        if isinstance(value, (list, tuple)):
            return f"{len(value)} entries"
        return str(value)[:48] if value is not None else "absent"
    return ", ".join(f"{k.upper()} {show(x)} → {show(y)}"
                     for k, (x,y) in list(fields.items())[:3])


def score_changes(report):
    findings, warnings = {}, []

    def add(code, evidence, count=1):
        if not count:
            return
        area, score, reason, action = RULES[code]
        if code not in findings:
            findings[code] = dict(rule=code, area=area, score=score, priority=band(score),
                                  reason=reason, action=action, count=0, examples=[])
        item = findings[code]
        item["count"] += count
        if len(item["examples"]) < 5:
            item["examples"].append(evidence)

    for side, skipped in report["skipped"].items():
        if skipped:
            warnings.append(f"{side} · {sum(skipped.values())} text-only blocks. Check parsing coverage.")
    text_only = set()
    for c in report["changes"]:
        k, status = c["kind"], c["status"]
        fields = {name: pair for name,pair in c["fields"].items() if name not in ("title","heading")}
        if c.get("mode") == "text only":
            text_only.add((k, c["id"]))
            continue
        if not fields:
            continue
        ref = f"{k} {c['id']} · {c['candidate'] or c['baseline']}"
        if k.startswith("MAT_"):
            failure = k.startswith(("MAT_ADD_DAMAGE", "MAT_ADD_EROSION")) or bool(fields.keys() & FAILURE)
            code = "material_removed" if status == "removed" else "failure" if failure else "material"
            relevant = {n:v for n,v in fields.items() if n in FAILURE} or fields
            add(code, f"{ref} · {preview(relevant)}")
        if k == "PART" and status == "modified":
            if "mid" in fields:
                add("material", f"{ref} · {preview({'mid':fields['mid']})}")
            if "secid" in fields:
                add("section", f"{ref} · {preview({'secid':fields['secid']})}")
        if k in ("ELEMENT_SHELL","SECTION_SHELL") and fields.keys() & GAUGE:
            pairs = {n:v for n,v in fields.items() if n in GAUGE}
            large = {n:v for n,v in pairs.items() if all(isinstance(x,(int,float)) for x in v)
                     and v[0] != 0 and at_least(abs(v[1]/v[0]-1), .10)}
            add("gauge" if large else "section", f"{ref} · {preview(large or pairs)}")
        if k == "CONTROL_TIMESTEP":
            add("controls", f"{ref} · {preview(fields)}")

    unresolved = 0
    for mat in report["materials"]:
        if isinstance(mat["mid"], str):
            warnings.append(f"{mat['kind']} {mat['mid']} · verify material ID and curve links.")
            continue
        for role, pair in mat["curves"].items():
            a, b = pair["baseline"], pair["candidate"]
            if any(s and s["warning"] for s in (a,b)):
                unresolved += 1
            if a and b and a["points"] != b["points"]:
                peak = pair["peak"]
                note = f"peak Δ {peak['delta']:.6g} at {peak['x']:.6g}" if peak else "review point lists"
                add("curve", f"MID {mat['mid']} · {role.upper()} · {note}")
    if unresolved:
        warnings.append(f"{unresolved} material curve comparisons have input warnings.")

    contacts = report["contacts"]
    if contacts["lost_pids"] is None:
        warnings.append("Deck-wide contact membership is incomplete or changed domain.")
    for row in contacts["records"]:
        if (row["kind"], row["id"]) in text_only:
            continue
        if row["status"] == "unchanged" or (row["status"] == "modified" and
                set(row["fields"]) == {"heading"} and not set(row["tags"]) - {"review", "unresolved"}):
            continue
        details = []
        for letter, side in row["sides"].items():
            if side and side["lost"]:
                details.append(f"{letter} lost {side['domain']} {side['lost'][:5]}")
        code = ("contact_removed" if row["status"] == "removed" else
                "contact_loss" if details else "contact_edit")
        note = ", ".join(details) or preview(row["fields"]) or ", ".join(row["tags"])
        add(code, f"{row['kind']} {row['id']} · {row['status']} · {note}")

    for row in report["welds"]["records"]:
        if row["status"] == "unchanged":
            continue
        code = ("weld_removed" if row["status"] == "removed" else "weld_link"
                if row["new_flags"] or {"rewired","host PIDs"} & set(row["reasons"]) else "weld_edit")
        add(code, f"{row['kind']} {row['id']} · " + ", ".join([row["status"], *row["reasons"], *row["new_flags"]]))

    integrity = report["integrity"]
    for key, code in (("missing reference","reference"), ("duplicate connectivity","duplicate"),
                      ("mesh orphan","orphan")):
        count = integrity["checks"].get("new", {}).get(key,0)
        example = next((r for r in integrity["records"] if r["status"] == "new" and r["check"] == key), None)
        note = "See full integrity details"
        if example:
            r = example
            note = f"{r['kind']} {r['id']} · {r['candidate']}"
            if r["target"]:
                note += f" · {r['field']} → {r['target']} {r['value']}"
        add(code, note, count)
    if integrity["splits"]:
        split = next(x for x in integrity["topology"] if x["event"] == "split")
        anchor = split["component"]
        add("split", f"{anchor['kind']} {anchor['eid']} → {len(split['related'])} components", integrity["splits"])
    if any(integrity[s]["skipped"].get("unresolved or oversized sets") for s in ("baseline","candidate")):
        warnings.append("Integrity checks skipped unresolved or oversized sets.")

    quality = report["quality"]
    for key, code in (("new failure","quality"), ("added failing","quality_added"), ("degraded","degraded")):
        count = quality["counts"].get(key,0)
        r = next((r for r in quality["records"] if r["status"] == key),None)
        note = "See full shell quality details"
        if r:
            labels = r["new_checks"] or r["candidate"]["failed"] or r["worse"]
            note = f"EID {r['eid']} · PID {r['candidate']['pid']} · {', '.join(labels)}"
        add(code, note, count)
    if quality["counts"].get("unassessed"):
        warnings.append("Some shells could not be evaluated for quality.")

    t = report["timestep"]
    for name in ("baseline","candidate"):
        s = t[name]
        if s["evaluated"] < s["total"]:
            warnings.append(f"{name} · timestep available for {s['evaluated']} of {s['total']} shells.")
        if s["total"]:
            warnings.extend(f"{name} · {note}" for note in s["controls"]["warnings"])
    drop = t["minimum_change_pct"]
    if drop is not None and at_least(-drop,20):
        add("step_drop", f"{drop:.4g}% · candidate EID {t['candidate']['minimum']['eid']}")
    if t["counts"]["newly_below"]:
        r = t["rankings"]["newly_below"][0]
        add("scaling", f"EID {r['eid']} · {r['candidate']['step']:.6g} below "
            f"{t['candidate']['controls']['target']:.6g}", t["counts"]["newly_below"])

    mass = report.get("mass")
    if not mass:
        warnings.append("Mass unscored. Supply --mass-units for both decks.")
    elif mass["partial"] or mass["delta"]["mass_percent"] is None:
        warnings.append("Mass unscored because coverage or the reference mass is incomplete.")
    else:
        change = mass["delta"]["mass_percent"]
        if isfinite(change) and at_least(abs(change),1):
            add("mass_large" if at_least(abs(change),5) else "mass",
                f"{change:+.5g}% · {mass['delta']['mass_kg']:+.6g} kg")

    rows = sorted(findings.values(), key=lambda r:(-r["score"],r["rule"]))
    score = rows[0]["score"] if rows else 0
    areas = {k:max((r["score"] for r in rows if r["area"] == k),default=0) for k in AREAS}
    if not mass or mass["partial"] or mass["delta"]["mass_percent"] is None:
        areas["Mass"] = None
    if not (t["baseline"]["total"] or t["candidate"]["total"]):
        warnings.append("No parsed shells for shell quality or timestep estimates.")
        areas["Mesh quality"] = None
    if not (t["baseline"]["evaluated"] and t["candidate"]["evaluated"]) and not areas["Timestep"]:
        areas["Timestep"] = None
    if not rows and report["changes"]:
        warnings.append("No rule matched the changes. Inspect the full comparison.")
    return dict(policy="review-v1", score=score, priority=band(score), areas=areas,
                warnings=warnings, findings=rows)


def print_risk(review):
    print(f"Engineering review priority {review['score']}/100 · {review['priority']} · highest triggered rule")
    for row in review["findings"]:
        print(f"  {row['score']} {row['area']} · {row['reason']} ({row['count']}) · {row['examples'][0]}")
        print("    ", row["action"])
    for warning in review["warnings"]:
        print("  Review scope ·",warning)
