#!/usr/bin/env python3
"""
ICC Profile Curve Manipulation Tool

Reads .cal files (Argyll calibration curves) or existing ICC profiles,
allows manipulation of RGB tone response curves (TRC), and outputs
a new ICC v2 display profile.

Usage examples:
    python icc_curve_tool.py -i monitor.cal --base-profile original.icm -o output.icc
    python icc_curve_tool.py -i monitor.cal --red-gamma 1.1 --saturation 1.1 -o tweaked.icc
    python icc_curve_tool.py -i monitor.cal --brightness 1.05 --contrast 1.1 --lift -0.05 -o adjusted.icc
    python icc_curve_tool.py -i monitor.cal --plot
"""

import argparse
import os
import sys

from cal_parser import parse_cal_file, export_cal
from icc_reader import read_icc_profile
from icc_builder import build_icc_profile, SRGB_RED_XYZ, SRGB_GREEN_XYZ, SRGB_BLUE_XYZ, D50_X, D50_Y, D50_Z
from curves import (
    apply_gamma, apply_brightness, apply_contrast,
    apply_lift_gain, invert_curve,
)


def plot_curves(inputs, red, green, blue, title="RGB Curves"):
    """Plot curves using matplotlib."""
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("Error: matplotlib is required for plotting. Install with: pip install matplotlib",
              file=sys.stderr)
        sys.exit(1)

    fig, ax = plt.subplots(1, 1, figsize=(8, 6))
    ax.plot(inputs, red, "r-", label="Red", linewidth=1.5)
    ax.plot(inputs, green, "g-", label="Green", linewidth=1.5)
    ax.plot(inputs, blue, "b-", label="Blue", linewidth=1.5)
    ax.plot([0, 1], [0, 1], "k--", alpha=0.3, label="Linear")
    ax.set_xlabel("Input")
    ax.set_ylabel("Output")
    ax.set_title(title)
    ax.legend()
    ax.grid(True, alpha=0.3)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    plt.tight_layout()
    plt.show()


def build_arg_parser():
    parser = argparse.ArgumentParser(
        description="Manipulate RGB calibration curves and create ICC profiles.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument("-i", "--input", help="Input .cal file with RGB curves")
    parser.add_argument("--base-profile", help="Base ICC/ICM profile for colorimetry and/or curves")
    parser.add_argument("-o", "--output", help="Output ICC profile path")
    parser.add_argument("--export-cal", help="Export manipulated curves to .cal file")

    # Curve adjustments
    parser.add_argument("--gamma", type=float, help="Gamma for all channels (>1=brighter, <1=darker)")
    parser.add_argument("--red-gamma", type=float, help="Gamma for red channel")
    parser.add_argument("--green-gamma", type=float, help="Gamma for green channel")
    parser.add_argument("--blue-gamma", type=float, help="Gamma for blue channel")
    parser.add_argument("--brightness", type=float, help="Brightness scale (>1=brighter, <1=darker)")
    parser.add_argument("--contrast", type=float, help="Contrast (>1=more, <1=less, 1=none)")
    parser.add_argument("--lift", type=float, default=0.0, help="Shadow lift (default: 0)")
    parser.add_argument("--gain", type=float, default=1.0, help="Highlight gain (default: 1)")
    parser.add_argument("--saturation", type=float, help="Color saturation (>1=vivid, <1=muted)")
    parser.add_argument("--invert", action="store_true", help="Invert curves")
    parser.add_argument("--include-vcgt", action="store_true", help="Include vcgt tag")

    # Output modes
    parser.add_argument("--plot", action="store_true", help="Plot curves (requires matplotlib)")
    parser.add_argument("--info", action="store_true", help="Print curve statistics")

    return parser


def load_curves(args):
    """Load calibration and TRC curves from input files.

    Returns (cal_rgb, trc_rgb, base_profile, inputs) where cal_rgb and trc_rgb
    are (red, green, blue) tuples or None.
    """
    cal_red = cal_green = cal_blue = None
    trc_red = trc_green = trc_blue = None
    base = None
    inputs = None

    if args.input:
        inputs, cal_red, cal_green, cal_blue = parse_cal_file(args.input)
        print(f"Loaded {len(cal_red)} calibration curve entries from {args.input}")

    if args.base_profile:
        base = read_icc_profile(args.base_profile)
        print(f"Loaded base profile: {base.get('description', 'Unknown')}")
        if base["rTRC"] is not None:
            trc_red, trc_green, trc_blue = base["rTRC"], base["gTRC"], base["bTRC"]
            print(f"  Using TRC curves from base profile ({len(trc_red)} entries)")

    if trc_red is None:
        if cal_red is not None:
            trc_red, trc_green, trc_blue = cal_red[:], cal_green[:], cal_blue[:]
            cal_red = cal_green = cal_blue = None
            print("  No base profile: using .cal curves as TRC")
        else:
            print("Error: No curve data available.", file=sys.stderr)
            sys.exit(1)

    if inputs is None:
        inputs = [i / (len(trc_red) - 1) for i in range(len(trc_red))]

    cal = (cal_red, cal_green, cal_blue) if cal_red is not None else None
    trc = (trc_red, trc_green, trc_blue)
    return cal, trc, base, inputs


def apply_curve_adjustments(args, red, green, blue):
    """Apply all curve manipulation arguments. Returns (red, green, blue, operations)."""
    ops = []

    if args.invert:
        red, green, blue = invert_curve(red), invert_curve(green), invert_curve(blue)
        ops.append("invert")

    if args.gamma is not None:
        red = apply_gamma(red, args.gamma)
        green = apply_gamma(green, args.gamma)
        blue = apply_gamma(blue, args.gamma)
        ops.append(f"gamma={args.gamma}")

    for name, attr in [("red", "red_gamma"), ("green", "green_gamma"), ("blue", "blue_gamma")]:
        val = getattr(args, attr)
        if val is not None:
            if name == "red":
                red = apply_gamma(red, val)
            elif name == "green":
                green = apply_gamma(green, val)
            else:
                blue = apply_gamma(blue, val)
            ops.append(f"{attr}={val}")

    if args.brightness is not None:
        red = apply_brightness(red, args.brightness)
        green = apply_brightness(green, args.brightness)
        blue = apply_brightness(blue, args.brightness)
        ops.append(f"brightness={args.brightness}")

    if args.contrast is not None:
        red = apply_contrast(red, args.contrast)
        green = apply_contrast(green, args.contrast)
        blue = apply_contrast(blue, args.contrast)
        ops.append(f"contrast={args.contrast}")

    if args.lift != 0.0 or args.gain != 1.0:
        red = apply_lift_gain(red, args.lift, args.gain)
        green = apply_lift_gain(green, args.lift, args.gain)
        blue = apply_lift_gain(blue, args.lift, args.gain)
        ops.append(f"lift={args.lift},gain={args.gain}")

    return red, green, blue, ops


def apply_saturation(args, red_xyz, green_xyz, blue_xyz, white_point):
    """Scale primaries toward/away from white point for saturation control."""
    if args.saturation is None:
        return red_xyz, green_xyz, blue_xyz

    s = 1.0 / args.saturation if args.saturation != 0 else 1.0
    wx, wy, wz = white_point
    w3 = (wx / 3.0, wy / 3.0, wz / 3.0)

    def scale_primary(xyz):
        return tuple(w3[i] + s * (xyz[i] - w3[i]) for i in range(3))

    red_xyz = scale_primary(red_xyz)
    green_xyz = scale_primary(green_xyz)
    blue_xyz = scale_primary(blue_xyz)
    print(f"Applied saturation={args.saturation} to color primaries")
    return red_xyz, green_xyz, blue_xyz


def main():
    parser = build_arg_parser()
    args = parser.parse_args()

    if not args.input and not args.base_profile:
        parser.error("At least one of --input or --base-profile is required")

    # Load curves
    cal, trc, base, inputs = load_curves(args)
    trc_red, trc_green, trc_blue = trc

    # Decide modification target: VCGT if cal data exists, otherwise TRC
    if cal is not None:
        red, green, blue = cal
        modify_target = "VCGT"
    else:
        red, green, blue = trc_red, trc_green, trc_blue
        modify_target = "TRC"
    print(f"  Applying modifications to {modify_target} curves")

    # Apply curve adjustments
    red, green, blue, operations = apply_curve_adjustments(args, red, green, blue)
    if operations:
        print(f"Applied: {', '.join(operations)}")

    # Info
    if args.info:
        for name, curve in [("Red", red), ("Green", green), ("Blue", blue)]:
            print(f"  {name}: min={min(curve):.6f} max={max(curve):.6f} "
                  f"mid={curve[len(curve)//2]:.6f} entries={len(curve)}")

    # Plot
    if args.plot:
        title = "RGB Curves"
        if operations:
            title += f" ({', '.join(operations)})"
        plot_curves(inputs, red, green, blue, title)

    # Build ICC profile
    if args.output:
        red_xyz = base["rXYZ"] if base and base["rXYZ"] else SRGB_RED_XYZ
        green_xyz = base["gXYZ"] if base and base["gXYZ"] else SRGB_GREEN_XYZ
        blue_xyz = base["bXYZ"] if base and base["bXYZ"] else SRGB_BLUE_XYZ
        white_point = base["wtpt"] if base and base["wtpt"] else (D50_X, D50_Y, D50_Z)

        red_xyz, green_xyz, blue_xyz = apply_saturation(
            args, red_xyz, green_xyz, blue_xyz, white_point,
        )

        luminance = base["lumi"] if base and base.get("lumi") else None
        chad = base["chad"] if base and base.get("chad") else None
        has_vcgt = args.include_vcgt or modify_target == "VCGT"

        if modify_target == "VCGT":
            out_trc = (trc_red, trc_green, trc_blue)
            out_vcgt = (red, green, blue)
        else:
            out_trc = (red, green, blue)
            out_vcgt = (None, None, None)

        if base and base.get("description"):
            desc = base["description"] + " (modified)"
        elif args.input:
            desc = os.path.basename(args.input) + " profile"
        else:
            desc = "Modified Display Profile"

        profile_bytes = build_icc_profile(
            red_trc=out_trc[0], green_trc=out_trc[1], blue_trc=out_trc[2],
            red_xyz=red_xyz, green_xyz=green_xyz, blue_xyz=blue_xyz,
            white_point=white_point, luminance=luminance, chad_matrix=chad,
            description=desc,
            include_vcgt=has_vcgt,
            vcgt_red=out_vcgt[0], vcgt_green=out_vcgt[1], vcgt_blue=out_vcgt[2],
        )

        with open(args.output, "wb") as f:
            f.write(profile_bytes)
        print(f"Wrote ICC profile: {args.output} ({len(profile_bytes)} bytes)")

    # Export .cal
    if args.export_cal:
        export_cal(args.export_cal, red, green, blue, "Modified Calibration Curves")
        print(f"Exported .cal file: {args.export_cal}")

    if not args.output and not args.export_cal and not args.plot and not args.info:
        print("\nNo output specified. Use -o, --export-cal, --plot, or --info.")


if __name__ == "__main__":
    main()
