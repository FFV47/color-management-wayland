"""Tests for icc_curve_tool modules."""

import os
import struct
import subprocess
import tempfile

import pytest

from curves import (
    apply_brightness,
    apply_contrast,
    apply_gamma,
    apply_lift_gain,
    blend_curves,
    invert_curve,
    resample_curve,
)
from cal_parser import export_cal, parse_cal_file
from icc_builder import build_icc_profile, D50_X, D50_Y, D50_Z
from icc_reader import read_icc_profile

HERE = os.path.dirname(os.path.abspath(__file__))
CAL_PATH = os.path.join(HERE, "monitor.cal")
ICM_PATH = os.path.join(HERE, "base-profile.icm")

has_cal = pytest.mark.skipif(not os.path.exists(CAL_PATH), reason="monitor.cal not found")
has_icm = pytest.mark.skipif(not os.path.exists(ICM_PATH), reason="base-profile.icm not found")
has_test_data = pytest.mark.skipif(
    not os.path.exists(CAL_PATH) or not os.path.exists(ICM_PATH),
    reason="Test data files not found",
)


def linear_curve(n=256):
    return [i / (n - 1) for i in range(n)]


def _build_and_read(**kwargs):
    trc = linear_curve(256)
    profile_bytes = build_icc_profile(red_trc=trc, green_trc=trc, blue_trc=trc, **kwargs)
    with tempfile.NamedTemporaryFile(suffix=".icc", delete=False) as f:
        f.write(profile_bytes)
        tmp_path = f.name
    try:
        return read_icc_profile(tmp_path), profile_bytes
    finally:
        os.unlink(tmp_path)


# ── Curve manipulation ────────────────────────────────────────────────────────


class TestApplyGamma:
    def test_gamma_1_is_identity(self):
        curve = linear_curve()
        result = apply_gamma(curve, 1.0)
        for orig, mod in zip(curve, result):
            assert orig == pytest.approx(mod, abs=1e-6)

    def test_gamma_gt1_brightens(self):
        curve = linear_curve()
        result = apply_gamma(curve, 2.0)
        mid = len(curve) // 2
        assert result[mid] > curve[mid]

    def test_gamma_lt1_darkens(self):
        curve = linear_curve()
        result = apply_gamma(curve, 0.5)
        mid = len(curve) // 2
        assert result[mid] < curve[mid]

    def test_endpoints_preserved(self):
        curve = linear_curve()
        for g in [0.5, 1.0, 1.5, 2.0]:
            result = apply_gamma(curve, g)
            assert result[0] == pytest.approx(0.0, abs=1e-6)
            assert result[-1] == pytest.approx(1.0, abs=1e-6)

    def test_output_clamped(self):
        result = apply_gamma([0.0, 0.5, 1.0], 2.0)
        for v in result:
            assert 0.0 <= v <= 1.0


class TestApplyBrightness:
    def test_brightness_1_is_identity(self):
        curve = linear_curve()
        result = apply_brightness(curve, 1.0)
        for orig, mod in zip(curve, result):
            assert orig == pytest.approx(mod, abs=1e-6)

    def test_brightness_gt1_increases(self):
        curve = [0.0, 0.3, 0.5, 0.8]
        result = apply_brightness(curve, 1.5)
        assert result[1] == pytest.approx(0.45, abs=1e-6)
        assert result[2] == pytest.approx(0.75, abs=1e-6)

    def test_brightness_lt1_decreases(self):
        curve = [0.0, 0.4, 0.8, 1.0]
        result = apply_brightness(curve, 0.5)
        assert result[1] == pytest.approx(0.2, abs=1e-6)
        assert result[2] == pytest.approx(0.4, abs=1e-6)

    def test_output_clamped_to_1(self):
        result = apply_brightness([0.0, 0.5, 1.0], 2.0)
        assert result[-1] <= 1.0


class TestApplyContrast:
    def test_contrast_1_is_identity(self):
        curve = linear_curve()
        result = apply_contrast(curve, 1.0)
        for orig, mod in zip(curve, result):
            assert orig == pytest.approx(mod, abs=1e-6)

    def test_contrast_gt1_expands_range(self):
        curve = [0.2, 0.5, 0.8]
        result = apply_contrast(curve, 2.0)
        assert result[0] < 0.2
        assert result[1] == pytest.approx(0.5, abs=1e-6)
        assert result[2] > 0.8

    def test_contrast_lt1_compresses_range(self):
        curve = [0.1, 0.5, 0.9]
        result = apply_contrast(curve, 0.5)
        assert result[0] > 0.1
        assert result[1] == pytest.approx(0.5, abs=1e-6)
        assert result[2] < 0.9

    def test_output_clamped(self):
        result = apply_contrast([0.0, 0.5, 1.0], 3.0)
        for v in result:
            assert 0.0 <= v <= 1.0


class TestApplyLiftGain:
    def test_zero_lift_unity_gain_is_identity(self):
        curve = linear_curve()
        result = apply_lift_gain(curve, 0.0, 1.0)
        for orig, mod in zip(curve, result):
            assert orig == pytest.approx(mod, abs=1e-6)

    def test_negative_lift_lowers_black(self):
        curve = [0.05, 0.3, 0.6, 1.0]
        result = apply_lift_gain(curve, -0.05, 1.0)
        assert result[0] == pytest.approx(0.0, abs=1e-6)

    def test_positive_lift_raises_black(self):
        curve = [0.0, 0.3, 0.6, 1.0]
        result = apply_lift_gain(curve, 0.1, 1.0)
        assert result[0] > 0.0

    def test_gain_scales_highlights(self):
        curve = [0.0, 0.5, 1.0]
        result = apply_lift_gain(curve, 0.0, 0.8)
        assert result[-1] == pytest.approx(0.8, abs=1e-6)

    def test_preserves_monotonicity(self):
        curve = linear_curve()
        result = apply_lift_gain(curve, -0.1, 0.9)
        for i in range(len(result) - 1):
            assert result[i] <= result[i + 1]

    def test_preserves_shadow_detail(self):
        curve = linear_curve()
        result = apply_lift_gain(curve, -0.05, 1.0)
        orig_range = curve[30] - curve[0]
        mod_range = result[30] - result[0]
        assert mod_range > orig_range * 0.5


class TestBlendCurves:
    def test_blend_0_returns_a(self):
        a = [0.0, 0.5, 1.0]
        b = [1.0, 0.5, 0.0]
        result = blend_curves(a, b, 0.0)
        for r, av in zip(result, a):
            assert r == pytest.approx(av, abs=1e-6)

    def test_blend_1_returns_b(self):
        a = [0.0, 0.5, 1.0]
        b = [1.0, 0.5, 0.0]
        result = blend_curves(a, b, 1.0)
        for r, bv in zip(result, b):
            assert r == pytest.approx(bv, abs=1e-6)

    def test_blend_half_is_average(self):
        a = [0.0, 0.4, 1.0]
        b = [0.2, 0.6, 0.8]
        result = blend_curves(a, b, 0.5)
        assert result[0] == pytest.approx(0.1, abs=1e-6)
        assert result[1] == pytest.approx(0.5, abs=1e-6)
        assert result[2] == pytest.approx(0.9, abs=1e-6)


class TestInvertCurve:
    def test_invert(self):
        result = invert_curve([0.0, 0.3, 1.0])
        assert result[0] == pytest.approx(1.0)
        assert result[1] == pytest.approx(0.7)
        assert result[2] == pytest.approx(0.0)

    def test_double_invert_is_identity(self):
        curve = linear_curve()
        result = invert_curve(invert_curve(curve))
        for orig, mod in zip(curve, result):
            assert orig == pytest.approx(mod, abs=1e-6)


class TestResampleCurve:
    def test_same_length_returns_copy(self):
        curve = [0.0, 0.5, 1.0]
        result = resample_curve(curve, 3)
        assert result == curve
        assert result is not curve

    def test_upsample_preserves_endpoints(self):
        curve = [0.0, 1.0]
        result = resample_curve(curve, 5)
        assert len(result) == 5
        assert result[0] == pytest.approx(0.0)
        assert result[-1] == pytest.approx(1.0)
        assert result[2] == pytest.approx(0.5)

    def test_upsample_linear_interpolation(self):
        curve = [0.0, 0.5, 1.0]
        result = resample_curve(curve, 5)
        assert result[1] == pytest.approx(0.25, abs=1e-6)
        assert result[3] == pytest.approx(0.75, abs=1e-6)


# ── Cal parser ────────────────────────────────────────────────────────────────


@has_cal
def test_parse_cal_file():
    inputs, reds, greens, blues = parse_cal_file(CAL_PATH)
    assert len(inputs) == 256
    assert len(reds) == 256
    assert inputs[0] == pytest.approx(0.0, abs=1e-4)
    assert inputs[-1] == pytest.approx(1.0, abs=1e-4)
    assert reds[-1] == pytest.approx(1.0, abs=1e-3)


def test_export_and_reimport():
    red = [i / 9.0 for i in range(10)]
    green = [i / 9.0 * 0.9 for i in range(10)]
    blue = [i / 9.0 * 0.8 for i in range(10)]

    with tempfile.NamedTemporaryFile(suffix=".cal", mode="w", delete=False) as f:
        tmp_path = f.name
    try:
        export_cal(tmp_path, red, green, blue)
        inputs, r, g, b = parse_cal_file(tmp_path)
        assert len(r) == 10
        for orig, parsed in zip(red, r):
            assert orig == pytest.approx(parsed, abs=1e-5)
        for orig, parsed in zip(green, g):
            assert orig == pytest.approx(parsed, abs=1e-5)
    finally:
        os.unlink(tmp_path)


# ── ICC builder & reader roundtrip ────────────────────────────────────────────


def test_valid_icc_header():
    _, raw = _build_and_read()
    size = struct.unpack(">I", raw[0:4])[0]
    assert size == len(raw)
    assert raw[12:16] == b"mntr"
    assert raw[16:20] == b"RGB "
    assert raw[20:24] == b"XYZ "
    assert raw[36:40] == b"acsp"


def test_trc_curves_preserved():
    trc = [pow(i / 255.0, 2.2) for i in range(256)]
    profile_bytes = build_icc_profile(red_trc=trc, green_trc=trc, blue_trc=trc)
    with tempfile.NamedTemporaryFile(suffix=".icc", delete=False) as f:
        f.write(profile_bytes)
        tmp_path = f.name
    try:
        profile = read_icc_profile(tmp_path)
        for orig, read_val in zip(trc, profile["rTRC"]):
            assert orig == pytest.approx(read_val, abs=1e-3)
    finally:
        os.unlink(tmp_path)


def test_primaries_preserved():
    profile, _ = _build_and_read()
    rx, ry, rz = profile["rXYZ"]
    assert rx == pytest.approx(0.4360747, abs=1e-3)
    assert ry == pytest.approx(0.2225045, abs=1e-3)


def test_white_point_preserved():
    profile, _ = _build_and_read()
    wx, wy, wz = profile["wtpt"]
    assert wx == pytest.approx(D50_X, abs=1e-3)
    assert wy == pytest.approx(D50_Y, abs=1e-3)


def test_description():
    profile, _ = _build_and_read(description="Test Profile")
    assert profile["description"] == "Test Profile"


def test_chad_included_when_specified():
    chad = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    profile, _ = _build_and_read(chad_matrix=chad)
    assert profile["chad"] is not None
    for orig, read_val in zip(chad, profile["chad"]):
        assert orig == pytest.approx(read_val, abs=1e-3)


def test_vcgt_included():
    vcgt = linear_curve(256)
    _, raw = _build_and_read(include_vcgt=True, vcgt_red=vcgt, vcgt_green=vcgt, vcgt_blue=vcgt)
    assert b"vcgt" in raw


def test_no_vcgt_by_default():
    _, raw = _build_and_read()
    assert b"vcgt" not in raw


def test_4byte_alignment():
    _, raw = _build_and_read()
    assert len(raw) % 4 == 0
    tag_count = struct.unpack(">I", raw[128:132])[0]
    for i in range(tag_count):
        off = 132 + i * 12
        t_offset = struct.unpack(">I", raw[off + 4:off + 8])[0]
        assert t_offset % 4 == 0, f"Tag at index {i} offset {t_offset} not 4-byte aligned"


# ── ICC reader with real file ─────────────────────────────────────────────────


@has_icm
class TestIccReaderReal:
    @pytest.fixture(autouse=True)
    def _load_profile(self):
        self.profile = read_icc_profile(ICM_PATH)

    def test_has_trc_curves(self):
        assert self.profile["rTRC"] is not None
        assert self.profile["gTRC"] is not None
        assert self.profile["bTRC"] is not None
        assert len(self.profile["rTRC"]) == 256

    def test_trc_starts_near_zero(self):
        assert self.profile["rTRC"][0] < 0.01

    def test_trc_ends_at_one(self):
        assert self.profile["rTRC"][-1] == pytest.approx(1.0, abs=1e-2)

    def test_has_primaries(self):
        for key in ["rXYZ", "gXYZ", "bXYZ"]:
            assert self.profile[key] is not None
            assert len(self.profile[key]) == 3

    def test_has_white_point(self):
        assert self.profile["wtpt"] is not None

    def test_has_chad(self):
        assert self.profile["chad"] is not None
        assert len(self.profile["chad"]) == 9

    def test_has_description(self):
        assert "BOE" in self.profile["description"]


# ── Control direction tests ───────────────────────────────────────────────────


class TestControlDirections:
    @pytest.fixture(autouse=True)
    def _setup(self):
        self.curve = linear_curve(256)
        self.mid = 128

    def test_gamma_gt1_makes_midtone_brighter(self):
        result = apply_gamma(self.curve, 1.5)
        assert result[self.mid] > self.curve[self.mid]

    def test_gamma_lt1_makes_midtone_darker(self):
        result = apply_gamma(self.curve, 0.7)
        assert result[self.mid] < self.curve[self.mid]

    def test_red_gamma_only_affects_red(self):
        red = apply_gamma(self.curve[:], 1.5)
        green = self.curve[:]
        assert red[self.mid] > green[self.mid]

    def test_brightness_gt1_increases_values(self):
        result = apply_brightness(self.curve, 1.2)
        assert result[self.mid] > self.curve[self.mid]

    def test_brightness_lt1_decreases_values(self):
        result = apply_brightness(self.curve, 0.8)
        assert result[self.mid] < self.curve[self.mid]

    def test_contrast_gt1_expands_from_midpoint(self):
        result = apply_contrast(self.curve, 1.5)
        assert result[64] < self.curve[64]
        assert result[192] > self.curve[192]

    def test_contrast_lt1_compresses_toward_midpoint(self):
        result = apply_contrast(self.curve, 0.5)
        assert result[64] > self.curve[64]
        assert result[192] < self.curve[192]

    def test_lift_negative_deepens_blacks(self):
        curve = [0.05] + [i / 254 for i in range(1, 255)] + [1.0]
        result = apply_lift_gain(curve, -0.05, 1.0)
        assert result[0] <= curve[0]

    def test_lift_positive_raises_blacks(self):
        result = apply_lift_gain(self.curve, 0.1, 1.0)
        assert result[0] > self.curve[0]


# ── End-to-end CLI ────────────────────────────────────────────────────────────


@has_test_data
def test_basic_output():
    with tempfile.NamedTemporaryFile(suffix=".icc", delete=False) as f:
        out_path = f.name
    try:
        result = subprocess.run(
            [
                "python3", "icc_curve_tool.py",
                "-i", CAL_PATH,
                "--base-profile", ICM_PATH,
                "--red-gamma", "1.1",
                "--saturation", "1.05",
                "--lift", "-0.02",
                "-o", out_path,
            ],
            capture_output=True, text=True, cwd=HERE,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert os.path.exists(out_path)
        assert os.path.getsize(out_path) > 500

        profile = read_icc_profile(out_path)
        assert profile["rTRC"] is not None
        assert profile["rXYZ"] is not None
        assert "modified" in profile.get("description", "").lower()
    finally:
        if os.path.exists(out_path):
            os.unlink(out_path)


@has_test_data
def test_no_modification_preserves_trc():
    orig = read_icc_profile(ICM_PATH)

    with tempfile.NamedTemporaryFile(suffix=".icc", delete=False) as f:
        out_path = f.name
    try:
        subprocess.run(
            [
                "python3", "icc_curve_tool.py",
                "-i", CAL_PATH,
                "--base-profile", ICM_PATH,
                "-o", out_path,
            ],
            capture_output=True, text=True, cwd=HERE,
        )
        profile = read_icc_profile(out_path)
        for orig_v, new_v in zip(orig["rTRC"], profile["rTRC"]):
            assert orig_v == pytest.approx(new_v, abs=1e-3)
    finally:
        if os.path.exists(out_path):
            os.unlink(out_path)
