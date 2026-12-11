"""A scripts/versions.env és a deploy/ manifestjeinek image-ei egyeznek (SPEC 9.7; 0012).

A versions.env `*_IMAGE` kulcsai (a kind node image-e kivételével) pontosan így, digesttel
szerepelnek egy deploy/ alatti manifestben, és a tag megegyezik a `*_VERSION` értékkel.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIGEST = re.compile(r"^[\w./-]+:(?P<tag>[\w.-]+)@sha256:[0-9a-f]{64}$")


def versions() -> dict[str, str]:
    pairs = {}
    for line in (ROOT / "scripts/versions.env").read_text().splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            pairs[key] = value
    return pairs


def manifest_images() -> set[str]:
    found = set()
    for path in (ROOT / "deploy").rglob("*.yaml"):
        found.update(re.findall(r"^\s*image:\s*(\S+@sha256:[0-9a-f]{64})", path.read_text(), re.M))
    return found


def test_pinned_images_match_versions_env():
    env = versions()
    keys = [k for k in env if k.endswith("_IMAGE") and k != "KIND_NODE_IMAGE"]
    assert "PROMETHEUS_IMAGE" in keys
    images = manifest_images()
    for key in keys:
        image = env[key]
        match = DIGEST.fullmatch(image)
        assert match, f"{key}: nincs digestre rögzítve"
        assert match["tag"] == env[key.removesuffix("_IMAGE") + "_VERSION"], key
        assert image in images, f"{key} nem szerepel a deploy/ manifestjeiben"
