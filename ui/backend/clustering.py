"""
Fuzzy clustering of medical group names from unified .md tables.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from rapidfuzz import fuzz, process

# ── config defaults ───────────────────────────────────────────────────────────
SIMILARITY_THRESHOLD = 82   # % — pairs above this are considered same group
AUTO_CONFIRM_THRESHOLD = 96  # % — clusters where all pairs are this similar → pre-confirmed


class NameOccurrence(NamedTuple):
    file: str
    carrier: str
    county: str
    plan: str
    row_index: int


class Cluster:
    def __init__(self, cid: int, names: list[str]):
        self.id = cid
        self.names: list[str] = names            # variant names
        self.canonical: str = _pick_canonical(names)
        self.confirmed: bool = False
        self.auto_confirmed: bool = False
        self.occurrences: list[NameOccurrence] = []
        self.confidence: float = 0.0             # 0–100, avg pairwise sim

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "names": self.names,
            "canonical": self.canonical,
            "confirmed": self.confirmed,
            "auto_confirmed": self.auto_confirmed,
            "confidence": round(self.confidence, 1),
            "occurrences": [o._asdict() for o in self.occurrences],
        }


# ── helpers ───────────────────────────────────────────────────────────────────

def _normalize_key(s: str) -> str:
    """Lowercase + strip dashes/slashes for comparison key."""
    s = unicodedata.normalize("NFKC", s)
    s = s.lower()
    s = re.sub(r"[\u2013\u2014\u2012/]", "-", s)   # all dashes → hyphen
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _pick_canonical(names: list[str]) -> str:
    """Pick the most complete / longest name as the canonical form."""
    # prefer names with en-dash (–), then longest
    dashed = [n for n in names if "\u2013" in n]
    pool = dashed if dashed else names
    return max(pool, key=len)


def _avg_pairwise_sim(names: list[str]) -> float:
    if len(names) < 2:
        return 100.0
    keys = [_normalize_key(n) for n in names]
    scores = []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            scores.append(fuzz.token_sort_ratio(keys[i], keys[j]))
    return sum(scores) / len(scores) if scores else 100.0


# ── md parsing ────────────────────────────────────────────────────────────────

def _parse_md_table(path: Path) -> list[dict]:
    """Extract rows from a Markdown table file."""
    rows = []
    header = None
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if set(cells) <= {"-", ":", "---", ""}:   # separator row
            continue
        if len(cells) < len(header):
            cells += [""] * (len(header) - len(cells))
        rows.append(dict(zip(header, cells)))
    return rows


def _col(row: dict, *names: str) -> str:
    for n in names:
        if n in row and row[n]:
            return row[n]
    return ""


# ── main API ──────────────────────────────────────────────────────────────────

def load_clusters(
    unified_dir: Path,
    similarity_threshold: int = SIMILARITY_THRESHOLD,
    auto_confirm_threshold: int = AUTO_CONFIRM_THRESHOLD,
) -> list[Cluster]:
    """
    Read all *.md files in unified_dir, collect names, cluster them,
    attach occurrence context.
    """
    md_files = sorted(unified_dir.glob("*.md"))

    # name → list of occurrences
    name_occurrences: dict[str, list[NameOccurrence]] = defaultdict(list)

    for md_path in md_files:
        rows = _parse_md_table(md_path)
        for idx, row in enumerate(rows):
            group = _col(row, "canonical group name", "group", "medical group", "group name")
            if not group:
                continue
            carrier = _col(row, "carrier", "health plan", "insurer")
            county = _col(row, "county")
            plan = _col(row, "plan name", "plan", "hmo plan")
            name_occurrences[group].append(
                NameOccurrence(
                    file=md_path.name,
                    carrier=carrier,
                    county=county,
                    plan=plan,
                    row_index=idx,
                )
            )

    all_names = list(name_occurrences.keys())

    # ── union-find clustering ─────────────────────────────────────────────────
    parent = {n: n for n in all_names}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    # compare all pairs (OK for ~300 names, O(n²))
    keys = {n: _normalize_key(n) for n in all_names}
    for i in range(len(all_names)):
        for j in range(i + 1, len(all_names)):
            a, b = all_names[i], all_names[j]
            score = fuzz.token_sort_ratio(keys[a], keys[b])
            if score >= similarity_threshold:
                union(a, b)

    # group by root
    groups: dict[str, list[str]] = defaultdict(list)
    for name in all_names:
        groups[find(name)].append(name)

    # build Cluster objects
    clusters: list[Cluster] = []
    for cid, (_, members) in enumerate(sorted(groups.items(), key=lambda x: x[0])):
        c = Cluster(cid, sorted(members, key=len, reverse=True))
        for name in members:
            c.occurrences.extend(name_occurrences[name])
        c.confidence = _avg_pairwise_sim(members)
        if c.confidence >= auto_confirm_threshold and len(members) >= 1:
            c.auto_confirmed = True
            c.confirmed = True
        clusters.append(c)

    # sort: unconfirmed low-confidence first
    clusters.sort(key=lambda c: (c.confirmed, c.confidence))
    return clusters
