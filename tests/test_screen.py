import pytest

from freefall.screen import CoordinateMapper, Monitor, pick_monitor, resized_size, screenshot_size


def test_resized_size_matches_docs_examples():
    # Standard tier examples from Anthropic's vision-coordinates guide.
    assert resized_size(1920, 1080, 1568, 1568) == (1456, 819)
    assert resized_size(1075, 1520, 1568, 1568) == (924, 1307)


def test_screenshot_size_user_cap_and_model_limits():
    assert screenshot_size(1920, 1080, 1600) == (1600, 900)
    assert screenshot_size(1366, 768, 1600) == (1366, 768)
    w, h = screenshot_size(3840, 2160, 2576)
    assert -(-w // 28) * -(-h // 28) <= 4784 and max(w, h) <= 2576


def test_mapper_scales_to_screen_and_back():
    m = CoordinateMapper(Monitor(0, 0, 3840, 2160), 1600, 900)
    assert m.to_screen(0, 0) == (1, 1)
    assert m.to_screen(800, 450) == (1921, 1081)
    assert m.to_screen(1599, 899) == (3838, 2158)
    assert m.to_shot(1921, 1081) == (800, 450)


def test_mapper_offsets_for_secondary_monitor():
    m = CoordinateMapper(Monitor(-1920, 0, 1920, 1080), 1920, 1080)
    assert m.to_screen(10, 20) == (-1910, 20)


def test_mapper_rejects_out_of_bounds():
    m = CoordinateMapper(Monitor(0, 0, 1920, 1080), 1600, 900)
    with pytest.raises(ValueError):
        m.to_screen(1600, 10)
    with pytest.raises(ValueError):
        m.to_screen(-1, 10)


def test_zoom_region_mapping():
    m = CoordinateMapper(Monitor(0, 0, 3200, 1800), 1600, 900)
    assert m.region_to_monitor([100, 200, 400, 350]) == (200, 400, 800, 700)
    with pytest.raises(ValueError):
        m.region_to_monitor([5, 5, 5, 5])


def test_pick_monitor_primary_among_three():
    mons = [
        {"left": -1920, "top": 0, "width": 5760, "height": 1080},
        {"left": -1920, "top": 0, "width": 1920, "height": 1080},
        {"left": 0, "top": 0, "width": 2560, "height": 1440},
        {"left": 2560, "top": 0, "width": 1920, "height": 1080},
    ]
    assert pick_monitor(mons, 0) == Monitor(0, 0, 2560, 1440)
    assert pick_monitor(mons, 3) == Monitor(2560, 0, 1920, 1080)
    with pytest.raises(ValueError):
        pick_monitor(mons, 4)
