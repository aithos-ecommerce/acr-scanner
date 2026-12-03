"""The scoring grid, as versioned data.

Each grid lives in a JSON file of this package (``v2.json``, ...). Everything that shows or applies the grid
(the score below, the public scoring.json, the methodology page, the site) is derived from that file.
A change of weights, thresholds or controls is a new file and a new ``methodology_version``.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources

CURRENT = "v2"


@dataclass(frozen=True)
class Control:
    key: str
    pillar: str
    points: int
    title: str
    measures: str
    observed: str


@dataclass(frozen=True)
class Methodology:
    version: str
    grid_version: str
    raw: dict

    @property
    def controls(self) -> list[Control]:
        return [Control(c["key"], p["key"], c["points"], c["title"], c["measures"], c["observed"])
                for p in self.raw["pillars"] for c in p["controls"]]

    @property
    def checks(self) -> dict[str, tuple[str, int, str]]:
        """key -> (pillar, points, title): the shape build_data.py has always used."""
        return {c.key: (c.pillar, c.points, c.title) for c in self.controls}

    @property
    def pillar_max(self) -> dict[str, int]:
        return {p["key"]: p["max_points"] for p in self.raw["pillars"]}

    @property
    def scored_user_agents(self) -> list[str]:
        return list(self.raw["scored_user_agents"])

    @property
    def ai_robot_tokens(self) -> list[str]:
        return list(self.raw["ai_robot_tokens"])

    def grade(self, total: int) -> str:
        for g in self.raw["grades"]:  # highest threshold first
            if total >= g["min_score"]:
                return g["grade"]
        return self.raw["grades"][-1]["grade"]

    def scoring_json(self) -> dict:
        """The public, machine-readable grid (CC BY 4.0), same shape as agentready-dataset/scoring.json."""
        r = self.raw
        return {
            "name": "Agent-Ready Index scoring grid",
            "grid_version": r["grid_version"],
            "total_points": r["total_points"],
            "grades": r["grades"],
            "pillars": r["pillars"],
        }


def _check(raw: dict) -> None:
    pillars = raw["pillars"]
    total = 0
    keys = set()
    for p in pillars:
        s = sum(c["points"] for c in p["controls"])
        if s != p["max_points"]:
            raise ValueError(f"pillar {p['key']}: controls add up to {s}, max_points says {p['max_points']}")
        total += s
        for c in p["controls"]:
            if c["key"] in keys:
                raise ValueError(f"control {c['key']} appears twice")
            keys.add(c["key"])
    if total != raw["total_points"]:
        raise ValueError(f"grid adds up to {total}, total_points says {raw['total_points']}")
    mins = [g["min_score"] for g in raw["grades"]]
    if mins != sorted(mins, reverse=True) or mins[-1] != 0:
        raise ValueError("grades must go from the highest threshold down to 0")


@lru_cache(maxsize=None)
def load(name: str = CURRENT) -> Methodology:
    raw = json.loads(resources.files(__package__).joinpath(f"{name}.json").read_text(encoding="utf-8"))
    _check(raw)
    return Methodology(raw["methodology_version"], raw["grid_version"], raw)
