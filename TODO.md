# TODO — Final project checklist (by rubric)

Status as of 2026-12-01. `[x]` done, `[~]` partial, `[ ]` not started.
Tolerance policy: **correct magnitude, not exact numbers.** An estimate passes if
it has the paper's sign and lies within ×3 of it (looser when the paper's own
estimate is insignificant). Rule in `src/replication_scorecard.py`; results in
`_output/report/scorecard.csv` (currently **82/97 pass**).

## Replication (20 pts): assigned exhibits T1–5, T9–11, F1–4, FIA5

| Exhibit | Status | Where / what's left |
|---|---|---|
| Table 1 (descriptive stats) | [x] | `doit tables`; bounded feature sample, not the full market (`_output/replication/tables_comparison.md`). |
| Table 2 (ITI detects 13D days) | [x] | `doit tables`; turnover columns depend on unverified extracted share counts. |
| Table 3 (feature-group ITIs) | [x] | `doit iti_train_groups table3`. |
| Table 4 (turnover matching) | [x] | `doit tables`; greedy within-filing match, documented. |
| Table 5 (reversal) | [x] | `_output/replication/table5.csv`; 8/9 pass (ret×ES% 3.4×; ret×rvol not comparable, units). |
| Table 9 (vs PIN measures) | [x] | `doit insider_labels short_labels iid_features iti_train_reduced table9`. Reduced-feature (32 CRSP+IID) OOF ITIs, because the posted ITIs are blank on the authors' training samples; NYSE 2005-2012 (insiders 2007-2012); BCL omitted (no public source). See `_output/replication/tables9_10_comparison.md`. |
| Table 10 (return predictability) | [x] | Panel (a) cols 1-6 (`lambda` now in controls as in the authors' .do file; col 6 PIN sample 2005-2011) and Panel (b) with reduced-feature ITI(insider, buy/sell). See `_output/replication/tables9_10_comparison.md`. |
| Table 11 (decile sorts) | [x] | 5/10 H-L comparisons pass; ITI(13D) and ITI(impatient) right sign and significant, smaller. |
| Figure 1 (annual R²) | [x] | ITI beats controls every year; level ~½ the paper's. |
| Figure 2 (partial dependence) | [x] | Volume shape matches; volatility curve flat (documented miss). |
| Figure 3 (surrogate tree) | [x] | Qualitatively similar; first split differs. |
| Figure 4(a)(b) (earnings) | [x] | Close match. |
| Figure 4(c) (news) | [x] | `doit figure4`; 2005-2015 (paper 2000-2015), seven-control screen. |
| Figure IA.5 (M&A) | [x] | Close match after announcement. |
| Tolerance unit tests | [x] | `tests/test_replication_tolerance.py`; known misses are strict xfails with reasons. |

## Update (10 pts)
- [ ] Rerun Tables 5, 10, 11 and Figure 4 through the latest data. The authors'
      extended ITI (1993–2024) is already prepared (`_data/public/iti_extended_*`);
      needs CRSP daily + TAQ indicators for 2020–2024 on the data machine.
- [x] `src/replicate_exhibits.py` reads `SAMPLE_START/SAMPLE_END` from `settings.py`
      (`START_DATE`, `PAPER_END_DATE`). `replicate_figure4.py` and `replicate_tables.py`
      still hardcode the same dates.
- [ ] One or two sentences in report §4: did the results hold after publication?

## Data validation (10 pts)
- [x] Checks against independent benchmarks run as tests (`tests/test_data_validation.py`):
      13D trade frequency vs paper, impatient > patient, TAQ vs CRSP volume,
      coverage with no break in training years, universe match with the authors'
      file, yearly correlation with the authors' ITI.
- [x] Table + figure of what the checks found (`src/validation_exhibits.py` →
      report Table 2 and Figure 1).
- [~] Weakness: tolerances were written after the pilot numbers had been looked at,
      and the TAQ/CRSP pilot has only 6 stock-days. Consider a larger reconciliation sample.

## Extension (30 pts): public ChartBook site on GitHub Pages
- [x] README **Extension** section drafted. **Team: confirm it matches the consultation agreement.**
- [x] `chartbook.toml` registers 8 dataframes (with sources) + 5 charts + notebook.
- [x] `.github/workflows/pages.yml` builds the site from a clean clone and deploys on push to main.
- [ ] **Repo settings → Pages → Source: "GitHub Actions"** (one-time, needs repo admin).
- [ ] Add a site page for the scorecard/extension narrative in `docs_src/site/`
      (currently `goals.md` is still the template; fill it in or delete it).
- [ ] Optional: a downloadable CSV of our ITI(13D) aggregated (e.g. monthly
      cross-sectional mean); no licensed row-level data.

## Report and site (9 pts)
- [x] `reports/report.tex` covers overview, successes/challenges, data sources,
      validation, all generated exhibits with takeaway captions; numbers are macros
      from `src/report_tables.py`.
- [ ] Fill §4 Updated Results once the update exists.
- [~] Notebook `_output/01_iti_replication.ipynb` is registered; check it renders on the site.

## Engineering (36 pts)
- [~] **Runs end to end from a clean clone** (8): `doit publish` and
      `doit build_chartbook_site` work without data. Plain `doit` (the
      `research` default) needs `_data/` and fails on a clean clone. **Decide:**
      make the default the clean-clone path, or document the data handoff clearly
      for the grader.
- [x] Cleaning separate from analysis (`build_*`/`parse_*` vs `replicate_*`).
- [x] Report statistics generated by code (`_output/report/stats.tex`).
- [x] Tests motivated; CI runs `doit check` on push/PR.
- [x] No `.env`, raw data or secrets in git history (checked 2026-11-26).
- [~] Settings: `START_DATE`/`END_DATE` are in `settings.py`, but some scripts
      hardcode dates and `_data` paths instead of using them (`replicate_exhibits.py`,
      `build_panel.py`, `train_iti.py`).
- [x] Cruft scaffold, README run instructions, `requirements.txt`.
- [x] Module docstrings in every Python file.
- [ ] `.env.example`: add `END_DATE` note (it must *not* be read from `.env`).

## Individual (85 pts)
- [ ] Every member has authored ≥1 merged PR **and** reviewed ≥1 teammate PR.
- [ ] Every PR reviewed by someone else before merge (do not self-merge).
- [ ] Each member can explain every part (paper, data filters, tolerances,
      extension, "what reruns if END_DATE changes and how doit knows").
