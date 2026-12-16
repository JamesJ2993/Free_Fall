import pytest

from freefall.keys import hotkey_names, parse_combo, parse_modifiers, split_combo


def test_split_combo():
    assert split_combo("ctrl+shift+Escape") == ["ctrl", "shift", "Escape"]
    assert split_combo("ctrl++") == ["ctrl", "+"]
    assert split_combo("+") == ["+"]
    assert split_combo("Return") == ["Return"]


def test_parse_combo_names():
    assert parse_combo("Return") == [("special", "enter")]
    assert parse_combo("alt+Tab") == [("special", "alt"), ("special", "tab")]
    assert parse_combo("ctrl+S") == [("special", "ctrl"), ("char", "s")]
    assert parse_combo("super") == [("special", "cmd")]
    assert parse_combo("Page_Down") == [("special", "page_down")]
    assert parse_combo("ctrl+minus") == [("special", "ctrl"), ("char", "-")]
    assert parse_combo("A") == [("char", "A")]
    with pytest.raises(ValueError):
        parse_combo("NotAKey")


def test_parse_modifiers():
    assert parse_modifiers(None) == []
    assert parse_modifiers("ctrl+shift") == ["ctrl", "shift"]
    with pytest.raises(ValueError):
        parse_modifiers("ctrl+a")


def test_hotkey_names():
    assert hotkey_names("ctrl+alt+space") == frozenset({"ctrl", "alt", "space"})
    assert hotkey_names("F9") == frozenset({"f9"})
