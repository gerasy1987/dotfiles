#!/usr/bin/env sh
#
# Point ~/.claude/memory at the shared Dropbox folder claude-memory/.
# Run once per machine, after Dropbox has synced that folder. Safe to re-run.
#
# Usage: link-memory.sh [--dry-run] [DROPBOX_DIR]
#
# Notes found only in the old ~/.claude/memory are copied into Dropbox first.
# Nothing in Dropbox is overwritten: a local file that differs from its Dropbox
# copy is saved beside it as <name>.from-<host>.md for a manual merge.
set -eu

dry_run=0
dropbox=""
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry_run=1 ;;
    -h | --help) sed -n '3,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) dropbox=$arg ;;
  esac
done

say() { printf '%s\n' "$*"; }
die() { printf 'link-memory: %s\n' "$*" >&2; exit 1; }
run() { if [ "$dry_run" -eq 1 ]; then say "  would run: $*"; else "$@"; fi; }

[ "$dry_run" -eq 0 ] || say "Dry run: nothing is changed, the lines below show what a real run would do."

if [ -z "$dropbox" ]; then
  for candidate in "$HOME/Library/CloudStorage/Dropbox" "$HOME/Dropbox" "$HOME/Dropbox (Maestral)"; do
    if [ -d "$candidate" ]; then dropbox=$candidate; break; fi
  done
fi
[ -n "$dropbox" ] || die "no Dropbox folder found, pass its path as an argument"

target="$dropbox/claude-memory"
link="$HOME/.claude/memory"
host=$(uname -n | cut -d. -f1)

[ -f "$target/MEMORY.md" ] ||
  die "$target/MEMORY.md is missing, wait for Dropbox to finish syncing and run again"
target_real=$(cd "$target" && pwd -P)

report_conflicts() {
  conflicts=$(ls "$target" | grep -iE 'conflict(ed|ing) copy' || true)
  if [ -n "$conflicts" ]; then
    say "Dropbox conflict copies to merge by hand:"
    say "$conflicts" | sed 's/^/  /'
  fi
}

# Where the old notes are, if anywhere.
old=""
if [ -L "$link" ]; then
  link_real=$(cd "$link" 2>/dev/null && pwd -P || true)
  if [ "$link_real" = "$target_real" ]; then
    say "Already linked: $link -> $target"
    report_conflicts
    exit 0
  fi
  old=$link_real
elif [ -d "$link" ]; then
  old=$link
elif [ -e "$link" ]; then
  die "$link exists and is neither a folder nor a symlink"
fi

copied=0
same=0
differing=0
if [ -n "$old" ]; then
  say "Migrating notes from $old"
  for file in "$old"/*; do
    [ -f "$file" ] || continue
    name=$(basename "$file")
    [ "$name" = "MEMORY.md" ] && continue
    if [ ! -e "$target/$name" ]; then
      run cp -p "$file" "$target/$name"
      say "  copied   $name"
      copied=$((copied + 1))
    elif cmp -s "$file" "$target/$name"; then
      same=$((same + 1))
    else
      case "$name" in
        *.md) variant="${name%.md}.from-$host.md" ;;
        *) variant="$name.from-$host" ;;
      esac
      run cp -p "$file" "$target/$variant"
      say "  differs  $name (saved as $variant)"
      differing=$((differing + 1))
    fi
  done

  # Index lines for notes that the Dropbox index does not list yet.
  if [ -f "$old/MEMORY.md" ]; then
    missing=$(grep -E '^- \[' "$old/MEMORY.md" | while IFS= read -r line; do
      note=$(printf '%s\n' "$line" | sed -n 's/^- \[[^]]*\](\([^)]*\)).*/\1/p')
      [ -n "$note" ] || continue
      grep -qF "($note)" "$target/MEMORY.md" || printf '%s\n' "$line"
    done)
    if [ -n "$missing" ]; then
      variant="MEMORY.from-$host.md"
      if [ "$dry_run" -eq 1 ]; then
        say "  would write $variant"
      else
        printf '%s\n' "$missing" > "$target/$variant"
      fi
      say "  index    $(printf '%s\n' "$missing" | wc -l | tr -d ' ') line(s) to add to MEMORY.md by hand (saved as $variant)"
    fi
  fi
  say "  $copied copied, $same already in Dropbox, $differing differing"
fi

# Replace the old folder or link with the symlink.
run mkdir -p "$HOME/.claude"
if [ -L "$link" ]; then
  run rm "$link"
elif [ -d "$link" ]; then
  backup="$HOME/.claude/memory.pre-dropbox-$(date +%Y-%m-%d)"
  [ ! -e "$backup" ] || backup="$backup-$$"
  run mv "$link" "$backup"
  say "Old folder kept as $backup"
fi
run ln -s "$target" "$link"
say "Linked: $link -> $target"

# A checkout that still tracks memory files (an unmerged branch) needs one git command.
claude_real=$(cd "$HOME/.claude" && pwd -P)
if command -v git > /dev/null 2>&1 && git -C "$claude_real" rev-parse --show-toplevel > /dev/null 2>&1; then
  tracked=$(git -C "$claude_real" ls-files -- memory | wc -l | tr -d ' ')
  if [ "$tracked" -gt 0 ]; then
    say "This checkout still tracks $tracked memory file(s). Untrack them with:"
    say "  git -C \"$claude_real\" rm -r -q --cached -- memory"
  fi
fi

report_conflicts
