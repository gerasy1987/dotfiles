# Pangram REST API (as verified 2026-10-27)

Source: https://docs.pangram.com/api-reference/ai-detection and the `pangram-sdk` 1.0.0 source on PyPI.

- Base URL: `https://text.external-api.pangram.com`
- Auth: header `x-api-key: <key>`; `Content-Type: application/json`
- `GET /models` -> `{"models": ["default", "pangram-4", ...]}`. The catalog depends on the key's entitlements, so never hard-code it. `default` always tracks the current model.
- `POST /task` body `{"text": str, "model": str, "public_dashboard_link": bool}` -> `{"task_id": str}`. Omitting `model` is deprecated (hard requirement planned after 2026-09-30), so the script always sends one.
- `GET /task/{task_id}` -> poll every 0.5 s until `stage` is `STAGE_SUCCESS` or `STAGE_FAILED`.

## Success response fields

Top level: `stage`, `text` (possibly normalised; window offsets refer to this), `version` (e.g. `4.0`), `headline`, `prediction` (long form), `prediction_short` (`AI`, `Human`, `Mixed`), `fraction_ai`, `fraction_ai_assisted`, `fraction_human` (0-1), `num_ai_segments`, `num_ai_assisted_segments`, `num_human_segments`, `dashboard_link` (only when requested), `windows`.

Each window: `text`, `label` (`AI-Generated`, `AI-Assisted`, `Human Written`), `ai_assistance_score` (0 = no AI, 1 = fully AI), `confidence` (`High`/`Medium`/`Low`), `start_index`, `end_index` (exclusive), `word_count`, `token_length`, `is_humanized`, `humanizer_score` (Pangram 4 only).

## Errors

401 bad key, 402 payment required, 403 model not enabled, 413 too large (bulk), 422 invalid text or model, 429 rate limit, 503 model unavailable. On `STAGE_FAILED`, `headline` carries the reason (e.g. no valid text).

## Billing

Every `POST /task` is billed by words. Re-render saved responses with `--from-json` instead of resubmitting.

## Undocumented window fields seen in live 4.1 responses (2026-10-27)

`class_probabilities` (three floats, apparently human / AI-assisted / AI, summing to 1) and `calibrated_confidence` (0-1). The report prints `calibrated_confidence` when present. `fraction_human` can come back as a tiny float like 2.6e-25 rather than 0.
