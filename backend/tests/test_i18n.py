import json
import re
from pathlib import Path

from app.core.constants import CATEGORIES

LOCALES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n" / "locales"


def flat(d, prefix=""):
    for k, v in d.items():
        if isinstance(v, dict):
            yield from flat(v, f"{prefix}{k}.")
        else:
            yield f"{prefix}{k}", v


def load(code):
    return dict(flat(json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))))


def test_all_languages_have_exactly_the_same_keys():
    en, si, ta = load("en"), load("si"), load("ta")
    assert set(en) == set(si) == set(ta)
    assert len(en) > 100


def test_no_empty_strings_and_placeholders_match():
    en = load("en")
    for code in ("si", "ta"):
        other = load(code)
        for key, text in en.items():
            assert other[key].strip(), f"{code}.{key} is empty"
            assert set(re.findall(r"{{\w+}}", text)) == set(
                re.findall(r"{{\w+}}", other[key])
            ), f"{code}.{key} placeholders differ"


def test_every_category_and_enum_value_has_a_label():
    en = load("en")
    for c in CATEGORIES:
        assert f"category.{c}" in en
    for v in ("new", "good", "fair", "worn"):
        assert f"condition.{v}" in en
    for v in ("donate", "swap", "borrow", "sell"):
        assert f"type.{v}" in en
    for v in (
        "pending",
        "approved",
        "reserved",
        "completed",
        "rejected",
        "deactivated",
        "accepted",
        "cancelled",
    ):
        assert f"status.{v}" in en


def test_every_notification_type_the_backend_sends_has_a_message():
    """Scans the source for notify(...) type strings so a new notification can't ship untranslated."""
    app_dir = Path(__file__).resolve().parents[1] / "app"
    sent = set()
    for f in app_dir.rglob("*.py"):
        sent |= set(re.findall(r'notify(?:_many)?\(\s*db,[^"\']*?["\'](\w+)["\']', f.read_text(), flags=re.S))
        sent |= set(re.findall(r'notify\(\s*db,\s*[\w.]+,\s*f"(membership)_\{', f.read_text()))
    en = load("en")
    sent.discard("membership")
    sent |= {"membership_approved", "membership_rejected"}
    missing = {t for t in sent if f"notification.{t}" not in en}
    assert not missing, f"no UI string for notification types: {missing}"
