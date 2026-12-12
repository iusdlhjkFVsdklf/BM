import numpy as np

from blockmacro.vision import FakeScreen, best_match, encode_png, find_template, is_black


def scene_with_patch():
    rng = np.random.default_rng(1)
    img = rng.integers(0, 255, (200, 300, 3), np.uint8)
    patch = rng.integers(0, 255, (20, 30, 3), np.uint8)
    img[40:60, 50:80] = patch
    return img, patch


def test_finds_patch_centre():
    img, patch = scene_with_patch()
    m = find_template(img, patch)
    assert (m.left, m.top, m.x, m.y, m.width, m.height) == (50, 40, 65, 50, 30, 20)
    assert m.score > 0.99


def test_below_confidence_returns_none():
    img, _ = scene_with_patch()
    other = np.random.default_rng(9).integers(0, 255, (20, 30, 3), np.uint8)
    assert find_template(img, other, confidence=0.85) is None
    assert best_match(img, other) is not None


def test_region_offsets_coordinates():
    img, patch = scene_with_patch()
    m = find_template(img, patch, region=(30, 30, 100, 60))
    assert (m.left, m.top) == (50, 40)


def test_region_width_zero_means_whole_image():
    img, patch = scene_with_patch()
    assert find_template(img, patch, region=(0, 0, 0, 0)).left == 50


def test_region_excluding_patch_not_found():
    img, patch = scene_with_patch()
    assert find_template(img, patch, region=(150, 100, 100, 80)) is None


def test_template_bigger_than_area_is_none():
    img, _ = scene_with_patch()
    assert find_template(img, np.zeros((300, 400, 3), np.uint8)) is None
    assert best_match(img, np.zeros((300, 400, 3), np.uint8)) is None
    assert find_template(img, np.zeros((20, 30, 3), np.uint8), region=(290, 190, 50, 50)) is None
    assert find_template(img, np.zeros((20, 30, 3), np.uint8), region=(500, 500, 50, 50)) is None


def test_flat_template_does_not_crash():
    img = np.zeros((50, 50, 3), np.uint8)
    m = best_match(img, np.zeros((10, 10, 3), np.uint8))
    assert m is not None and 0.0 <= m.score <= 1.0


def test_color_mode_tells_red_from_green():
    img = np.zeros((100, 100, 3), np.uint8)
    img[10:30, 10:30] = (0, 0, 255)
    img[60:80, 60:80] = (0, 255, 0)
    green = np.zeros((24, 24, 3), np.uint8)
    green[2:22, 2:22] = (0, 255, 0)
    m = find_template(img, green, use_color=True, confidence=0.9)
    assert (m.x, m.y) == (70, 70)


def test_fake_screen_advances_then_repeats():
    a, b = np.zeros((2, 2, 3), np.uint8), np.ones((2, 2, 3), np.uint8)
    s = FakeScreen([a, b])
    assert s.grab() is a and s.grab() is b and s.grab() is b
    assert s.grabs == 3


def test_is_black_and_png():
    assert is_black(np.zeros((4, 4, 3), np.uint8))
    assert not is_black(np.full((4, 4, 3), 50, np.uint8))
    assert encode_png(np.zeros((4, 4, 3), np.uint8)).startswith(b"\x89PNG")


def test_plain_colour_template_matches_its_colour_not_any_flat_area():
    img = np.full((200, 300, 3), (60, 45, 35), np.uint8)  # dark background
    img[100:180, 150:250] = (60, 200, 60)                  # green block
    green = np.full((20, 20, 3), (60, 200, 60), np.uint8)
    m = find_template(img, green)
    assert m is not None
    assert 150 <= m.left <= 230 and 100 <= m.top <= 160
    assert m.score > 0.99


def test_plain_colour_template_absent_is_not_found():
    img = np.full((200, 300, 3), (60, 45, 35), np.uint8)
    green = np.full((20, 20, 3), (60, 200, 60), np.uint8)
    assert find_template(img, green) is None
