# Personal Dotfiles Repository

GNU Stow-based dotfiles for Arch Linux with Hyprland (Wayland compositor).

## Repository Structure

Each top-level folder is a **stow package** that mirrors the target directory structure relative to `$HOME`. Running `stow <package>` symlinks its contents to `~`.

```
dotfiles/
├── fish/.config/fish/          # Fish shell config
├── hypr/.config/hypr/          # Hyprland, hypridle, hyprpaper
├── waybar/.config/waybar/      # Status bar
├── foot/.config/foot/          # Terminal emulator
├── starship/.config/starship/  # Prompt
├── rofi/.config/rofi/          # App launcher
├── mako/.config/mako/          # Notifications
├── btop/.config/btop/          # System monitor
├── cava/.config/cava/          # Audio visualizer
├── kanshi/.config/kanshi/      # Display management
├── claude/.claude/             # Claude Code configuration
└── ...
```

## Usage

```bash
cd ~/dotfiles
stow fish foot starship  # Install selected packages
stow -D fish             # Uninstall a package
stow -R fish             # Restow (uninstall + install)
```

**Important:** Stow links individual files when the target directory already exists, and links the whole directory when it does not (so `readlink` on a file inside a folded directory shows a regular file; compare `realpath` to see what is stowed). When you **add a new file** to a package whose target directory is real, run `stow -R <package>` to create the missing symlink — otherwise the new file lives only in the dotfiles repo and is not active. Edits to existing files are picked up automatically.

## Machines and Branches

Three setups on two laptops share this repo, and `main` is live config, not a template. This section replaces the "Branches and Machines" section that the `asahi` copy of this file still carries.

- **EndeavourOS laptop (Arch + Hyprland, Intel iGPU + NVIDIA)** tracks `main` directly. Its username is `zhora`, and `bash/.bashrc` is its EndeavourOS skel file.
- **macOS on the MacBook** (username `gerasy`) stows the cross-platform packages from `main`: fish, kitty, starship, r, vscode, claude, fastfetch, macos-aerospace. It does **not** stow `bash` (GNU-only `ls` aliases break under BSD `ls`) or `btop/.config/btop/btop.conf` (btop rewrites it on exit with machine-specific theme paths); btop themes only, via `stow --ignore='btop\.conf' btop`. Linux-only packages (hypr, waybar, foot, rofi, mako, kanshi, konsave, tlpui, waypaper, wlogout) are never stowed there.
- **Fedora Asahi Remix on the same MacBook (aarch64, dual boot)** uses the `asahi` branch, which layers its own hypr, foot, and fish startup changes on `main` and merges `main` in periodically. Its username is `zhora`. It never runs at the same time as macOS, so nothing can be done on both at once. `sudo` prompts for a password in Claude sessions there, so hand `dnf install` commands to the user and build R packages into the user library.

Rules that follow:

- Keep every shared package portable (branch on `uname -s`, as fastfetch's OS Age command does). The user names differ, so keep paths user-independent: `${userHome}` in the VS Code settings (as in `r.consolePath`), `$HOME` in scripts.
- Never `stow --adopt` a diverged file on the Mac, because the Mac-local version would replace the Linux one on `main`. Mac-only packages get a `macos-` prefix.
- The repo is edited from all three setups, so run `git fetch && git status -sb` and fast-forward before editing anything.
- Hardware- and path-specific lines (`AQ_DRM_DEVICES`, `LIBVA_DRIVER_NAME`, the polkit agent path) differ between `main` and `asahi`. Comment them out on the other branch rather than deleting them.
- `claude/.claude/settings.json` and the VS Code `settings.json` conflict when `main` is merged into `asahi`, because the apps on each machine write their own state into them. `asahi` keeps its own values for that state (model, effort, theme, panel location) and takes everything else from `main` (permissions, hooks, env, editor and R settings).

## Key Applications

| Package | Purpose |
|---------|---------|
| `hypr` | Hyprland compositor, idle daemon, wallpaper |
| `fish` | Shell with syntax highlighting and autosuggestions |
| `waybar` | Customizable status bar with modules |
| `foot` | Fast, minimal Wayland terminal |
| `rofi` | Application launcher and dmenu replacement |
| `mako` | Lightweight notification daemon |
| `kanshi` | Automatic display configuration |

## Claude Code Configuration

The `claude/` package contains Claude Code CLI settings, synced via stow to `~/.claude/`.

### Structure

```
claude/.claude/
├── agents/        # Subagents, plus checklists/ that two of them read
├── commands/      # Slash commands, one Markdown file each
├── hooks/         # Hook scripts called from settings.json
├── rules/         # Global rules (applied to all projects)
├── scripts/       # Maintenance scripts run by hand
├── skills/        # Packaged skills: SKILL.md plus scripts and references
├── templates/     # Files that rules, agents, and commands point to
└── settings.json  # Permissions, hooks, model settings
```

The frontmatter of each agent, command, and skill (`description:`, plus `model:` and `effort:` for agents) is the source of truth for what it does. The lists below are a map, not a catalogue.

### Agents

Specialized subagents for review and quality checks:

- **Slides:** `slide-auditor`, `proofreader`, `pedagogy-reviewer`, `domain-reviewer`, `tikz-reviewer`, `beamer-translator`, `quarto-critic`, `quarto-fixer`
- **Research:** `experiment-reviewer`, `r-reviewer`, `pii-reviewer`, `pap-design-auditor`, `pap-entailment-auditor`, `pap-logistics-auditor`
- **General:** `verifier`

### Rules

Global instructions applied to every Claude Code session:

- `academic-prose-style.md` - Prose conventions for LaTeX manuscripts
- `comment-brevity.md` - Brief code comments
- `data-privacy.md` - Ask before reading data files, never open PII directories
- `qmd-manuscript-authors.md` - Author block for Quarto PDF manuscripts
- `quality-gates.md` - Minimum quality thresholds
- `r-code-conventions.md` - R code standards
- `r-figure-debug.md` - Debugging protocol for R figures
- `verification-protocol.md` - Compile/render verification requirements
- `word-docx-template.md` - All-black reference template for `.docx` output
- `zotero-access.md` - Read-only access to the local Zotero library

### Commands and Skills

Both are invoked as `/name`. A command is a single Markdown file in `commands/`. A skill that ships scripts or reference files gets its own folder in `skills/`.

- **Commands for slides:** `create-lecture`, `translate-to-quarto`, `extract-tikz`, `qa-quarto`, `slide-excellence`, `visual-audit`, `pedagogy-review`, `devils-advocate`, `proofread`, `validate-bib`
- **Commands for research:** `data-validator`, `pipeline-runner`, `output-syncer`, `stats-auditor`, `manuscript-reviewer`, `prereg-checker`, `pap-audit`, `review-experiment`, `review-r`, `replicate`, `draft-survey`
- **General commands:** `compile-latex`, `process-pdf`, `done`, and the prompt family `prompt`, `prompt-only`, `prompt-refine` (`prompt-references/` holds the formatting rules that `prompt` and `prompt-only` load)
- **Skills:** `clean-paper-comments`, `pangram-check`

### Hooks

- `pdf-to-text.sh` (PreToolUse on Read) - Converts a PDF to cached text and redirects the read to it
- `post-edit-verify.sh` (Stop) - Blocks when a `.tex`, `.qmd`, `.R`, or `.svg` file was edited without a compile or render afterwards

### Memory

Global memory (`MEMORY.md` and its notes) is private and is **not** part of this repo, which is public. It lives in the Dropbox folder `claude-memory/`, and on every machine `~/.claude/memory` is a symlink to that folder. Set a machine up once, after Dropbox has synced the folder:

```bash
~/dotfiles/claude/.claude/scripts/link-memory.sh --dry-run   # preview
~/dotfiles/claude/.claude/scripts/link-memory.sh
```

The script finds the Dropbox folder (`~/Library/CloudStorage/Dropbox` on macOS, `~/Dropbox` under Maestral, or a path given as an argument), copies notes that Dropbox lacks out of the old `~/.claude/memory`, keeps the old folder as `~/.claude/memory.pre-dropbox-<date>`, and creates the symlink. It never overwrites a file in Dropbox: a local file that differs is saved beside it as `<name>.from-<host>.md`, and index lines that Dropbox lacks go to `MEMORY.from-<host>.md`, both for a manual merge.

- Never add memory notes, or text quoted from them, to this repo. `claude/.claude/memory*` is git-ignored as a safeguard.
- Not yet switched: the EndeavourOS laptop. After pulling `main` there, wait until Maestral reports that it is up to date (`maestral status`), then run the script as above. Delete this item once it is done.
- One-time switch for the `asahi` branch, which still tracks memory files. It needs no merge of `main` and touches only `.gitignore`, the script, and the memory folder (delete this item once it is done):

  ```bash
  cd ~/dotfiles && git fetch origin
  git status -sb    # stop if .gitignore has local changes: the checkout below would overwrite them
  maestral status   # wait until it reports that it is up to date
  git checkout origin/main -- .gitignore claude/.claude/scripts/link-memory.sh
  claude/.claude/scripts/link-memory.sh
  git -C claude/.claude rm -r -q --cached -- memory
  git commit
  ```
- When two machines edit a file before syncing, Dropbox keeps both and marks one as a conflicted copy. Check with `ls ~/.claude/memory/ | grep -iE 'conflict(ed|ing) copy'` and merge by hand.

### Excluded from Git

These files remain local (not synced):

- `.credentials.json` - Auth tokens
- `settings.local.json` - Session-specific permissions
- `history.jsonl` - Conversation history
- `projects/` - Project-specific rules
- `cache/`, `todos/`, `session-env/` - Transient state
- `skills/synced/`, `skills/.trash/` - Skill cache and trash managed by the Claude app

## Adding New Packages

1. Create folder: `mkdir -p newpkg/.config/newpkg`
2. Add config files mirroring target paths
3. Stow: `stow newpkg`
