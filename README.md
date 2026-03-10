# color-management-wayland

Color management for Wayland via ICC profiles.

Wayland currently has no protocol for adjusting monitor colors (gamma, saturation, contrast, etc.), and most desktop environments don't provide tools for it either. The only way to manage display colors under Wayland is through ICC profiles. This tool generates custom ICC v2 display profiles with modified VCGT (Video Card Gamma Table) curves, letting you tweak gamma, brightness, contrast, saturation, lift, and gain on a per-channel basis. In KDE is possible to load a custom ICC profile per display. You can try to download ICC profile for your monitor or do a display calibration with [DisplayCAL](https://displaycal.net/) to get a base profile (you will need a colorimeter), then use this tool to create a new profile with your adjustments.

The program reads Argyll `.cal` calibration curves extracted from existing ICC/ICM profile, applies your adjustments to the VCGT, and outputs a new profile that your compositor can load. It needs both a `.cal` file and `.icm` or `.icc` file. You can run the tool without a base profile, but the colors will be too dark. No external Python dependencies required.

## How it works

The tool separates two concerns in an ICC display profile:

- **TRC (Tone Reproduction Curve)** — tells the color management system what the display does. This is kept unchanged from the base profile so the CMS compensates correctly.
- **VCGT (Video Card Gamma Table)** — directly controls the video card LUT output. All user adjustments are applied here.

This avoids CMS mismatch artifacts (washed-out colors, crushed shadows) that occur when TRC is modified without updating VCGT to match.

## Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip
- [DisplayCAL](https://displaycal.net/) — used to extract VCGT calibration curves from ICC profiles

## Installation

```bash
uv sync
```

To include matplotlib for curve plotting:

```bash
uv sync --extra plot
```

On Arch Linux and derived distributions, you can install `displaycal` from the repos:

```bash
sudo pacman -S displaycal
```

## Usage

Extract the `.cal` curves from your base profile using `iccvcgt` from `displaycal`:

```bash
iccvcgt -x base-profile.icm monitor.cal
```

This reads the VCGT tag from `base-profile.icm` and writes it as an Argyll-compatible `.cal` file. The resulting `monitor.cal` is used as input to the tool alongside the original profile. The `.cal` file contains the 256-entry RGB calibration curves (VCGT) from your display profile.

The tool takes a `.cal` file (VCGT curves) and optionally a base ICC/ICM profile (for colorimetry — primaries, white point, TRC), applies your adjustments to the VCGT, and writes a new ICC profile.

Run the tool to generate a new ICC profile with your adjustments.

```bash
uv run icc-curve-tool -i monitor.cal --base-profile base-profile.icm -o output.icc
```

### Examples

I used the following command to create a profile for my laptop display to reduce color temperature, increase contrast and saturation:

```bash
uv run icc-curve-tool \
    -i monitor.cal \
    --base-profile base-profile.icm \
    --red-gamma 0.9 \
    --contrast 1.09 \
    --saturation 1.05 \
    -o output.icc
```

### Parameters

| Parameter        | Description                                                        |
| ---------------- | ------------------------------------------------------------------ |
| `-i`, `--input`  | Input `.cal` file with RGB calibration curves                      |
| `--base-profile` | Base ICC/ICM profile for colorimetry (primaries, white point, TRC) |
| `-o`, `--output` | Output ICC profile path                                            |
| `--export-cal`   | Export modified curves to a `.cal` file                            |
| `--gamma`        | Gamma adjustment for all channels (>1 = brighter, <1 = darker)     |
| `--red-gamma`    | Gamma for red channel only                                         |
| `--green-gamma`  | Gamma for green channel only                                       |
| `--blue-gamma`   | Gamma for blue channel only                                        |
| `--brightness`   | Brightness scale (>1 = brighter, <1 = darker)                      |
| `--contrast`     | Contrast (>1 = more contrast, <1 = less, 1 = unchanged)            |
| `--lift`         | Shadow lift (negative = deeper blacks, positive = raised blacks)   |
| `--gain`         | Highlight gain (>1 = brighter whites)                              |
| `--saturation`   | Color saturation (>1 = more vivid, <1 = more muted)                |
| `--invert`       | Invert the curves                                                  |
| `--include-vcgt` | Include VCGT tag in the output profile                             |
| `--plot`         | Plot curves with matplotlib                                        |
| `--info`         | Print curve statistics                                             |

## Running tests

```bash
uv run --extra dev pytest -v
```

## License

MIT
