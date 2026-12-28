"""Synthetic subset of the builder's purchased + granted rank and card paths."""

from builder_v11 import equipped
from exact_json import ordered_range


class Barbarian:
    key = "Barbarian"

    def emit(self, g, c, data, warnings):
        rules = data["classes"][self.key]
        items = dict(equipped(c))
        if "skill_budget" in c and (
            type(c["skill_budget"]) is not int
            or sum(x for x in c["skills"].values() if type(x) is int)
            > c["skill_budget"]
        ):
            raise ValueError("Skill budget exceeded")
        grants_by_owner = [
            *items.items(),
            *[("node/" + key, node) for key, node in c["paragon"].items()],
        ]
        warnings.append(
            "Technique effects, Expertise, resource and combat predictions unavailable in demo"
        )
        for name in c["skills"].keys() - rules["skills"].keys():
            warnings.append("Unsupported skill " + name)
        for name, spec in rules["skills"].items():
            rank = c["skills"].get(name)
            if rank is not None and (
                type(rank) is not int or not 0 <= rank <= spec["max"]
            ):
                raise ValueError("Invalid purchased rank")
            grants = [
                (key, item["grants"][name], item.get("when"))
                for key, item in grants_by_owner
                if name in item.get("grants", {})
            ]
            g.rank(name, rank, grants, spec.get("table"))
        for key, item in grants_by_owner:
            for grant in item.get("grants", {}).keys() - rules["skills"].keys():
                warnings.append("Unsupported grant " + grant + " on " + key)
        slot = c["class_config"].get("weapon")
        weapon = (
            items.get(c["assignments"].get(slot))
            if slot in rules["weapon_slots"]
            else None
        )
        bounds = weapon.get("range") if weapon else None
        if bounds is not None and not ordered_range(bounds):
            raise ValueError("Invalid card range")
        g.rule(
            "Card midpoint",
            "damage",
            [
                g.source(
                    "weapon/" + side,
                    "damage",
                    bounds[i] if bounds else None,
                    {"slot": slot, "item": c["assignments"].get(slot)},
                    weapon.get("when") if weapon else None,
                )
                for i, side in enumerate(("minimum", "maximum"))
            ],
        )
        g.rules["Card midpoint"]["operation"] = "mean"
        g.rules["Card midpoint"]["bucket"] = "descriptive"
        for name in rules["skills"]:
            links = [
                dict(kind="rule", ref=k, event=k, unit=u)
                for k, u in [("Card midpoint", "damage"), (name + " coefficient", "1")]
            ]
            g.rule(name + " card illustration", "damage", links, True)
