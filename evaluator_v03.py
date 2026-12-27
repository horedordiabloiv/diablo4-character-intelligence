"""Successor candidate evaluator: retains V0.1 checks; adds typed arithmetic only."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from functools import cache


CATEGORIES = {"observed", "theoretical", "measured", "verified"}


def decimal_string(value):
    if not isinstance(value, str):
        raise ValueError("numeric inputs must be decimal strings")
    try:
        number = Decimal(value)
    except InvalidOperation as error:
        raise ValueError("invalid decimal string") from error
    if not number.is_finite():
        raise ValueError("nonfinite decimal")
    return number


def index(records, key):
    indexed = {}
    for record in records:
        identity = record[key]
        if identity in indexed:
            raise ValueError(f"duplicate identity: {identity}")
        indexed[identity] = record
    return indexed


def resource_window_holds(bounds):
    duration = decimal_string(bounds["duration_seconds"])
    cap = decimal_string(bounds["resource_cap"])
    starting = decimal_string(bounds["start_resource"])
    ending = decimal_string(bounds["end_resource"])
    thresholds = [decimal_string(value) for value in bounds["thresholds"]]
    if duration <= 0 or cap <= 0 or not 0 <= starting <= cap or not 0 <= ending <= cap:
        raise ValueError("invalid timing or resource window")
    if thresholds != sorted(set(thresholds)) or any(not 0 < value < cap for value in thresholds):
        raise ValueError("invalid resource thresholds")
    window_holds = []
    if starting in (0, cap) or ending in (0, cap):
        window_holds.append("resource endpoint at cap or floor")
    if any(min(starting, ending) <= value <= max(starting, ending) for value in thresholds):
        window_holds.append("resource threshold reached or crossed")
    flags = [bounds["cap_contact"], bounds["threshold_contact"]]
    if any(flag is not False and flag is not True and flag is not None for flag in flags):
        raise ValueError("invalid resource contact flag")
    if flags != [False, False]:
        window_holds.append("cap or threshold contact present or unknown")
    return window_holds


def evaluate(bundle, scenario, *, operations=None):
    contracts, compute, permitted = operations or ({}, {}, set())
    scope = scenario.get("scope")
    if scope not in {"synthetic", "static_card_candidate", "observed_subtotal_candidate"} or bundle.get("scope") != scope:
        raise ValueError("unsupported or mismatched scope")
    static = scope != "synthetic"
    if scenario["bundle"] != bundle["bundle"]:
        raise ValueError("rule bundle revision mismatch")
    events = index(bundle["events"], "ref")
    rules = index(bundle["rules"], "ref")
    sources = index(scenario["sources"], "ref")
    context = scenario["context"]
    for field in ("configuration", "window", "weapon"):
        if not isinstance(context[field], str) or not context[field]:
            raise ValueError(f"missing context pin: {field}")
    bounds = scenario["window"]
    if static and (bounds is not None or not context.get("environment")):
        raise ValueError("static scope requires an environment pin and no combat window")
    window_holds = ["static card inputs provide no combat window"] if static else (resource_window_holds(bounds) if bounds is not None else ["no resource window"])
    active = set()
    direct = {}
    reverse = {}

    for source in sources.values():
        if (source["category"] not in CATEGORIES or source["origin"] not in ({"observed_record", "candidate_requirement"} if static else {"synthetic"})
                or (source["origin"] == "candidate_requirement" and
                    (source["readiness"] == "available" or source["value"] is not None))
                or source["event"] not in events
                or source["readiness"] not in {"available", "locked", "unknown"}
                or not source["evidence"] or not source["constituents"]
                or any(not isinstance(item, str) or not item for item in source["constituents"])):
            raise ValueError("invalid source provenance")
        if source["value"] is not None:
            decimal_string(source["value"])

    @cache
    def run(ref):
        rule = rules[ref]
        if ref in active:
            raise ValueError(f"dependency cycle at {ref}")
        active.add(ref)
        if rule["event"] not in events or not rule["inputs"]:
            raise ValueError("rule event or inputs malformed")
        if rule["bucket"] not in {"additive", "multiplicative", "identity", "descriptive"}:
            raise ValueError("unknown stacking classification")

        holds, values, lineage, rows = [], [], [], []
        if rule["window_policy"] not in {"none", "uncapped_no_threshold"}:
            raise ValueError("unknown window policy")
        if static and rule.get("requires_combat_evidence", False):
            holds.append({"ref": ref, "reason": "read-only noncombat scope cannot evaluate combat outputs"})
        if rule["window_policy"] == "uncapped_no_threshold":
            holds.extend({"ref": ref, "reason": reason} for reason in window_holds)
        keys = set()
        for binding in rule["inputs"]:
            kind, target = binding["kind"], binding["ref"]
            if (kind, target) in keys:
                raise ValueError(f"duplicate input binding in {ref}")
            keys.add((kind, target))
            when = binding.get("when")
            if when is not None and (not isinstance(when, str) or not when.strip()):
                raise ValueError("Malformed condition key")
            state = scenario["conditions"].get(when) if when else True
            if state is not True and state is not False and state is not None:
                raise ValueError("condition states must be true, false or null")
            record = sources.get(target) if kind == "source" else rules.get(target) if kind == "rule" else None
            row = {"kind": kind, "ref": target, "expected_event": binding["event"],
                   "expected_unit": binding["unit"], "condition": when, "condition_state": state,
                   "source_category": record.get("category") if record else None,
                   "evidence": record.get("evidence") if record else None}
            reason = None
            if record is None:
                reason = "missing or stale revision"
            elif kind == "source" and record["context"] != context:
                reason = "configuration, window or weapon mismatch"
            elif record["event"] != binding["event"] or record["unit"] != binding["unit"]:
                reason = "event or unit mismatch"
            elif state is None:
                reason = "condition unknown"
            elif state is False:
                row.update(status="inactive", reason="condition false")
            elif kind == "source" and record["readiness"] != "available":
                reason = "source " + record["readiness"]
            elif kind == "rule":
                dependency = run(target)
                if dependency["status"] != "ready":
                    reason = "dependency held"
                else:
                    values.append(dependency["_value"])
                    lineage.extend(dependency["lineage"])
            elif record["value"] is None:
                reason = "source value unknown"
            else:
                values.append(decimal_string(record["value"]))
                lineage.append(record["constituents"])
            if reason:
                holds.append({"ref": target, "reason": reason})
            row["status"] = "held" if reason else row.get("status", "included")
            rows.append(row)
            direct.setdefault(ref, []).append(row)
            reverse.setdefault(target, []).append({"rule": ref, **row})

        physical = [item for occurrence in lineage for item in occurrence]
        if len(set(physical)) != len(physical):
            holds.append({"ref": ref, "reason": "overlapping constituent occurrences"})
        operation = rule["operation"]
        if scope == "observed_subtotal_candidate" and operation not in permitted:
            raise ValueError("operation outside observed subtotal scope")
        units = [binding["unit"] for binding in rule["inputs"]]
        if operation == "sum":
            if rule["bucket"] != "additive" or any(unit != rule["unit"] for unit in units):
                raise ValueError("invalid additive unit contract")
        elif operation == "product":
            dimensional = [unit for unit in units if unit != "1"]
            expected = [] if rule["unit"] == "1" else [rule["unit"]]
            if rule["bucket"] != "multiplicative" or dimensional != expected:
                raise ValueError("invalid multiplicative unit contract")
        elif operation == "rank_lookup":
            if units != ["ranks"] or rule["unit"] != "1" or rule["bucket"] != "descriptive":
                raise ValueError("Invalid rank lookup")
            if values:
                index = str(int(values[0]))
                entry = rule["table"].get(index)
                rows[0]["index"] = index
                reverse[rows[0]["ref"]][-1]["index"] = index
                if entry is None:
                    holds.append({"ref": ref, "reason": "missing coefficient at rank " + index})
                else:
                    values = [decimal_string(str(entry))]
        elif operation == "mean":
            if rule["bucket"] != "descriptive" or units != [rule["unit"]] * 2:
                raise ValueError("invalid range midpoint contract")
            if len(values) != 2 or not 0 <= values[0] <= values[1]:
                holds.append({"ref": ref, "reason": "range endpoints unavailable or invalid"})
        elif operation == "per_hit_times_attacks_per_second":
            if rule["bucket"] != "descriptive" or units != ["damage/hit", "attacks/s"] or rule["unit"] != "damage/s":
                raise ValueError("invalid card rate unit contract")
            if len(values) != 2 or values[1] <= 0:
                holds.append({"ref": ref, "reason": "positive card APS required"})
        elif operation == "direct_hit_times_effective_rate":
            if (rule["bucket"] != "multiplicative"
                    or units != ["damage/hit", "hits/s", "1"] or rule["unit"] != "damage/s"):
                raise ValueError("invalid direct damage rate unit contract")
        elif operation in contracts:
            expected, output, allowed = contracts[operation]
            if tuple(units) != expected or rule["unit"] != output or rule["bucket"] != "descriptive":
                raise ValueError("invalid typed arithmetic contract: " + operation)
            if len(values) == len(units) and not allowed(values):
                holds.append({"ref": ref, "reason": "invalid numeric domain for " + operation})
            if len(values) != len(units):
                holds.append({"ref": ref, "reason": "all typed operands required"})
        elif operation != "identity" or rule["bucket"] != "identity" or units != [rule["unit"]]:
            raise ValueError("invalid identity unit contract")
        if not values or (operation == "product" and any(
                row["status"] == "inactive" and row["expected_unit"] != "1" for row in rows)):
            holds.append({"ref": ref, "reason": "no applicable numeric basis"})
        value = None
        if not holds:
            with localcontext() as ctx:
                ctx.prec = 50
                if operation in {"product", "per_hit_times_attacks_per_second", "direct_hit_times_effective_rate"}:
                    value = Decimal(1)
                    for factor in values:
                        value *= factor
                elif operation in contracts:
                    value = compute[operation](values)
                else:
                    value = sum(values, Decimal(0))
                    if operation == "mean":
                        value /= len(values)
        active.remove(ref)
        return {"status": "held" if holds else "ready", "_value": value,
                "event": rule["event"], "unit": rule["unit"],
                "category": "theoretical", "holds": holds, "lineage": lineage}

    if len(set(scenario["outputs"])) != len(scenario["outputs"]):
        raise ValueError("duplicate requested output")
    results = {}
    for ref in scenario["outputs"]:
        if ref not in rules:
            raise ValueError("requested rule revision unavailable")
        result = run(ref).copy()
        value = result.pop("_value")
        places = rules[ref]["display_places"]
        if type(places) is not int or not 0 <= places <= 18:
            raise ValueError("invalid presentation precision")
        with localcontext() as ctx:
            ctx.prec = 50
            result["value"] = None if value is None else format(
                value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN), "f")
        results[ref] = result
    return {"bundle": bundle["bundle"], "context": context, "results": results,
            "forward": direct, "reverse": reverse, "sources": sources, "window": bounds}
