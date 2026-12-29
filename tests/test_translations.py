"""Every language has every text of English, with the same placeholders."""

from __future__ import annotations

import json
import re
from pathlib import Path

LANGS = ["en", "es", "de", "fr", "it", "pt", "ja"]
DIR = Path(__file__).parent.parent / "custom_components" / "nortif" / "translations"


def _flat(tree: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(_flat(value, path))
        else:
            out[path] = value
    return out


def test_seven_languages_complete() -> None:
    """Same keys and placeholders in every language, no empty text."""
    assert sorted(p.stem for p in DIR.glob("*.json")) == sorted(LANGS)
    english = _flat(json.loads((DIR / "en.json").read_text(encoding="utf-8")))
    for lang in LANGS:
        texts = _flat(json.loads((DIR / f"{lang}.json").read_text(encoding="utf-8")))
        assert set(texts) == set(english), lang
        for key, text in texts.items():
            assert text.strip(), (lang, key)
            assert set(re.findall(r"\{\w+\}", text)) == set(re.findall(r"\{\w+\}", english[key])), (lang, key)
