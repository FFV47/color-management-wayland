#!/usr/bin/env bash

DATETIME=$(date +"%Y-%m-%d_%H-%M-%S")

rm -f $HOME/*.icc

uv run icc-curve-tool -i monitor.cal --base-profile base-profile.icm --red-gamma 0.9 --contrast 1.09 --saturation 1.05 -o "$HOME/profile_${DATETIME}.icc"
