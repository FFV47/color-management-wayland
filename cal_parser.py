"""Argyll .cal file parser and exporter."""

from datetime import datetime


def parse_cal_file(path):
    """Parse an Argyll .cal file and return (input_values, r, g, b) as lists of floats 0..1."""
    with open(path, "r") as f:
        lines = f.readlines()

    in_data = False
    inputs, reds, greens, blues = [], [], [], []
    for line in lines:
        line = line.strip()
        if line == "BEGIN_DATA":
            in_data = True
            continue
        if line == "END_DATA":
            break
        if in_data and line:
            parts = line.split()
            if len(parts) >= 4:
                inputs.append(float(parts[0]))
                reds.append(float(parts[1]))
                greens.append(float(parts[2]))
                blues.append(float(parts[3]))

    return inputs, reds, greens, blues


def export_cal(path, red, green, blue, description="Modified Calibration Curves"):
    """Export curves to Argyll .cal format."""
    now = datetime.now().strftime("%a %b %d %H:%M:%S %Y")
    count = len(red)
    with open(path, "w") as f:
        f.write("CAL    \n\n")
        f.write(f'DESCRIPTOR "Argyll Device Calibration Curves"\n')
        f.write(f'ORIGINATOR "icc_curve_tool"\n')
        f.write(f'CREATED "{now}"\n')
        f.write(f'DEVICE_CLASS "DISPLAY"\n')
        f.write(f'COLOR_REP "RGB"\n')
        f.write(f'DESCRIPTION "{description}"\n\n')
        f.write(f"NUMBER_OF_FIELDS 4\n")
        f.write(f"BEGIN_DATA_FORMAT\n")
        f.write(f"RGB_I RGB_R RGB_G RGB_B \n")
        f.write(f"END_DATA_FORMAT\n\n")
        f.write(f"NUMBER_OF_SETS {count}\n")
        f.write(f"BEGIN_DATA\n")
        for i in range(count):
            inp = i / (count - 1)
            f.write(f"{inp:.5f} {red[i]:.7f} {green[i]:.7f} {blue[i]:.7f} \n")
        f.write(f"END_DATA\n")
