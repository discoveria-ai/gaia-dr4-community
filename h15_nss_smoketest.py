#!/usr/bin/env python3
"""H+15 min Gaia DR4 Non-Single-Star (NSS) Smoke Test (2026-12-02 12:15 CET).

Executes either:
  - `--dry-run`: offline validation on an embedded synthetic NSS sample.
  - `--live`: a strictly capped (<= 10,000 rows) TAP/ADQL query against a
    configurable Gaia mirror (AIP, ARI, CDS, ESA) with identified User-Agent
    and strict timeout.

All rows are passed through `gaia_known_issues_gate.py` + `dpac_killswitch.json`
and summarized into a Markdown report ready for 13:30 CET review.
"""

from __future__ import annotations

import argparse
import csv
import io
import math
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gaia_known_issues_gate as gate  # noqa: E402

USER_AGENT = "DiscoverIA-Community/1.0 (research@keplercircle.org)"
HARD_ROW_CAP = 10_000
DEFAULT_TIMEOUT_SEC = 30.0

# IAU 2015 nominal solar mass parameter GM_sun (m^3 s^-2)
GM_SUN_M3_S2 = 1.3271244e20
SECONDS_PER_DAY = 86_400.0

MIRRORS: dict[str, str] = {
    "aip": "https://gaia.aip.de/tap/sync",
    "ari": "https://gaia.ari.uni-heidelberg.de/tap/sync",
    "cds": "https://tapvizier.cds.unistra.fr/TAPVizieR/tap/sync",
    "esa": "https://gea.esac.esa.int/tap-server/tap/sync",
}

# Primary Gaia DR4 two-body orbital solutions table (bright-star supplement: gaiadr4.nss_two_body_orbit_supp).
DEFAULT_NSS_TABLE = "gaiadr4.nss_two_body_orbit"


def build_adql_query(table: str = DEFAULT_NSS_TABLE, limit: int = HARD_ROW_CAP) -> str:
    """Build a strictly row-capped ADQL query for the H+15 min NSS smoke test."""
    capped = max(1, min(int(limit), HARD_ROW_CAP))
    return (
        f"SELECT TOP {capped} "
        "source_id, nss_solution_type, period, eccentricity, "
        "semi_amplitude_primary, goodness_of_fit, significance, "
        "ruwe, astrometric_excess_noise, astrometric_excess_noise_sig, "
        "ipd_frac_multi_peak, l, b, phot_bp_rp_excess_factor, phot_g_mean_mag "
        f"FROM {table} "
        "WHERE period IS NOT NULL"
    )


def compute_mass_function_msun(
    period_days: float | None,
    k1_km_s: float | None,
    eccentricity: float | None = 0.0,
) -> float | None:
    """Compute spectroscopic binary mass function f(M) in solar masses.

    f(M) = P * K1^3 * (1 - e^2)^(3/2) / (2 * pi * G * M_sun)
    """
    if period_days is None or k1_km_s is None:
        return None
    if period_days <= 0.0 or k1_km_s <= 0.0:
        return None
    ecc = 0.0 if eccentricity is None else eccentricity
    if ecc < 0.0 or ecc >= 1.0:
        return None
    p_sec = period_days * SECONDS_PER_DAY
    k1_m_s = k1_km_s * 1_000.0
    factor = (1.0 - ecc * ecc) ** 1.5
    return (p_sec * (k1_m_s ** 3) * factor) / (2.0 * math.pi * GM_SUN_M3_S2)


def synthetic_dry_run_sample() -> list[dict[str, Any]]:
    """Embedded synthetic NSS sample covering clean, BH-like, scan-law, crowding & DPAC cases."""
    return [
        {
            "source_id": "4373465352415301632",
            "nss_solution_type": "AstroSpectroSB1",
            "period": 185.6,
            "eccentricity": 0.45,
            "semi_amplitude_primary": 66.7,
            "goodness_of_fit": 1.3,
            "significance": 48.2,
            "ruwe": 1.08,
            "astrometric_excess_noise": 0.05,
            "astrometric_excess_noise_sig": 0.4,
            "ipd_frac_multi_peak": 0,
            "l": 22.6,
            "b": 18.1,
            "phot_bp_rp_excess_factor": 1.21,
            "phot_g_mean_mag": 13.77,
        },
        {
            "source_id": "5870569352746779008",
            "nss_solution_type": "Orbital",
            "period": 1277.0,
            "eccentricity": 0.52,
            "semi_amplitude_primary": 25.4,
            "goodness_of_fit": 1.8,
            "significance": 61.5,
            "ruwe": 1.14,
            "astrometric_excess_noise": 0.09,
            "astrometric_excess_noise_sig": 0.9,
            "ipd_frac_multi_peak": 1,
            "l": 304.2,
            "b": 6.4,
            "phot_bp_rp_excess_factor": 1.24,
            "phot_g_mean_mag": 12.28,
        },
        {
            "source_id": "2000000000000000101",
            "nss_solution_type": "SB1",
            "period": 14.2,
            "eccentricity": 0.12,
            "semi_amplitude_primary": 42.0,
            "goodness_of_fit": 1.1,
            "significance": 29.0,
            "ruwe": 1.02,
            "astrometric_excess_noise": 0.02,
            "astrometric_excess_noise_sig": 0.2,
            "ipd_frac_multi_peak": 0,
            "l": 88.5,
            "b": -22.0,
            "phot_bp_rp_excess_factor": 1.18,
            "phot_g_mean_mag": 11.40,
        },
        {
            "source_id": "2000000000000000102",
            "nss_solution_type": "SB1",
            "period": 0.2508,  # 6h scanning-law artifact
            "eccentricity": 0.05,
            "semi_amplitude_primary": 95.0,
            "goodness_of_fit": 1.5,
            "significance": 19.4,
            "ruwe": 1.06,
            "astrometric_excess_noise": 0.03,
            "astrometric_excess_noise_sig": 0.3,
            "ipd_frac_multi_peak": 0,
            "l": 120.0,
            "b": 35.0,
            "phot_bp_rp_excess_factor": 1.17,
            "phot_g_mean_mag": 14.50,
        },
        {
            "source_id": "2000000000000000103",
            "nss_solution_type": "SB1",
            "period": 63.2,  # 63d precession artifact
            "eccentricity": 0.10,
            "semi_amplitude_primary": 38.0,
            "goodness_of_fit": 1.2,
            "significance": 16.0,
            "ruwe": 1.09,
            "astrometric_excess_noise": 0.04,
            "astrometric_excess_noise_sig": 0.5,
            "ipd_frac_multi_peak": 0,
            "l": 150.0,
            "b": -40.0,
            "phot_bp_rp_excess_factor": 1.19,
            "phot_g_mean_mag": 13.20,
        },
        {
            "source_id": "2000000000000000104",
            "nss_solution_type": "Orbital",
            "period": 240.0,
            "eccentricity": 0.30,
            "semi_amplitude_primary": 55.0,
            "goodness_of_fit": 2.0,
            "significance": 22.0,
            "ruwe": 2.35,  # High RUWE reject
            "astrometric_excess_noise": 0.40,
            "astrometric_excess_noise_sig": 3.5,
            "ipd_frac_multi_peak": 14,
            "l": 70.0,
            "b": 15.0,
            "phot_bp_rp_excess_factor": 1.22,
            "phot_g_mean_mag": 12.90,
        },
        {
            "source_id": "2000000000000000105",
            "nss_solution_type": "SB1",
            "period": 48.0,
            "eccentricity": 0.20,
            "semi_amplitude_primary": 52.0,
            "goodness_of_fit": 1.4,
            "significance": 24.0,
            "ruwe": 1.15,
            "astrometric_excess_noise": 0.06,
            "astrometric_excess_noise_sig": 0.8,
            "ipd_frac_multi_peak": 2,
            "l": 354.0,  # Galactic bulge crowding
            "b": -2.1,
            "phot_bp_rp_excess_factor": 1.68,
            "phot_g_mean_mag": 15.10,
        },
        {
            "source_id": "2000000000000000106",
            "nss_solution_type": "Orbital",
            "period": 410.0,
            "eccentricity": 0.35,
            "semi_amplitude_primary": 70.0,
            "goodness_of_fit": 15.6,  # Trigger DR3-KI-NSS-GOF kill-switch
            "significance": 31.0,
            "ruwe": 1.10,
            "astrometric_excess_noise": 0.05,
            "astrometric_excess_noise_sig": 0.5,
            "ipd_frac_multi_peak": 0,
            "l": 45.0,
            "b": 28.0,
            "phot_bp_rp_excess_factor": 1.20,
            "phot_g_mean_mag": 12.60,
        },
    ]


def fetch_tap_rows(
    mirror_url: str,
    adql: str,
    timeout_sec: float = DEFAULT_TIMEOUT_SEC,
) -> list[dict[str, Any]]:
    """Execute a synchronous TAP/ADQL CSV query with strict timeout and User-Agent."""
    params = urllib.parse.urlencode(
        {
            "REQUEST": "doQuery",
            "LANG": "ADQL",
            "FORMAT": "csv",
            "QUERY": adql,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        mirror_url,
        data=params,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "text/csv",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(raw)))


def analyze_sample(
    rows: list[Mapping[str, Any]],
    killswitch: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """Run Known-Issues Gate, scanning-law statistics, and mass-function ranking."""
    gate_counts = {
        gate.STATUS_PASS: 0,
        gate.STATUS_FLAG_CROWDING: 0,
        gate.STATUS_REJECT: 0,
    }
    period_bins = {
        "< 1 d": 0,
        "1 - 10 d": 0,
        "10 - 100 d": 0,
        "100 - 1000 d": 0,
        ">= 1000 d": 0,
    }
    scan_law_hits = 0
    all_fm: list[float] = []
    pass_candidates: list[dict[str, Any]] = []

    for row in rows:
        res = gate.evaluate_source(row, killswitch=killswitch)
        gate_counts[res.status] += 1

        period = gate._to_float(row.get("period"))
        k1 = gate._to_float(row.get("semi_amplitude_primary"))
        ecc = gate._to_float(row.get("eccentricity"))
        fm = compute_mass_function_msun(period, k1, ecc)

        if period is not None:
            if period < 1.0:
                period_bins["< 1 d"] += 1
            elif period < 10.0:
                period_bins["1 - 10 d"] += 1
            elif period < 100.0:
                period_bins["10 - 100 d"] += 1
            elif period < 1000.0:
                period_bins["100 - 1000 d"] += 1
            else:
                period_bins[">= 1000 d"] += 1

            if gate.check_scanning_law_harmonics(period):
                scan_law_hits += 1

        if fm is not None:
            all_fm.append(fm)

        if res.status == gate.STATUS_PASS:
            pass_candidates.append(
                {
                    "source_id": res.source_id,
                    "nss_solution_type": row.get("nss_solution_type", ""),
                    "period_d": period,
                    "eccentricity": ecc,
                    "k1_km_s": k1,
                    "mass_function_msun": fm,
                    "ruwe": gate._to_float(row.get("ruwe")),
                    "significance": gate._to_float(row.get("significance")),
                }
            )

    pass_candidates.sort(
        key=lambda x: (
            x["mass_function_msun"] is not None,
            x["mass_function_msun"] or -1.0,
            x["significance"] or -1.0,
        ),
        reverse=True,
    )

    fm_stats: dict[str, float | None] = {
        "count": float(len(all_fm)),
        "median": statistics.median(all_fm) if all_fm else None,
        "max": max(all_fm) if all_fm else None,
    }

    return {
        "total_rows": len(rows),
        "gate_counts": gate_counts,
        "scan_law_hits": scan_law_hits,
        "period_bins": period_bins,
        "mass_function_stats": fm_stats,
        "top_pass_candidates": pass_candidates[:10],
    }


def render_markdown_report(
    analysis: Mapping[str, Any],
    *,
    mode: str,
    mirror: str,
    table: str,
    adql: str,
    timestamp_utc: str,
) -> str:
    """Render a clean Markdown report for 13:30 CET review."""
    gc = analysis["gate_counts"]
    fm = analysis["mass_function_stats"]
    pb = analysis["period_bins"]
    top = analysis["top_pass_candidates"]

    fm_median = f"{fm['median']:.4f} M_sun" if fm["median"] is not None else "n/a"
    fm_max = f"{fm['max']:.4f} M_sun" if fm["max"] is not None else "n/a"

    lines = [
        "# Gaia DR4 H+15 min NSS Smoke Test Report",
        "",
        f"- **Generated (UTC)**: `{timestamp_utc}`",
        f"- **Mode**: `{mode}`",
        f"- **Mirror**: `{mirror}` (`{MIRRORS.get(mirror, mirror)}`)",
        f"- **Target table**: `{table}` (hard cap `{HARD_ROW_CAP}` rows)",
        f"- **User-Agent**: `{USER_AGENT}`",
        f"- **Known-Issues reference**: {gate.KNOWN_ISSUES_URL}",
        "",
        "## 1. Known-Issues Gate Summary",
        "",
        "| Status | Count | Share |",
        "| --- | ---: | ---: |",
    ]
    total = max(1, analysis["total_rows"])
    for st in (gate.STATUS_PASS, gate.STATUS_FLAG_CROWDING, gate.STATUS_REJECT):
        cnt = gc[st]
        lines.append(f"| `{st}` | {cnt} | {100.0 * cnt / total:.1f}% |")
    lines.append(f"| **Total** | **{analysis['total_rows']}** | **100.0%** |")

    lines.extend(
        [
            "",
            "## 2. Period Distribution vs Scanning-Law Harmonics",
            "",
            f"- Sources near Gaia spin harmonics (`6h / k`, k=1..4) or `63 d` precession (+/-1%): **{analysis['scan_law_hits']}**",
            "",
            "| Period bin | Count |",
            "| --- | ---: |",
        ]
    )
    for label, cnt in pb.items():
        lines.append(f"| {label} | {cnt} |")

    lines.extend(
        [
            "",
            "## 3. Spectroscopic Mass Function f(M) Summary",
            "",
            f"- Computable rows: **{int(fm['count'])}**",
            f"- Median f(M): **{fm_median}**",
            f"- Maximum f(M): **{fm_max}**",
            "",
            "## 4. Top Anomalies Passing `PASS_Q1`",
            "",
            "| `source_id` | Solution | Period (d) | K1 (km/s) | e | f(M) (M_sun) | RUWE |",
            "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    if not top:
        lines.append("| *(none)* | - | - | - | - | - | - |")
    else:
        for cand in top:
            p_str = f"{cand['period_d']:.3f}" if cand["period_d"] is not None else "n/a"
            k_str = f"{cand['k1_km_s']:.2f}" if cand["k1_km_s"] is not None else "n/a"
            e_str = f"{cand['eccentricity']:.2f}" if cand["eccentricity"] is not None else "n/a"
            fm_str = (
                f"{cand['mass_function_msun']:.4f}"
                if cand["mass_function_msun"] is not None
                else "n/a"
            )
            r_str = f"{cand['ruwe']:.2f}" if cand["ruwe"] is not None else "n/a"
            lines.append(
                f"| `{cand['source_id']}` | {cand['nss_solution_type']} | "
                f"{p_str} | {k_str} | {e_str} | {fm_str} | {r_str} |"
            )

    lines.extend(
        [
            "",
            "## 5. ADQL Query Template",
            "",
            "```sql",
            adql,
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="H+15 min Gaia DR4 NSS smoke test (capped <= 10,000 rows, dry-run or live)."
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Run offline against the embedded synthetic NSS sample.",
    )
    mode_group.add_argument(
        "--live",
        action="store_true",
        help="Query a live TAP mirror (strictly capped at 10,000 rows).",
    )
    parser.add_argument(
        "--mirror",
        choices=sorted(MIRRORS.keys()),
        default="aip",
        help="TAP mirror to query in --live mode (default: aip).",
    )
    parser.add_argument(
        "--table",
        default=DEFAULT_NSS_TABLE,
        help=f"Target NSS table name (default: {DEFAULT_NSS_TABLE}).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=HARD_ROW_CAP,
        help=f"Row limit (hard-capped at {HARD_ROW_CAP}).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SEC,
        help=f"HTTP timeout in seconds for --live mode (default: {DEFAULT_TIMEOUT_SEC}).",
    )
    parser.add_argument(
        "--killswitch",
        type=Path,
        default=gate.DEFAULT_KILLSWITCH_PATH,
        help="Path to dpac_killswitch.json.",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=ROOT / "h15_nss_smoketest_report.md",
        help="Output Markdown report path.",
    )
    args = parser.parse_args(argv)

    adql = build_adql_query(table=args.table, limit=args.limit)
    killswitch = gate.load_killswitch(args.killswitch)

    if args.dry_run:
        mode = "dry-run"
        rows = synthetic_dry_run_sample()
    else:
        mode = "live"
        mirror_url = MIRRORS[args.mirror]
        rows = fetch_tap_rows(mirror_url, adql, timeout_sec=args.timeout)

    analysis = analyze_sample(rows, killswitch=killswitch)
    timestamp_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report_md = render_markdown_report(
        analysis,
        mode=mode,
        mirror=args.mirror,
        table=args.table,
        adql=adql,
        timestamp_utc=timestamp_utc,
    )
    args.report.write_text(report_md, encoding="utf-8")

    gc = analysis["gate_counts"]
    print(
        f"[h15_nss_smoketest] mode={mode} rows={analysis['total_rows']} "
        f"PASS_Q1={gc[gate.STATUS_PASS]} FLAG_CROWDING={gc[gate.STATUS_FLAG_CROWDING]} "
        f"REJECT_KNOWN_ISSUE={gc[gate.STATUS_REJECT]} report={args.report}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
