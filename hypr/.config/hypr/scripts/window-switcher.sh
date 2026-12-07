#!/bin/bash
# Alt-Tab style window switcher on Super+Tab.
# Windows are listed most recently used first with the previous window preselected:
# hold Super, press Tab (Shift+Tab) to walk the list, release Super to switch.
# Return and Escape work as in every other rofi menu, and typing filters the list.
#
# rofi's own window mode cannot do this: it lists windows in creation order, and
# Hyprland swallows every further Super+Tab as its own keybind. The bind therefore
# enters the empty "switcher" submap (conf/keybindings.lua), which lets the keys
# through to rofi; this script leaves the submap again when rofi closes.

leave_submap() { hyprctl dispatch 'hl.dsp.submap("reset")' >/dev/null 2>&1; }

# one switcher at a time; a second instance must not reset the submap under the first
exec 9>"${XDG_RUNTIME_DIR:-/tmp}/window-switcher.lock"
flock -n 9 || exit 0
trap leave_submap EXIT

clients=$(hyprctl clients -j 2>/dev/null |
   jq -c '[.[] | select(.mapped)] | sort_by(.focusHistoryID)')
count=$(jq 'length' <<<"$clients")
[ "${count:-0}" -gt 0 ] || exit 0

# the first row is the focused window, so start on the one before it
row=0
[ "$count" -gt 1 ] && row=1

choice=$(
   jq -r '.[] | "\(.workspace.name) · \(.class) · \(.title | gsub("[\\n\\r]"; " "))\u0000icon\u001f\(.class)"' <<<"$clients" |
      rofi -dmenu -i -p " " -format i -selected-row "$row" \
         -kb-row-down 'Super+Tab,Down,Control+n' \
         -kb-row-up 'Super+ISO_Left_Tab,Up,Control+p' \
         -kb-accept-entry '!Super+Super_L,!Super+Super_R,Return,KP_Enter' \
         -kb-element-next '' -kb-element-prev ''
)

case "$choice" in
   '' | *[!0-9]*) exit 0 ;;
esac

address=$(jq -r --argjson i "$choice" '.[$i].address // empty' <<<"$clients")
[ -n "$address" ] || exit 0

leave_submap
hyprctl dispatch "hl.dsp.focus({ window = \"address:$address\" })" >/dev/null
