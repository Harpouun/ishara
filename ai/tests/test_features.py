import numpy as np
import pytest

from helpers import frame
from ishara.config import WINDOW_FRAMES
from ishara.features import FEATURE_DIM, K, features, model_input
from ishara.features.layout import LEFT_HAND_START, RIGHT_HAND_START


def clip(rng, n=20, **kw):
    return np.stack([frame(True, rng, **kw) for _ in range(n)])


def test_feature_dim_is_computed_and_stable():
    assert features(np.zeros((3, K, 3), np.float32)).shape[1] == FEATURE_DIM
    assert FEATURE_DIM == 716


def test_invariant_to_camera_position_and_distance():
    a = clip(np.random.default_rng(0))
    b = clip(np.random.default_rng(0), shift=0.1, scale=1.3)
    assert np.allclose(features(a), features(b), atol=1e-4)


def test_missing_hand_is_zero_with_flag_off():
    raw = clip(np.random.default_rng(1))
    raw[:, LEFT_HAND_START:RIGHT_HAND_START] = np.nan
    f = features(raw)
    assert np.isfinite(f).all()
    pos = f[:, : FEATURE_DIM // 2]
    assert (pos[:, -2] == 0).all() and (pos[:, -1] == 1).all()  # left absent, right present


def test_rejects_wrong_layout():
    with pytest.raises(ValueError):
        features(np.zeros((5, K + 1, 3), np.float32))


def test_model_input_masks_padding_and_resamples_long_signs():
    rng = np.random.default_rng(2)
    x, m = model_input(clip(rng, n=10))
    assert x.shape == (WINDOW_FRAMES, FEATURE_DIM) and m.sum() == 10 and not x[10:].any()
    x, m = model_input(clip(rng, n=200))
    assert m.all()


def test_upright_turns_clockwise_and_rejects_odd_angles():
    from ishara.features.extract import upright

    img = np.zeros((2, 3, 3), np.uint8)
    img[0, 0] = 255  # top-left marker of a landscape frame
    turned = upright(img, 90)
    assert turned.shape == (3, 2, 3) and turned[0, -1].all()  # clockwise: top-left goes to top-right
    assert (upright(img, 0) == img).all()
    with pytest.raises(ValueError):
        upright(img, 45)


def test_portrait_crop_gives_the_same_features_once_aspect_corrected():
    """The central 9:16 crop of a 16:9 frame: x and z are re-measured against the narrower width, y is unchanged."""
    from ishara.config import REFERENCE_ASPECT
    from ishara.features.extract import to_reference_aspect

    rng = np.random.default_rng(0)
    landscape = np.stack([frame(True, rng) for _ in range(12)])
    portrait_aspect = 9 / 16
    width = portrait_aspect / REFERENCE_ASPECT
    portrait = landscape.copy()
    portrait[..., 0] = (landscape[..., 0] - (1 - width) / 2) / width
    portrait[..., 2] = landscape[..., 2] / width
    expected = features(to_reference_aspect(landscape, REFERENCE_ASPECT))
    assert not np.allclose(features(portrait), expected, atol=1e-3)
    assert np.allclose(features(to_reference_aspect(portrait, portrait_aspect)), expected, atol=1e-3)
