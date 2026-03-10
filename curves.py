"""Curve manipulation functions for VCGT/TRC adjustment."""


def apply_gamma(curve, gamma):
    """Apply gamma. gamma > 1 = brighter/more, gamma < 1 = darker/less."""
    inv = 1.0 / gamma if gamma != 0 else 1.0
    return [max(0.0, min(1.0, pow(v, inv))) for v in curve]


def apply_brightness(curve, amount):
    """Scale output. amount > 1 = brighter, amount < 1 = darker."""
    return [max(0.0, min(1.0, v * amount)) for v in curve]


def apply_contrast(curve, factor):
    """Scale around midpoint. factor > 1 = more contrast, < 1 = less."""
    return [max(0.0, min(1.0, 0.5 + (v - 0.5) * factor)) for v in curve]


def apply_lift_gain(curve, lift, gain):
    """Adjust black level (lift) and highlight level (gain).

    lift > 0: lighten shadows.  lift < 0: deepen shadows.
    gain > 1: brighten highlights.  gain < 1: dim highlights.
    Linearly remaps the curve to preserve shape and shadow detail.
    """
    old_min, old_max = curve[0], curve[-1]
    new_min = old_min + lift
    new_max = old_max * gain
    old_range = old_max - old_min

    if old_range <= 0:
        return [max(0.0, min(1.0, new_min)) for _ in curve]

    scale = (new_max - new_min) / old_range
    return [max(0.0, min(1.0, new_min + (v - old_min) * scale)) for v in curve]


def blend_curves(curve_a, curve_b, amount):
    """Blend two curves. amount=0 → all A, amount=1 → all B."""
    if len(curve_a) != len(curve_b):
        curve_b = resample_curve(curve_b, len(curve_a))
    return [a * (1.0 - amount) + b * amount for a, b in zip(curve_a, curve_b)]


def invert_curve(curve):
    """Invert a curve (1.0 - v)."""
    return [1.0 - v for v in curve]


def resample_curve(curve, target_len):
    """Resample a curve to a different length using linear interpolation."""
    if len(curve) == target_len:
        return curve[:]
    result = []
    for i in range(target_len):
        pos = i / (target_len - 1) * (len(curve) - 1)
        idx = int(pos)
        frac = pos - idx
        if idx >= len(curve) - 1:
            result.append(curve[-1])
        else:
            result.append(curve[idx] * (1 - frac) + curve[idx + 1] * frac)
    return result
