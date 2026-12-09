from pathlib import Path

import pytest

from koltes.rules import Rule, Rules, categorize, load_rules

REPO_RULES = Path(__file__).parent.parent / "rules" / "categories.toml"


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "rules.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_repo_rules_file_loads():
    rules = load_rules(REPO_RULES)
    assert rules.version >= 1
    assert rules.rules


def test_rules_file_from_env(tmp_path, monkeypatch):
    path = write(tmp_path, 'version = 7\n[[rule]]\nkeyword = "a"\ncategory = "b"\n')
    monkeypatch.setenv("RULES_FILE", str(path))
    assert load_rules().version == 7


RULES = Rules(
    version=1,
    rules=(
        Rule("albérlet", "lakhatás"),
        Rule("bérlet", "közlekedés"),
        Rule("étterem", "vendéglátás"),
    ),
)


@pytest.mark.parametrize(
    ("description", "category"),
    [
        ("Havi BÉRLET", "közlekedés"),
        ("Albérlet december", "lakhatás"),  # az első egyező szabály nyer
        ("ÉTTEREM a sarkon", "vendéglátás"),  # casefold, ékezettel
        ("Ismeretlen tétel", "egyéb"),
    ],
)
def test_categorize(description, category):
    assert categorize(description, RULES) == category


def test_keyword_casefold_in_file(tmp_path):
    rules = load_rules(write(tmp_path, 'version = 1\n[[rule]]\nkeyword = "MOZI"\ncategory = "x"\n'))
    assert categorize("mozijegy", rules) == "x"


def test_no_rules_means_everything_other(tmp_path):
    rules = load_rules(write(tmp_path, "version = 1\n"))
    assert categorize("bármi", rules) == "egyéb"


@pytest.mark.parametrize(
    "text",
    [
        '[[rule]]\nkeyword = "a"\ncategory = "b"\n',  # nincs version
        'version = "1"\n',
        "version = 0\n",
        "version = true\n",
        'version = 1\n[[rule]]\nkeyword = ""\ncategory = "b"\n',
        'version = 1\n[[rule]]\nkeyword = "a"\n',
        'version = 1\nrule = "x"\n',
    ],
)
def test_invalid_rules_file(tmp_path, text):
    with pytest.raises(ValueError):
        load_rules(write(tmp_path, text))
