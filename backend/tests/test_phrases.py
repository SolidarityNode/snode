"""Every indicator a user can see has its words (#162, docs/i18n/phrasebook.md).

For each indicator of every registered model, both UI catalogues (English and Greek) must have
its label and its three phrases (increase, decrease, same), and each phrase must use only the
placeholders of the phrasebook ({amount}, {service}). A new model cannot show numbers without
saying what they mean.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from solidaritynode_core.model import get_registry

I18N = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n"
DIRECTIONS = ("increase", "decrease", "same")
ALLOWED = {"amount", "service"}


def _indicators() -> list[str]:
    registry = get_registry()
    return sorted({i.id for m in registry.ids() for i in registry.get(m).indicators})


@pytest.mark.parametrize("lang", ["en", "el"])
def test_every_indicator_has_a_label_and_three_phrases(lang: str) -> None:
    catalogue = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    missing = [
        key
        for indicator in _indicators()
        for key in (
            f"indicator.{indicator}",
            *(f"phrase.{indicator}.{d}" for d in DIRECTIONS),
        )
        if not catalogue.get(key, "").strip()
    ]
    assert missing == [], f"{lang}.json lacks {', '.join(missing)} (docs/i18n/phrasebook.md)"
    for indicator in _indicators():
        for d in DIRECTIONS:
            used = set(re.findall(r"\{(\w+)\}", catalogue[f"phrase.{indicator}.{d}"]))
            assert used <= ALLOWED, f"phrase.{indicator}.{d} uses {used - ALLOWED}"


@pytest.mark.parametrize("lang", ["en", "el"])
def test_every_indicator_says_how_to_read_its_map(lang: str) -> None:
    """Each indicator has its reading sentence and the two ends of its scale (#252)."""
    catalogue = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    keys = [
        key
        for indicator in _indicators()
        for key in (
            f"read.{indicator}",
            f"scale.{indicator}.low",
            f"scale.{indicator}.high",
        )
    ]
    missing = [k for k in keys if not catalogue.get(k, "").strip()]
    assert missing == [], f"{lang}.json lacks {', '.join(missing)} (docs/i18n/phrasebook.md)"
    for key in keys:
        used = set(re.findall(r"\{(\w+)\}", catalogue[key]))
        assert used <= ALLOWED, f"{key} uses {used - ALLOWED}"


@pytest.mark.parametrize("lang", ["en", "el"])
def test_every_result_of_a_research_model_has_its_sentence(lang: str) -> None:
    """The value of each unit indicator in plain words (#267): weekly amounts have a form for
    none, one and several; shares have one sentence. Diagnostic indicators keep their phrases,
    and ``facility_coverage`` is not a result of a spatial unit."""
    catalogue = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    registry = get_registry()
    keys = [
        f"meaning.{i.id}{form}"
        for m in registry.ids()
        if not registry.get(m).diagnostic
        for i in registry.get(m).indicators
        if i.id != "facility_coverage"
        for form in ((".zero", ".one", ".other") if "per week" in i.unit else ("",))
    ]
    assert keys, "no research model is registered"
    missing = [k for k in keys if not catalogue.get(k, "").strip()]
    assert missing == [], f"{lang}.json lacks {', '.join(missing)} (docs/i18n/phrasebook.md)"
    for key in keys:
        used = set(re.findall(r"\{(\w+)\}", catalogue[key]))
        assert used <= {"amount", "service", "who", "whom", "reach"}, f"{key} uses {used}"
