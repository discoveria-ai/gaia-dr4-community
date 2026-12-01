#!/usr/bin/env python3
"""Unit and CLI tests for gaia_known_issues_gate.py."""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gaia_known_issues_gate as gate  # noqa: E402


class TestGaiaKnownIssuesGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.killswitch = gate.load_killswitch(ROOT / "dpac_killswitch.json")

    def test_01_clean_bh1_like_source_passes_q1(self) -> None:
        """Clean Gaia BH1-like binary passes all filters -> PASS_Q1."""
        bh1_like = {
            "source_id": "4373465352415301632",
            "ruwe": 1.08,
            "astrometric_excess_noise_sig": 0.4,
            "ipd_frac_multi_peak": 0,
            "period": 185.6,
            "l": 22.6,
            "b": 18.1,
            "phot_bp_rp_excess_factor": 1.21,
            "phot_g_mean_mag": 13.77,
            "nss_solution_type": "Orbital",
            "goodness_of_fit": 1.3,
        }
        res = gate.evaluate_source(bh1_like, killswitch=self.killswitch)
        self.assertEqual(res.status, gate.STATUS_PASS)
        self.assertEqual(res.reasons, [])
        self.assertEqual(res.known_issues_url, gate.KNOWN_ISSUES_URL)

    def test_02_scan_law_6h_period_artifact_rejected(self) -> None:
        """Period near 6 hours (0.25 d +/- 1%) -> REJECT_KNOWN_ISSUE."""
        rec = {
            "source_id": "1000000000000000001",
            "ruwe": 1.05,
            "period": 0.2518,  # +0.72% from 0.25 d
        }
        res = gate.evaluate_source(rec, killswitch=self.killswitch)
        self.assertEqual(res.status, gate.STATUS_REJECT)
        self.assertTrue(any("SCAN_LAW_HARMONIC" in r for r in res.reasons))

    def test_03_scan_law_harmonics_and_precession_rejected(self) -> None:
        """6h/k (k=2,3,4) harmonics and ~63 d precession period -> REJECT_KNOWN_ISSUE."""
        for period, expected_tag in [
            (0.1255, "SCAN_LAW_HARMONIC"),   # 6h / 2
            (0.0830, "SCAN_LAW_HARMONIC"),   # 6h / 3
            (0.0628, "SCAN_LAW_HARMONIC"),   # 6h / 4
            (63.4, "SCAN_LAW_PRECESSION"),   # ~63 d precession (+0.63%)
        ]:
            with self.subTest(period=period):
                res = gate.evaluate_source(
                    {"source_id": "1000000000000000002", "period": period},
                    killswitch=self.killswitch,
                )
                self.assertEqual(res.status, gate.STATUS_REJECT)
                self.assertTrue(any(expected_tag in r for r in res.reasons))

    def test_04_ruwe_above_threshold_rejected(self) -> None:
        """ruwe > 1.4 -> REJECT_KNOWN_ISSUE."""
        rec = {
            "source_id": "1000000000000000003",
            "ruwe": 1.85,
            "period": 42.0,
        }
        res = gate.evaluate_source(rec, killswitch=self.killswitch)
        self.assertEqual(res.status, gate.STATUS_REJECT)
        self.assertTrue(any("ASTROMETRY_RUWE" in r for r in res.reasons))

    def test_05_excess_noise_and_ipd_multi_peak_rejected(self) -> None:
        """astrometric_excess_noise_sig > 2.0 and ipd_frac_multi_peak > 10 -> REJECT_KNOWN_ISSUE."""
        rec = {
            "source_id": "1000000000000000004",
            "ruwe": 1.1,
            "astrometric_excess_noise_sig": 4.7,
            "ipd_frac_multi_peak": 18,
            "period": 12.3,
        }
        res = gate.evaluate_source(rec, killswitch=self.killswitch)
        self.assertEqual(res.status, gate.STATUS_REJECT)
        self.assertTrue(any("ASTROMETRY_EXCESS_NOISE_SIG" in r for r in res.reasons))
        self.assertTrue(any("ASTROMETRY_IPD_MULTI_PEAK" in r for r in res.reasons))

    def test_06_galactic_crowding_flagged_including_wrapped_longitude(self) -> None:
        """|b| < 5 deg, l = 352 deg (=-8 deg) and high BP/RP excess -> FLAG_CROWDING."""
        rec = {
            "source_id": "1000000000000000005",
            "ruwe": 1.12,
            "period": 95.0,
            "l": 352.0,
            "b": -2.3,
            "phot_bp_rp_excess_factor": 1.72,
        }
        res = gate.evaluate_source(rec, killswitch=self.killswitch)
        self.assertEqual(res.status, gate.STATUS_FLAG_CROWDING)
        self.assertTrue(any("GALACTIC_CROWDING" in r for r in res.reasons))

    def test_07_galactic_plane_without_high_excess_passes(self) -> None:
        """Source in inner Galactic plane with clean BP/RP excess stays PASS_Q1."""
        rec = {
            "source_id": "1000000000000000006",
            "ruwe": 1.05,
            "period": 14.5,
            "l": 5.0,
            "b": 1.2,
            "phot_bp_rp_excess_factor": 1.18,
        }
        res = gate.evaluate_source(rec, killswitch=self.killswitch)
        self.assertEqual(res.status, gate.STATUS_PASS)

    def test_08_dpac_killswitch_rules_triggered(self) -> None:
        """Active DPAC kill-switch rules (DR3-KI-NSS-GOF & DR3-KI-BRIGHT-SATURATION) reject."""
        rec_gof = {
            "source_id": "1000000000000000007",
            "ruwe": 1.1,
            "nss_solution_type": "Orbital",
            "goodness_of_fit": 14.2,
            "period": 310.0,
        }
        res_gof = gate.evaluate_source(rec_gof, killswitch=self.killswitch)
        self.assertEqual(res_gof.status, gate.STATUS_REJECT)
        self.assertTrue(any("DPAC_KILLSWITCH:DR3-KI-NSS-GOF" in r for r in res_gof.reasons))

        rec_bright = {
            "source_id": "1000000000000000008",
            "ruwe": 1.0,
            "phot_g_mean_mag": 4.8,
            "astrometric_excess_noise": 0.9,
            "period": 25.0,
        }
        res_bright = gate.evaluate_source(rec_bright, killswitch=self.killswitch)
        self.assertEqual(res_bright.status, gate.STATUS_REJECT)
        self.assertTrue(
            any("DPAC_KILLSWITCH:DR3-KI-BRIGHT-SATURATION" in r for r in res_bright.reasons)
        )

    def test_09_dpac_killswitch_explicit_source_id_exclusion(self) -> None:
        """Explicit source_id listed in excluded_source_ids -> REJECT_KNOWN_ISSUE."""
        custom_ks = {
            "schema_version": "1.0.0-test",
            "excluded_source_ids": ["9999999999999999999"],
            "rules": [],
        }
        res = gate.evaluate_source(
            {"source_id": "9999999999999999999", "ruwe": 1.01, "period": 50.0},
            killswitch=custom_ks,
        )
        self.assertEqual(res.status, gate.STATUS_REJECT)
        self.assertTrue(any("DPAC_KILLSWITCH_ID" in r for r in res.reasons))

    def test_10_cli_csv_end_to_end(self) -> None:
        """CLI processes a CSV file and writes JSONL output with expected statuses."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            in_csv = tmp / "sample.csv"
            out_jsonl = tmp / "out.jsonl"
            with in_csv.open("w", encoding="utf-8", newline="") as fh:
                writer = csv.DictWriter(
                    fh,
                    fieldnames=[
                        "source_id",
                        "ruwe",
                        "period",
                        "l",
                        "b",
                        "phot_bp_rp_excess_factor",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "source_id": "111",
                        "ruwe": "1.05",
                        "period": "185.6",
                        "l": "45.0",
                        "b": "30.0",
                        "phot_bp_rp_excess_factor": "1.15",
                    }
                )
                writer.writerow(
                    {
                        "source_id": "222",
                        "ruwe": "2.10",
                        "period": "10.0",
                        "l": "45.0",
                        "b": "30.0",
                        "phot_bp_rp_excess_factor": "1.15",
                    }
                )

            rc = gate.main(["--input", str(in_csv), "--output", str(out_jsonl)])
            self.assertEqual(rc, 0)
            rows = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["status"], gate.STATUS_PASS)
            self.assertEqual(rows[1]["status"], gate.STATUS_REJECT)


if __name__ == "__main__":
    unittest.main()
