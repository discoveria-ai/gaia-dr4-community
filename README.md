# gaia-dr4-community

Open-source community guardrail kit and H+15 min Non-Single-Star (NSS) smoke test for **Gaia DR4** (scheduled release: 2026-12-02 12:00 CET).

Designed to protect ESA Gaia Archive infrastructure on release day and prevent premature claims from known instrumental, astrometric, or scanning-law artefacts.

Official ESA Gaia Known Issues portal: https://www.cosmos.esa.int/web/gaia-users/known-issues

---

## Five ESA Guardrails

1. **Zero-TAP bulk priority (`gaia_dr4_zero_tap_colab.ipynb`)**
   Exploration runs on HEALPix Parquet bulk tiles via DuckDB (`httpfs`) or community CDN mirrors with zero direct calls to `gea.esac.esa.int/tap-server`.
2. **Hard-capped, identified H+15 min smoke test (`h15_nss_smoketest.py`)**
   Any live TAP/ADQL query is hard-capped at `SELECT TOP 10000`, defaults to partner mirrors (AIP, ARI, CDS before ESA), enforces a strict HTTP timeout, and sends an explicit `User-Agent: DiscoverIA-Community/1.0 (research@keplercircle.org)`.
3. **Deterministic Known-Issues Gate (`gaia_known_issues_gate.py`)**
   Pure Python 3.13 standard library (zero external dependencies). Evaluates every candidate against documented astrometric quality thresholds (`ruwe > 1.4`, `astrometric_excess_noise_sig > 2.0`, `ipd_frac_multi_peak > 10`), Gaia scanning-law harmonics (`6h / k` for `k = 1..4` and ~63 d precession within 1%), and Galactic bulge crowding (`|b| < 5 deg`, `|l| < 20 deg`, elevated `phot_bp_rp_excess_factor`).
4. **Dynamic DPAC kill-switch (`dpac_killswitch.json`)**
   Versioned external JSON ruleset allowing DPAC or community maintainers to quarantine newly identified DR4 artefacts (by `source_id` or structured predicate rules) without changing pipeline code.
5. **Auditable Q1 receipts & transparent AI disclosure (`AI_DISCLOSURE.md`)**
   Candidates passing `PASS_Q1` receive a locally hashed SHA-256 JSON receipt (`source_id`, `tile_id`, `sha256`, `timestamp_utc`, `status: "Q1"`). All AI assistance is disclosed under the 5-field standard in `AI_DISCLOSURE.md`.

---

## Repository Contents

| File | Purpose |
| --- | --- |
| `gaia_known_issues_gate.py` | Deterministic quality & known-issues filter (CLI + importable Python module, stdlib only) |
| `dpac_killswitch.json` | Versioned DPAC dynamic exclusion ruleset (includes 2 documented DR3 example rules) |
| `tests/test_known_issues_gate.py` | `unittest` suite covering astrometry, scanning-law harmonics, crowding, kill-switch, and CLI |
| `gaia_dr4_zero_tap_colab.ipynb` | Jupyter/Colab Zero-TAP notebook (DuckDB `httpfs` HEALPix Parquet -> Gate -> Q1 JSON receipt) |
| `h15_nss_smoketest.py` | H+15 min NSS smoke test (`--dry-run` offline validation and `--live` mirror query) + Markdown report |
| `AI_DISCLOSURE.md` | Five-field canonical AI assistance disclosure |
| `LICENSE` | MIT License |

---

## Quick Start

Requires Python 3.13+ (standard library only for the gate, tests, and smoke test; `duckdb` only for the Colab notebook).

### 1. Run the Known-Issues Gate test suite

```bash
python -m unittest discover -s tests -v
```

### 2. Evaluate a CSV or JSONL catalog via CLI

```bash
python gaia_known_issues_gate.py --input candidates.csv --output gated.jsonl
python gaia_known_issues_gate.py --input candidates.csv --summary
```

### 3. Validate the H+15 min smoke test offline (`--dry-run`)

```bash
python h15_nss_smoketest.py --dry-run --report h15_nss_smoketest_report.md
```

### 4. Execute the H+15 min smoke test on release day (`--live`, 2026-12-02 12:15 CET)

```bash
python h15_nss_smoketest.py --live --mirror aip --limit 10000 --timeout 30 --report h15_nss_smoketest_report.md
```

Available mirrors: `aip` (default), `ari`, `cds`, `esa`.

---

## Citation & Contact

Maintained by Antoine Olivier (independent researcher, DiscoverIA / Kepler Circle).
Contact: `research@keplercircle.org`
ORCID: `0009-0009-9710-3682`
