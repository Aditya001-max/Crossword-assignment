# Submission Checklist — dubdub AI Engineer Assignment

> **Author:** Aditya Raj Kaushik | **Recipient:** `supan@godubdub.com`
> **Exact Subject:** `Crossword Assignment - Aditya Raj Kaushik`
> **Submission Date:** `2027-01-01` (day-before puzzle: **`2026-12-31`**)
> **GitHub:** https://github.com/Aditya001-max/Crossword-assignment
> **Live Demo:** https://crossword-agent.vercel.app/

## Automated & Verified Checks
- [x] Exactly **3 official final puzzles** in `submission/`: `final-1.json` (`2026-12-14`), `final-2.json` (`2026-12-15`), `final-3.json` (**`2026-12-31`**, frozen `official-v2` `V5`, `player_prompt_sha256=661c4e0ebbf54fb9...`)
- [x] Unmodified `crossword-assignment/check_puzzle.py` passes **3/3 (`exit 0`)** on `submission/final-1..3.json`
- [x] Semantic audit: unique answers (`True`), matching UTC publication dates (`True`), HTTPS URLs (`8/8` each), clue leaks (`[]`)
- [x] `official-v2` 5-round autonomous training (`2026-12-17..21`, zero manual edits, constant Player SHA-256 `661c4e0ebbf54fb9...`) recorded in `improvement_log.json` / `improvement_log.md`
- [x] `technical_report.pdf` (1 page) matches `experiments/official-v2/ablation_v0_vs_v5.json` (`2026-12-14..16` paired `V0` vs `V5`, `3.33±2.05 → 1.83±1.07`, **`−45.0%`**, `4/18 → 9/18` in band, `2W-1T-0L`) verbatim
- [x] Prior `2026-12-16` ablation puzzle and `2026-12-30` supplementary puzzle archived cleanly under `experiments/official-v2/` (no 4th final puzzle in `submission/`)
- [x] `submission/draft_email.txt` updated with **both** GitHub and live Vercel URLs and exact 3-puzzle attachment list (**not** sent automatically)
- [x] Live website **`https://crossword-agent.vercel.app/`** verified running (`GET /api/health` = `200`, `ok: true`, `trained_v5_available: true`)

## Manual Actions Required From You Before Sending
- [ ] **Revoke / rotate previously exposed credentials** (we cannot confirm revocation in external dashboards):
  - Classic GitHub PAT previously placed in `.env.example` comment & fine-grained PAT pasted in chat
  - `GEMINI_API_KEY` previously shown once in a `404` traceback before header auth (`MST-004`)
  - *(Optional)* Rotate `GUARDIAN_API_KEY` if shared anywhere outside `.env`
- [ ] **Send the email manually** from your application address to `supan@godubdub.com` with subject `Crossword Assignment - Aditya Raj Kaushik` and the exact attachments listed in `draft_email.txt`
