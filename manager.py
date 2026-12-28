"""Append-only local revisions. The server serializes writes."""

from copy import deepcopy
import exact_json
from uuid import uuid4
from pathlib import Path


class Store:
    def __init__(self, folder, seeds):
        self.path = Path(folder) / "characters.json"
        self.seeds = deepcopy(seeds)

    def history(self):
        return deepcopy(self.seeds) + (
            exact_json.loads(self.path.read_text("utf8")) if self.path.exists() else []
        )

    @staticmethod
    def fresh_id(history):
        used = {r["id"] for r in history}
        while True:
            identity = uuid4().hex
            if identity not in used:
                return identity

    def save(self, draft, action, *, validate_record=None):
        history = self.history()
        current = [r for r in history if r["id"] == draft["id"]]
        if action == "new":
            record = dict(draft, id=self.fresh_id(history), revision=1)
            record.pop("parent", None)
        else:
            if not current or draft["revision"] not in [r["revision"] for r in current]:
                raise ValueError("Unknown revision")
            if action == "copy":
                record = dict(
                    draft,
                    id=self.fresh_id(history),
                    revision=1,
                    parent=[draft["id"], draft["revision"]],
                )
            elif action == "save" and draft["revision"] == current[-1]["revision"]:
                record = dict(draft, revision=draft["revision"] + 1)
                record.pop("parent", None)
                if "parent" in current[-1]:
                    record["parent"] = current[-1]["parent"]
            else:
                raise ValueError("Stale revision. Save as a copy.")
        if action == "save" and current[-1].get("locked"):
            raise ValueError("Copy the immutable original before saving")
        record.pop("locked", None)
        if action == "save":
            record["previous"] = [draft["id"], draft["revision"]]
        else:
            record.pop("previous", None)
        if validate_record is not None:
            validate_record(record)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(
            exact_json.dumps(history[len(self.seeds) :] + [record]), "utf8"
        )
        tmp.replace(self.path)
        return deepcopy(record)
