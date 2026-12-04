#!/bin/bash
# Logout menu with buttons of a fixed size, centred on the focused monitor.
# wlogout only takes margins in pixels, so fixed margins give differently sized buttons
# on every resolution and scale (and squashed the label into the icon at scale 1.35).
# Here the margins are derived from the monitor's logical size instead.

BUTTONS=5
BTN_W=300 # logical px, per button
BTN_H=225
GAP=60    # horizontal space between buttons (30px margin each side in style.css)

read -r W H < <(hyprctl monitors -j 2>/dev/null |
   jq -r '.[] | select(.focused) | "\(.width / .scale | floor) \(.height / .scale | floor)"')

if [ -z "$W" ] || [ -z "$H" ]; then
   exec wlogout -b "$BUTTONS"
fi

side=$(((W - BUTTONS * (BTN_W + GAP)) / 2))
vert=$(((H - BTN_H) / 2))
[ "$side" -lt 0 ] && side=0
[ "$vert" -lt 0 ] && vert=0

exec wlogout -b "$BUTTONS" -L "$side" -R "$side" -T "$vert" -B "$vert"
