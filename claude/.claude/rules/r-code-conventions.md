---
paths:
  - "**/*.R"
  - "**/*.r"
---

# R Code Standards

**Standard:** Senior Principal Data Engineer + PhD researcher quality

These standards apply to all R scripts in this repository.

---

## 1. Script Structure

Every script MUST follow this section layout:

```r
# ==============================================================================
# [Descriptive Title]
# ==============================================================================
#
# Author:   [Your Name]
# Source:   [Paper(s) replicated / adapted from]
#
# Purpose:
#   [2-4 sentence description]
#
# Inputs:
#   - [data source, path, or URL]
#
# Outputs:
#   - [file.pdf]  -- [description]
#   - [file.rds]  -- [description]
#
# Runtime: ~X min
# ==============================================================================
```

### Section Markers

Use all-caps section headers with trailing dashes to ~75 characters:

```r
# PREAMBLE ----------------------------------------------------------------
# LOAD DATA ---------------------------------------------------------------
# ESTIMATION --------------------------------------------------------------
# FIGURES -----------------------------------------------------------------
# EXPORT ------------------------------------------------------------------
```

Section headers must use stable semantic names for navigation. Do not add decorative or chronological banners that describe when or why content was added; normal file ordering and Git history carry that information.

### Comment Density

Comment the non-obvious *why*, not the *what* — the reader is fluent and does not need line-by-line narration. Keep the header to the structured fields above; do **not** add essay-style HOW-TO-RUN / ASSUMPTIONS / VERIFICATION prose. Inline, comment only a subtle decision, a magic value (e.g. `999 = missing`), a guard's rationale, or a workaround. See [`comment-brevity.md`](comment-brevity.md) for the cross-language statement.

## 2. Console Output Policy

**Scripts are NOT notebooks.**

- **Allowed:** `message()` for progress milestones only, one per completed unit of work (a run, a family); progress inside a unit is a `progressr` bar
- **Forbidden:** `cat()`, `print()`, ASCII banners, per-iteration output. A top-level expression in an `Rscript` run auto-prints, so assign results instead of leaving them bare
- Silence third-party `cat()` output with `invisible(utils::capture.output(...))`; `progressr` reports in interactive sessions only by default, so logs of `Rscript` runs stay clean without a setting

## 3. Reproducibility

- `set.seed()` called ONCE at top (YYYYMMDD format)
- All packages loaded at top via `pacman::p_load()`:

```r
if (!require("pacman")) install.packages("pacman")

pacman::p_load(
  tidyverse,
  estimatr,
  labelled,
  haven,
  knitr, kableExtra,
  modelsummary
)
```

- All paths relative to project root (Quarto uses `execute-dir: project`)
- `dir.create(..., recursive = TRUE)` for output directories

## 4. Function Design

- `snake_case` for functions, arguments, and internal objects; verb-noun pattern for functions (`compute_diff_in_means`, `run_omnibus_family`)
- Descriptive names throughout: no dotted names (`tr.var`), no abbreviations (`tr` for treatment), no single-letter or cryptic objects (`Y`, `B`, `T_matrix`, `Cdist`), no alias that only renames an existing object (`B <- n_perms`)
- Third-party calls keep the package's own argument names (`NPC(tr.var = ...)` stays dotted); never rename them in a style pass
- Roxygen-style documentation (`#'` with `@param`, `@return`, `@examples`) placed above the function, never inside its body
- Split a long function into small verb-noun helpers so the pipeline reads top to bottom
- Default parameters, no magic numbers
- Named return values (lists or tibbles)

### Iteration

- No `for` loops where a vectorised or matrix expression does the job (e.g. `crossprod()` over a batch of permutations instead of a loop of `colMeans()`)
- Otherwise use the `future.apply` family (`future_lapply`, `future_sapply`, `future_vapply`), not `pbapply` or `parallel::mclapply()`; for a progress bar wrap the call in `progressr::with_progress()` with a `progressr::progressor()`
- The script sets the plan once in its preamble, `future::plan(future::multisession, workers = parallelly::availableCores(omit = 2))`, and returns to `future::plan(future::sequential)` when the parallel work is done; a function never sets a plan, so it runs sequentially unless its caller chose otherwise (`future::availableCores()` is deprecated in favour of the `parallelly` one)
- Pass `future.seed = TRUE` whenever the function draws random numbers: every element then gets a random stream of its own, so a result depends on the seed alone, not on the plan, the number of workers or how the work is split, and a reference implementation can be fed the same draws by repeating the call with the same seed. Where every element sets its own seed, pass `future.seed = NULL`

### Verification code

- Cross-checks against a reference implementation do not live in the analysis body. Put them in a commented-out block at the end of the script: package load, helpers, and one self-contained function that takes the saved result object and reports the differences
- The block's comment records the date, settings, and tolerances of the last verification; production runs use the custom implementation only

## 5. Domain Correctness

- Verify estimator implementations match formulas in paper/slides
- Use `estimatr::lm_robust()` with `se_type = "HC2"` for treatment effect estimation
- Check CLAUDE.md for known package pitfalls specific to the project
- Permutation tests: round test statistics (e.g. `round(stat, 10)`) before ranking or comparing, so that mathematically exact ties on coarse scales are not broken by floating-point summation order; verify a custom implementation against the reference package with the same seed and permutation count and record the tolerances

## 6. Visual Identity

### Color Palettes

```r
# Primary: ggsci cosmic palette
pal <- ggsci::pal_cosmic(alpha = 1, palette = "signature_substitutions")

# Secondary: ggsci AAAS palette
pal_alt <- ggsci::pal_aaas(alpha = 1)

# Tertiary: RColorBrewer Dark2
pal_dark2 <- RColorBrewer::brewer.pal(name = "Dark2", n = 8)[c(2, 8, 1, 3:7)]
```

### Custom Theme

```r
base_size <- 16
base_family <- "palatino"

plot_theme <-
  hrbrthemes::theme_ipsum_rc(
    base_family = base_family,
    strip_text_face = "bold",
    axis_title_just = "center",
    axis_title_size = base_size,
    axis_title_face = "bold",
    caption_size = base_size - 3,
    caption_face = "italic",
    caption_family = base_family
  ) +
  ggplot2::theme(
    legend.title = element_blank(),
    axis.text.x = element_text(face = "bold"),
    axis.text.y = element_text(face = "bold"),
    legend.text = element_text(face = "bold", size = base_size),
    legend.position = "bottom"
  )
```

Font rendering requires `showtext::showtext_auto()` before any plotting.

### Figure Dimensions

```r
ggsave(filepath, width = 12, height = 5)
```

Always specify explicit `width` and `height` in `ggsave()`.

## 7. Tables

### kable + kableExtra Pipeline

```r
knitr::kable(
  df,
  format = "latex",       # or "html"
  booktabs = TRUE,
  col.names = names(df),
  align = "lcccc",
  digits = 2,
  linesep = ""
) |>
  kableExtra::kable_classic(latex_options = c("HOLD_position"), font_size = 11) |>
  kableExtra::column_spec(1, bold = TRUE, width = "8em") |>
  kableExtra::footnote(
    general = "Note text here",
    escape = FALSE,
    fixed_small_size = FALSE,
    threeparttable = TRUE
  )
```

Use `modelsummary` for regression tables with custom `gof_map` and `coef_map`.

## 8. RDS Data Pattern

**Heavy computations saved as RDS; rendering loads pre-computed data.**

```r
readr::write_rds(result, file.path(out_dir, "descriptive_name.rds"))
# Load with: readr::read_rds(path)
```

- Save tidy long tibbles (one row per test or outcome, with columns that identify the run: family, contrast, sample, alternative) and attach `attr(., "meta")` listing hypothesis, outcomes, directions, contrasts, samples, seed, and permutation count, so the manuscript never hardcodes a number
- In Quarto, read the RDS once in the setup chunk and quote values through a small formatter (e.g. `omnibus_p()` built on `fround()`) rather than recomputing or retyping them
- Build table notes inside the chunk from the same object; format counts with `format(x, big.mark = ",", trim = TRUE, scientific = FALSE)` (plain `format()` pads vectors with spaces and prints `1e+05`)

## 9. Code Style

- 2-space indentation (no tabs)
- Prefer native pipe `|>` in new code; `%>%` acceptable in existing code
- Lines under 100 characters where possible
- Consistent spacing around operators
- No legacy patterns: always `TRUE`/`FALSE`, never `T`/`F`

## 10. Code Quality Checklist

```
[ ] Header with all fields
[ ] Section markers (ALL-CAPS with dashes)
[ ] Packages at top via pacman::p_load()
[ ] set.seed() once at top
[ ] All paths relative to project root
[ ] Functions documented with Roxygen
[ ] No cat/print output
[ ] Figures: explicit dimensions, project palette/theme
[ ] RDS: computed objects saved for downstream use
[ ] Comments explain WHY not WHAT
[ ] No for loops where vectorised code or future.apply works
[ ] Third-party argument names untouched
[ ] Verification code in the commented block at the end, not in the analysis body
```

## 11. Common Pitfalls

| Pitfall | Impact | Prevention |
|---------|--------|------------|
| Hardcoded absolute paths | Breaks portability | Use paths relative to project root |
| Missing `showtext_auto()` | Fonts don't render in plots | Call before any plotting |
| Wrong SE type | Invalid inference | Use `se_type = "HC2"` by default |
| Mixed pipe styles | Inconsistent code | Prefer `\|>` in new code |
