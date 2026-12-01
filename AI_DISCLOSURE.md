# AI Disclosure

This repository adheres to a 5-field canonical AI assistance disclosure standard.

1. **AI System**: Antigravity (Google Gemini) acting as a coding and verification assistant under human direction.
2. **Scope of Use**: Drafting and structuring Python standard-library scripts (`gaia_known_issues_gate.py`, `h15_nss_smoketest.py`), the unit test suite (`tests/test_known_issues_gate.py`), the DPAC kill-switch schema (`dpac_killswitch.json`), the Zero-TAP Jupyter/Colab notebook (`gaia_dr4_zero_tap_colab.ipynb`), and documentation (`README.md`).
3. **Human Oversight**: All scientific thresholds, ESA archive guardrails (Zero-TAP priority, 10,000-row hard cap, partner mirror routing, Gaia scanning-law harmonics, astrometric cuts), and publication decisions are specified, reviewed, and approved by Antoine Olivier (ORCID: `0009-0009-9710-3682`).
4. **Verification and Audit**: All filtering rules are deterministic, inspectable, and verified by an automated `unittest` suite plus an offline `--dry-run` smoke test prior to release. No AI model is invoked at runtime during Gaia data filtering or candidate scoring.
5. **Reproducibility and Attribution**: Code is released under the MIT License (`LICENSE`). All external references point to official ESA Gaia documentation (`https://www.cosmos.esa.int/web/gaia-users/known-issues`). Contact: `research@keplercircle.org`.
