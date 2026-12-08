"""Configuration loading.

A config is a nested dict loaded from YAML. A file may `extends:` another file,
and callers can apply dotted overrides such as {"cleaning.outlier_rule": "none"}.
That is how each ablation flips exactly one data decision.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    parent = data.pop("extends", None)
    if parent:
        data = _deep_merge(_load_yaml(path.parent / parent), data)
    return data


class Config(dict):
    """A dict with helpers for dotted access, overrides and resolved paths."""

    def get_path(self, dotted: str, default: Any = None) -> Any:
        node: Any = self
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def with_overrides(self, overrides: dict[str, Any] | None) -> Config:
        data = copy.deepcopy(dict(self))
        for dotted, value in (overrides or {}).items():
            node = data
            parts = dotted.split(".")
            for part in parts[:-1]:
                node = node.setdefault(part, {})
            node[parts[-1]] = value
        return Config(data)

    def path(self, key: str) -> Path:
        """Resolve one of the `paths:` entries relative to the project root."""
        p = Path(self["paths"][key])
        return p if p.is_absolute() else PROJECT_ROOT / p

    def raw_file(self, key: str) -> Path:
        return self.path("raw") / self["sources"]["files"][key]

    def fingerprint(self, *sections: str) -> str:
        """Short hash of selected sections, used to cache intermediate results."""
        payload = {s: self.get(s) for s in sections} if sections else dict(self)
        blob = json.dumps(payload, sort_keys=True, default=str).encode()
        return hashlib.sha1(blob).hexdigest()[:10]


def load_config(name_or_path: str | Path = "base", overrides: dict[str, Any] | None = None) -> Config:
    path = Path(name_or_path)
    if not path.suffix:
        path = PROJECT_ROOT / "configs" / f"{name_or_path}.yaml"
    elif not path.is_absolute():
        path = PROJECT_ROOT / path
    return Config(_load_yaml(path)).with_overrides(overrides)
