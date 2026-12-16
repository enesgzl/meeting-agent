import pytest

from meeting_agent import i18n


def test_all_languages_have_same_keys():
    keys = {lang: set(msgs) for lang, msgs in i18n.MESSAGES.items()}
    assert keys["tr"] == keys["en"]


def test_translate_and_format():
    assert i18n.t("speaker.me", lang="tr") == "Ben"
    assert i18n.t("speaker.others", lang="tr") == "Diğerleri"
    assert i18n.t("speaker.me", lang="en") == "Me"
    assert "2.5" in i18n.t("stage.finished", lang="en", stage="x", seconds=2.5)


def test_unknown_key_falls_back_to_key():
    assert i18n.t("nope.missing", lang="tr") == "nope.missing"


def test_set_language():
    i18n.set_language("en")
    try:
        assert i18n.t("speaker.me") == "Me"
    finally:
        i18n.set_language("tr")
    with pytest.raises(ValueError):
        i18n.set_language("de")
