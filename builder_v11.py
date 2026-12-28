"""Explicit build inputs. No evidence loading or global operation registration."""

import hashlib
from copy import deepcopy
import json
import exact_json
from decimal import Decimal, localcontext
from pathlib import Path
from equipment import match_line
from evaluator_v03 import evaluate as run_graph, decimal_string

ROOT = Path(__file__).parent
PIN = "6cca5f5ed088b9c61b1d53a5c77ddfe97324a4765455df6a7ed31faa9d2e315f"


def definitions(path=ROOT / "mechanics.json", pin=PIN):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("Mechanics integrity mismatch")
    return json.loads(raw)


class Graph:
    def __init__(self, character, scenario, data):
        self.fixed_inputs = set()
        self.scope, self.operations = "synthetic", None
        self.sources, self.rules = {}, {}
        self.version = data["revision"]
        self.scenario = scenario
        self.context = dict(
            configuration=f"{character['id']}@{character['revision']}",
            window="static",
            weapon=str(character["class_config"].get("weapon") or "unset"),
        )

    def source(self, key, unit, amount, evidence, when=None):
        if key in self.rules or key in self.sources:
            raise ValueError("Duplicate occurrence " + key)
        value = None if amount is None else str(decimal_string(str(amount)))
        self.sources[key] = dict(
            ref=key,
            event=key,
            unit=unit,
            value=value,
            context=self.context,
            evidence=evidence,
            category="theoretical",
            origin=(
                "synthetic"
                if self.scope == "synthetic"
                else (
                    "observed_record" if value is not None else "candidate_requirement"
                )
            ),
            readiness="unknown" if value is None else "available",
            constituents=[key],
        )
        return dict(kind="source", ref=key, event=key, unit=unit, when=when)

    def rule(self, key, unit, links, product=False, places=4):
        if key in self.sources or key in self.rules:
            raise ValueError("Duplicate rule " + key)
        self.rules[key] = dict(
            ref=key,
            event=key,
            unit=unit,
            inputs=links,
            operation="product" if product else "sum",
            bucket="multiplicative" if product else "additive",
            window_policy="none",
            display_places=places,
        )
        return dict(kind="rule", ref=key, event=key, unit=unit)

    def rank(self, name, purchased, grants, table, places=4):
        links = [
            self.source("purchased/" + name, "ranks", purchased, "manual purchase")
        ]
        for key, value, when in grants:
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("Invalid grant")
            links.append(
                self.source("grant/" + key + "/" + name, "ranks", value, key, when)
            )
        rank = self.rule(name + " rank", "ranks", links, places=0)
        key = name + " coefficient"
        coefficient = self.rule(key, "1", [rank], places=places)
        self.rules[key].update(
            operation="rank_lookup", bucket="descriptive", table=table or {}
        )
        return coefficient

    def run(self):
        bundle = dict(
            bundle=self.version,
            scope=self.scope,
            rules=list(self.rules.values()),
            events=[
                dict(ref=k)
                for k in sorted(
                    {r["event"] for r in [*self.sources.values(), *self.rules.values()]}
                )
            ],
        )
        return run_graph(
            bundle,
            dict(
                bundle,
                sources=list(self.sources.values()),
                context=self.context,
                conditions=self.scenario,
                outputs=list(self.rules),
                window=None,
            ),
            operations=self.operations,
        )


def equipped(character):
    seen = set()
    for slot, key in character["assignments"].items():
        if key is None:
            continue
        item = character["equipment"].get(key)
        if not item or item["slot"] != slot:
            raise ValueError("Incompatible assignment at " + slot)
        if item.get("unique"):
            if item["unique"] in seen:
                raise ValueError("Duplicate Unique")
            seen.add(item["unique"])
        yield key, item


def evaluate(character, scenario, mechanics_data, class_implementation=None):
    c, data = character, mechanics_data
    scenario = deepcopy(scenario)
    if (
        type(c["revision"]) is not int
        or c["revision"] < 0
        or not isinstance(c["id"], str)
    ):
        raise ValueError("Invalid character identity")
    if (
        c["schema"] != 1
        or data["schema"] != 1
        or c["client"] != data["client"]
        or c["mechanics"] != data["revision"]
        or (
            data["reference"] != data["client"]
            and data.get("qualification")
            != [c["client"], data["reference"], "provisional"]
            or not data.get("applicability")
        )
    ):
        raise ValueError("Incompatible schema, client or reference")
    # The comparison contract includes the class even when no rules are available.
    info = dict(
        character=c["id"],
        revision=c["revision"],
        client=c["client"],
        scenario=scenario,
        reference=data["reference"],
        mechanics=data["revision"],
        source=data["source"],
    )
    info.update(
        applicability=data["applicability"], qualification=data.get("qualification")
    )
    info["class"] = c["class"]
    info["data_digest"] = hashlib.sha256(
        json.dumps(data, sort_keys=True).encode()
    ).hexdigest()
    info["configuration_digest"] = hashlib.sha256(
        exact_json.dumps(c, sort_keys=True).encode()
    ).hexdigest()
    info["parent"] = c.get("parent")
    info["previous"] = c.get("previous")
    info["inventory_digest"] = c.get("inventory_digest")
    if "release" in data:
        info["mechanics_release"] = data["release"]
    plugin = class_implementation
    if plugin and plugin.key != c["class"]:
        raise ValueError("Wrong class implementation")
    if not isinstance(scenario, dict) or scenario != c["scenario"]:
        raise ValueError("Draft scenario mismatch")
    info["scenario"] = dict(
        inputs=scenario,
        conditions=c.get("conditions", {}),
        difficulty=c.get("difficulty"),
        environment=c.get("environment"),
    )
    info["assumptions"] = (
        "Fixed inputs. No performance ranking, validated prediction or sustain inference."
    )
    graph = Graph(c, scenario, data)
    warnings = []
    unsupported = set(c["assignments"]) - set(data["slots"])
    if unsupported:
        if "imported_from" not in c or any(c["assignments"][k] is not None for k in unsupported):
            raise ValueError("Unsupported equipment slot")
        warnings.extend("Unsupported empty slot: " + slot for slot in sorted(unsupported))
    if "stats" in data:
        warnings.extend(shared(graph, c, scenario, data))
    finish = None
    if plugin and c["class"] in data["classes"]:
        finish = plugin.emit(graph, c, data, warnings)
    else:
        warnings.append("Class mechanics unsupported for " + c["class"])
    info["measurements"] = getattr(graph, "measurements", "none")
    result = graph.run()
    if finish:
        result.update(finish(result))
    for key, rule in graph.rules.items():
        result["results"][key]["operation"] = rule["operation"]
    for label, description in result.get("outputs", {}).items():
        key = description["rule"]
        node = result["results"].get(key)
        if node is None:
            source = result["sources"][key]
            node = dict(
                value=source["value"],
                unit=source["unit"],
                operation="source",
                status="ready" if source["value"] is not None else "held",
                holds=(
                    []
                    if source["value"] is not None
                    else [dict(ref=key, reason="source unavailable")]
                ),
            )
            result["results"][key] = node
            result["forward"][key] = []
        node.setdefault("labels", []).append(label)
        node.update(basis=description["basis"], qualification=description["status"])
    # Carry fixed probabilities and clocks along the same typed edges used for inspection.
    pending = list(graph.fixed_inputs)
    affected = set()
    while pending:
        ref = pending.pop()
        if ref not in affected:
            affected.add(ref)
            pending.extend(
                edge["rule"]
                for edge in result["reverse"].get(ref, [])
                if edge["status"] != "inactive"
            )
    for ref in affected & result["results"].keys():
        result["results"][ref]["fixed_context"] = True
    # Emitters may retain nested draft or pack references in diagnostics.
    # Transfer ownership of the complete receipt, including extension fields.
    return deepcopy(dict(result, metadata=info, unsupported=warnings, status="Experimental"))


def shared(graph, c, scenario, data):
    if not all(
        k.strip() and (v is None or type(v) is bool) for k, v in scenario.items()
    ):
        raise ValueError("Use true, false or null for conditions")
    for key in (
        "base",
        "skills",
        "class_config",
        "equipment",
        "assignments",
        "paragon",
    ):
        if not isinstance(c[key], dict):
            raise ValueError(key + " must be an object")
    items = dict(equipped(c))
    warnings = []
    for key, item in c["equipment"].items():
        if item.get("slot") not in data["slots"]:
            if "imported_from" not in c or key in items:
                raise ValueError("Unsupported equipment slot")
            warnings.append(f"Unequipped {key}: unsupported slot {item['slot']}. Item retained.")
    effects = [("item/" + k, v) for k, v in items.items()]
    effects += [("node/" + k, v) for k, v in c["paragon"].items()]
    for key, effect in [("base", {"stats": c["base"]}), *effects]:
        if "when" in effect and (
            not isinstance(effect["when"], str) or not effect["when"].strip()
        ):
            raise ValueError("Invalid condition")
        for stat in effect["stats"].keys() | effect.get("lines", {}).keys():
            if stat not in data["stats"]:
                warnings.append(f"{key} / {stat} has no definition")
    for stat, unit in data["stats"].items():
        links = [graph.source("base/" + stat, unit, c["base"].get(stat), "manual base")]
        for key, effect in effects:
            if stat in effect.get("lines", {}):
                if stat in effect["stats"]:
                    raise ValueError("Duplicate stat and tooltip entry")
                raw = effect["lines"][stat]
                value = match_line(raw, stat, unit)
                if value is None:
                    warnings.append(key + " unmatched line for " + stat)
                links.append(
                    graph.source(
                        key + "/" + stat, unit, value, {"raw": raw}, effect.get("when")
                    )
                )
            elif stat in effect["stats"]:
                links.append(
                    graph.source(
                        key + "/" + stat,
                        unit,
                        effect["stats"][stat],
                        key,
                        effect.get("when"),
                    )
                )
        graph.rule(stat, unit, links)
    if "Strength" in graph.rules and "Armor" in graph.rules:
        scale = graph.source(
            "conversion", "1", data.get("armor_per_strength"), "armor_per_strength"
        )

        def link(key):
            return dict(kind="rule", ref=key, event=key, unit="points")

        derived = graph.rule(
            "Armor from Strength", "points", [link("Strength"), scale], True
        )
        graph.rule("Partial Armor", "points", [link("Armor"), derived])
    else:
        warnings.append("Partial Armor needs Strength and Armor definitions")
    return warnings


def compare(before, after):
    a, b = before["metadata"], after["metadata"]
    if any(
        a[k] != b[k]
        for k in (
            "mechanics",
            "data_digest",
            "client",
            "reference",
            "class",
            "scenario",
        )
    ):
        raise ValueError("Incompatible class, scenario or versions")
    changes = {}
    for key in before["results"].keys() | after["results"].keys():
        left, right = (x["results"].get(key, {}) for x in (before, after))
        if left.get("unit") != right.get("unit") or None in (
            left.get("value"),
            right.get("value"),
        ):
            changes[key] = {"held": "missing or incompatible output"}
            continue
        if a["configuration_digest"] != b["configuration_digest"] and (
            left.get("fixed_context")
            or right.get("fixed_context")
            or left.get("unit")
            in {"damage/s", "fury/s", "events/s", "hits/s", "seconds"}
            or any(
                term in label.lower()
                for label in left.get("labels", [])
                for term in ("weighted", "expected", "measured", "sustain", "depletion")
            )
        ):
            changes[key] = {
                "held": "Reconfirm build-dependent clocks and probabilities"
            }
            continue
        with localcontext() as ctx:
            ctx.prec = 50
            old, new = Decimal(left["value"]), Decimal(right["value"])
            changes[key] = dict(
                before=str(old),
                after=str(new),
                delta=str(new - old),
                percent=str((new - old) * 100 / old) if old else None,
            )
    for key, change in changes.items():
        old = {e["ref"] for e in before["forward"].get(key, [])}
        new = {e["ref"] for e in after["forward"].get(key, [])}
        if old != new:
            change.update(removed=sorted(old - new), added=sorted(new - old))
    return changes
