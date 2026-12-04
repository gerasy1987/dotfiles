#!/bin/bash
# Audio visualiser bars for waybar without waybar's built-in cava module (Fedora builds
# waybar without it). Runs the standalone `cava` in raw ASCII mode and maps each bar's
# level 0-6 onto a block glyph; waybar reads one line per frame from a custom module.
#
# Usage: cava-bars.sh lower|higher   (the two bands that flank the player module)

command -v cava >/dev/null 2>&1 || exit 0

case "$1" in
   lower) lo=5000; hi=10000 ;;
   *)     lo=50;   hi=4999  ;;
esac

# cava reads its settings from a file, so write a private one per band.
conf="${XDG_RUNTIME_DIR:-/tmp}/waybar-cava-${1:-higher}.conf"
cat >"$conf" <<EOF
[general]
framerate = 24
autosens = 1
bars = 6
lower_cutoff_freq = $lo
higher_cutoff_freq = $hi
sleep_timer = 2

[input]
method = pulse
source = auto

[output]
method = raw
raw_target = /dev/stdout
data_format = ascii
ascii_max_range = 6
bar_delimiter = 59
channels = stereo
reverse = 0

[smoothing]
noise_reduction = 77
monstercat = 0
waves = 0
EOF

# Strip the ";" delimiters, turn digits into glyphs, and only print when the picture
# changes so a steady or silent signal does not make the bar redraw.
export LC_ALL=C.UTF-8
exec cava -p "$conf" 2>/dev/null |
   sed -u 's/;//g; y/0123456/▁▂▃▄▅▆▇/' |
   awk '$0 != prev { print; fflush(); prev = $0 }'
