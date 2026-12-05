# Dynamic Visualizations for the Agent Adoption Study

*Proposal review and implementation report — 2026-12-05*

## 1. Goal

Replace (or complement) the static LaTeX/PDF report figures with **interactive,
fully in-browser visualizations**: no server, no build step for visitors. A reader
visits a URL (or opens a single downloaded HTML file) and explores the study's
data — filters, brushing, linked views across figures, shareable state.

Hard constraints agreed during design:

- **Completely client-side.** Static HTML + JSON at minimum; no backend of any kind.
- **Durable artifact.** Must outlive the project (hosted on GitHub Pages, or bundled
  as a single file deposited on Zenodo alongside the paper data).
- **Additive.** The existing matplotlib → LaTeX pipeline stays untouched; paper
  output is not at risk.

## 2. Current state (what we have to work with)

- `reports/` (~8,850 lines): ~12 report scripts, all rendering
  matplotlib/seaborn → static PDFs via `common.generate_visualization_report()`.
- Data layer is already tabular CSVs per experiment
  (`common.load_data()` / `write_dataframe()`), e.g. `timeline_info.csv` (21 MB),
  consolidated metrics, per-language ratios, org adoption, tool metrics.
- `temp/` also holds side datasets that are *not* in the paper figures:
  droppers (`the_big_droppers.csv`, `confirmed-droppers.csv`, `codex-droppers.csv`),
  false-positives analyses, heuristics confidence data (`kappa.py` outputs).
- One existing Plotly figure (`reports/extra/sankey.py`) — precedent for non-matplotlib output.
- `pyproject.toml` already depends on plotly; Vega-Lite would need zero Python deps
  (specs are JSON) and zero JS build tooling for visitors.

## 3. Recommended architecture

```
build time (repo)                        browser (visitor)
──────────────────                       ─────────────────
reports/export_web.py                →   static HTML + Vega-Lite
  reuse common.load_data()                + data/*.json (target < 5–10 MB)
  pre-aggregate & bin                    client-side cross-filtering
  emit figure specs + data               via Vega-Lite selections/params
                                         + URL-encoded state
```

Key decisions:

| Decision | Choice | Rationale |
|---|---|---|
| Spec language | **Vega-Lite** (JSON from Python) | Declarative selections give cross-filtering for ~10 lines of JSON per figure; no JS to maintain; Python-generatable. |
| Alternative rejected | Observable Plot | Prettier, but real JS — wrong trade for a Python research repo. |
| Alternatives rejected | Dash / Streamlit / Panel | Need a server; fail the no-server constraint. |
| Large data | Pre-aggregated JSON; **DuckDB-WASM + Parquet** only if raw-data slicing is ever needed (per-repo drill-down lazy-loads small per-repo files instead) | Keeps page load fast; SQL-in-browser is available as an escape hatch. |
| Timeline data | Bin per repo × month at build time | Raw 21 MB CSV is too big for naive JSON embedding. |
| State sharing | Filters/selections encoded in query string | Any view is linkable/shareable — citable in the paper. |

## 4. Catalog of visualizations and links

Linking keys available in the data: **repo, org, language, time period, tool,
classification category** (the 8 categories from `run.py:get_classification_dir`).

### Core cross-filters (backbone)

| # | Link | Notes | Effort |
|---|---|---|---|
| 1 | **Scatter brush → everything** (adoption-ratio scatter as home base; brushing filters timeline, language bars, commit-size dists) | The single most valuable interaction; turns 12 figures into one explorable space | ~0.5 d (after foundation) |
| 2 | **Category ↔ tool ↔ outcome overlays** (e.g. tool_commit_adopters vs non_adopters timelines; per-tool adoption curves) | Just different specs on shared filter | ~0.5 d |
| 3 | **Language drill-down** (select Python → scatter dims, category mix, Python-specific timeline) | Data already computed in `ratio_pl_report.py`; pure re-linking | ~0.5 d |
| 4 | **Timeline scrubber as global control** (drag date range on cumulative curve → all charts restricted to window) | Makes the Jan–Feb 2026 acceleration knee explorable ("which languages/orgs/sizes drove it?") | ~0.5 d |

### Time-based (new analyses enabled by interactivity)

| # | Link | Notes | Effort |
|---|---|---|---|
| 5 | **Adoption cohorts / survival curves** (group repos by first-adoption month; retention per cohort) | Real compute logic (first-adoption detection, retention curves), not just linking | 1–2 d |

### The "droppers" angle (new; not in paper figures)

| # | Link | Notes | Effort |
|---|---|---|---|
| 6 | **Sankey of category transitions over time** (non-adopter → tool-only → tool+commit → drop back) | Flashiest item, but the outlier: needs ECharts (not Vega-Lite), custom click→filter code, and — critically — a *definition* of "dropped" across run snapshots. That is a research question, not a viz problem. **Defer to v2+.** | 2–4 d |
| 7 | **Dropper profile panel** (pre-drop commit-size trends, languages, orgs of repos in flow #6) | Depends on #6 | +1 d |

### Quality / uncertainty (new)

| # | Link | Notes | Effort |
|---|---|---|---|
| 8 | **Confidence-aware filtering** (slider: include only high-confidence AI commits; every chart updates + badge showing how much each figure shifts) | Uses existing heuristics/kappa outputs; makes the study's uncertainty explorable instead of hidden. Reviewer-pleasing. | ~1 d |
| 9 | **Figure provenance** (each chart footnotes its generating script; same slice highlighted in sibling figures) | Cheap, mostly metadata | ~0.5 d |

### Repo-level

| # | Link | Notes | Effort |
|---|---|---|---|
| 10 | **Repo dossier** (click any point → per-repo timeline, commit sizes vs category peers, tools, PR merge types, GitHub link; lazy-loaded per-repo JSON) | Most "app-like" piece | 1–2 d |
| 11 | **Org explorer** (bubble chart from `top_organizations.py` / `org_repo_counts.csv`; click org → its repos in scatter) | One more chart + existing wiring | ~1 d |

### Design principles

- Every link **bidirectional** and **URL-encodable**.
- Every figure generated from the **same exported dataframe** that feeds the PDF
  pipeline where possible, so the two renderings can't silently diverge.
- Interactive version must **visually match** the PDF figures — verifiable via the
  PDF→PNG→vision workflow documented in `code/AGENTS.md`.

## 5. Effort summary and recommended packages

### Foundation — ~1 week
`reports/export_web.py` (aggregation/binning, JSON emission), HTML template,
Vega-Lite wiring, shared selection state + URL encoding, first 2–3 figures ported.
*All subsequent items are marginal because the plumbing exists.*

### Package A — "Core explorer" (~1.5 weeks total)
Foundation + #1–4 + #10 (+ optionally #9).
Covers the paper's story interactively with shareable URLs and per-repo drill-down.
**This is the recommended commitment.**

### Package B — "Full wishlist" (~3.5–4.5 weeks total)
Package A + #5, #6, #7, #8, #11.
The droppers Sankey (#6–7) is the scope-creep risk and the research-ambiguous part;
deliberately deferred.

### Cost reducers
- Port 5 figures instead of 12 → foundation drops to ~4 days.
- Skip repo dossiers in v1 → saves 1–2 days.

## 6. Proof of concept (recommended first step, ~0.5 day)

Validate before committing:

1. Export a small subset (e.g. `data/new_600.csv` sample) via existing loaders.
2. Hand-wire **one cross-filtered pair** — adoption-ratio scatter + language bar
   chart — in a single static HTML file (Vega-Lite, data inlined).
3. Verify: brushing works, URL state round-trips, page is a single portable file.

Success criteria: the POC feels compelling → proceed with Package A.
If the data shape fights us → we've spent half a day, not two weeks.

POC figure picks (from review): scatter brush → timeline, timeline range →
everything, category overlay on the adoption curve.

## 7. Risks and open questions

| Risk / question | Mitigation |
|---|---|
| Two renderings (PDF vs web) diverge as analyses evolve | Generate both from the same exported dataframe; visual diff via figure inspection |
| `timeline_info.csv` too large for JSON | Bin per repo × month at build time; target < 5–10 MB total |
| "Dropped adoption" has no agreed definition (snapshot alignment across runs) | Defer #6–7; when tackled, define on a specific experiment pair first |
| Vega-Lite can't do the Sankey | Isolate to ECharts component behind the same filter store; only if #6 is greenlit |
| Single-file bundle too big for some browsers | Hosted multi-file version as primary; single-file as optional compact build |
| Multi-page PDFs only convert first page (`sips`) | `pdftoppm` (poppler) for per-page conversion during visual QA |

## 8. Recommendation

1. **Now:** nothing blocking; PDF inspection workflow already documented.
2. **Next:** build the 0.5-day POC (§6) to validate data shape and UX.
3. **Then:** commit Package A (~1.5 weeks); deploy to GitHub Pages, keep the
   exporter in-repo so figures regenerate with each experiment.
4. **Later, only if demanded:** Package B items, with #6 (droppers Sankey) last
   and gated on defining the drop metric.