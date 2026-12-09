"""Kategorizálás verziózott szabályfájl alapján (SPEC 9.2)."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CATEGORY = "egyéb"
# a Docker image-ben a WORKDIR /app, ott van a rules/ mappa; helyben a repó gyökere
DEFAULT_RULES_FILE = "rules/categories.toml"


@dataclass(frozen=True)
class Rule:
    keyword: str
    category: str


@dataclass(frozen=True)
class Rules:
    version: int
    rules: tuple[Rule, ...]


def load_rules(path: str | Path | None = None) -> Rules:
    """Beolvassa és ellenőrzi a szabályfájlt. Hibás fájlnál `ValueError`."""
    path = Path(path or os.environ.get("RULES_FILE", DEFAULT_RULES_FILE))
    with path.open("rb") as f:
        data = tomllib.load(f)

    version = data.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError(f"{path}: a 'version' pozitív egész szám kell legyen")

    raw_rules = data.get("rule", [])
    if not isinstance(raw_rules, list):
        raise ValueError(f"{path}: a 'rule' lista kell legyen ([[rule]])")
    rules = []
    for i, raw in enumerate(raw_rules, start=1):
        keyword = raw.get("keyword") if isinstance(raw, dict) else None
        category = raw.get("category") if isinstance(raw, dict) else None
        if not (isinstance(keyword, str) and keyword.strip()):
            raise ValueError(f"{path}: a(z) {i}. szabály 'keyword' mezője üres vagy hiányzik")
        if not (isinstance(category, str) and category.strip()):
            raise ValueError(f"{path}: a(z) {i}. szabály 'category' mezője üres vagy hiányzik")
        rules.append(Rule(keyword=keyword.casefold(), category=category))
    return Rules(version=version, rules=tuple(rules))


def categorize(description: str, rules: Rules) -> str:
    """Az első olyan szabály kategóriája, amelynek kulcsszava (casefold) benne van a leírásban."""
    text = description.casefold()
    for rule in rules.rules:
        if rule.keyword in text:
            return rule.category
    return DEFAULT_CATEGORY
