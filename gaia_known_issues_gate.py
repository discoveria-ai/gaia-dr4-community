#!/usr/bin/env python3
"""Deterministic Gaia DR4 Known-Issues & Quality Gate (stdlib only).

Filters Gaia source or non-single-star (NSS) records against documented
astrometric quality cuts, Gaia scanning-law period harmonics, Galactic
crowding indicators, and an external DPAC kill-switch ruleset.

Official ESA Gaia Known Issues portal:
    https://www.cosmos.esa.int/web/gaia-users/known-issues
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

KNOWN_ISSUES_URL = "https://www.cosmos.esa.int/web/gaia-users/known-issues"

STATUS_PASS = "PASS_Q1"
STATUS_FLAG_CROWDING = "FLAG_CROWDING"
STATUS_REJECT = "REJECT_KNOWN_ISSUE"

# Astrometric quality thresholds
RUWE_MAX = 1.4
ASTROMETRIC_EXCESS_NOISE_SIG_MAX = 2.0
IPD_FRAC_MULTI_PEAK_MAX = 10.0

# Gaia scanning-law periods (days)
GAIA_SPIN_PERIOD_DAYS = 0.25  # 6 hours
GAIA_SPIN_HARMONICS_K = (1, 2, 3, 4)
GAIA_PRECESSION_PERIOD_DAYS = 63.0
SCAN_LAW_REL_TOL = 0.01  # 1% relative tolerance

# Galactic plane crowding zone
CROWDING_ABS_B_MAX_DEG = 5.0
CROWDING_ABS_L_MAX_DEG = 20.0
CROWDING_BP_RP_EXCESS_MIN = 1.3

DEFAULT_KILLSWITCH_PATH = Path(__file__).resolve().parent / "dpac_killswitch.json"


@dataclass(frozen=True)
class GateResult:
    """Deterministic evaluation outcome for a single Gaia source record."""

    source_id: str | None
    status: str
    reasons: list[str]
    known_issues_url: str = KNOWN_ISSUES_URL
    killswitch_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _to_float(value: Any) -> float | None:
    """Parse a finite float from any scalar; return None if missing or NaN."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        f = float(value)
        return f if math.isfinite(f) else None
    text = str(value).strip()
    if not text or text.lower() in {"null", "none", "nan", "na", "n/a"}:
        return None
    try:
        f = float(text)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def _signed_galactic_longitude(l_deg: float) -> float:
    """Wrap Galactic longitude l to (-180, 180] degrees."""
    wrapped = ((l_deg + 180.0) % 360.0) - 180.0
    return 180.0 if wrapped == -180.0 else wrapped


def load_killswitch(path: str | Path | None = None) -> dict[str, Any]:
    """Load the external DPAC kill-switch JSON ruleset."""
    target = Path(path) if path is not None else DEFAULT_KILLSWITCH_PATH
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Kill-switch file must contain a JSON object: {target}")
    return data


def _eval_predicate(record: Mapping[str, Any], pred: Mapping[str, Any]) -> bool:
    """Evaluate a single DPAC kill-switch predicate against a source record."""
    field = pred.get("field")
    op = pred.get("op")
    expected = pred.get("value")
    if not field or not op or field not in record:
        return False

    raw = record.get(field)
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return False

    if op == "eq":
        num_r, num_e = _to_float(raw), _to_float(expected)
        if num_r is not None and num_e is not None:
            return num_r == num_e
        return str(raw).strip() == str(expected).strip()
    if op == "ne":
        num_r, num_e = _to_float(raw), _to_float(expected)
        if num_r is not None and num_e is not None:
            return num_r != num_e
        return str(raw).strip() != str(expected).strip()
    if op == "in":
        if not isinstance(expected, (list, tuple, set)):
            return False
        return str(raw).strip() in {str(v).strip() for v in expected}

    num_r = _to_float(raw)
    if num_r is None:
        return False
    if op == "gt":
        num_e = _to_float(expected)
        return num_e is not None and num_r > num_e
    if op == "gte":
        num_e = _to_float(expected)
        return num_e is not None and num_r >= num_e
    if op == "lt":
        num_e = _to_float(expected)
        return num_e is not None and num_r < num_e
    if op == "lte":
        num_e = _to_float(expected)
        return num_e is not None and num_r <= num_e
    if op == "between":
        if not isinstance(expected, (list, tuple)) or len(expected) != 2:
            return False
        lo, hi = _to_float(expected[0]), _to_float(expected[1])
        return lo is not None and hi is not None and lo <= num_r <= hi
    return False


def _eval_match_block(record: Mapping[str, Any], match: Mapping[str, Any]) -> bool:
    """Evaluate a compound all/any predicate block."""
    if "all" in match:
        preds = match["all"]
        return bool(preds) and all(_eval_predicate(record, p) for p in preds)
    if "any" in match:
        preds = match["any"]
        return bool(preds) and any(_eval_predicate(record, p) for p in preds)
    if "field" in match and "op" in match:
        return _eval_predicate(record, match)
    return False


def check_scanning_law_harmonics(
    period_days: float,
    rel_tol: float = SCAN_LAW_REL_TOL,
) -> list[str]:
    """Return reasons if period_days falls near Gaia spin harmonics or 63 d precession."""
    reasons: list[str] = []
    if period_days <= 0.0:
        return reasons

    for k in GAIA_SPIN_HARMONICS_K:
        harmonic = GAIA_SPIN_PERIOD_DAYS / k
        rel_err = abs(period_days - harmonic) / harmonic
        if rel_err <= rel_tol:
            reasons.append(
                f"SCAN_LAW_HARMONIC: period={period_days:.6g} d within "
                f"{rel_err * 100:.2f}% of 6h/{k} ({harmonic:.6g} d)"
            )

    prec_err = abs(period_days - GAIA_PRECESSION_PERIOD_DAYS) / GAIA_PRECESSION_PERIOD_DAYS
    if prec_err <= rel_tol:
        reasons.append(
            f"SCAN_LAW_PRECESSION: period={period_days:.6g} d within "
            f"{prec_err * 100:.2f}% of {GAIA_PRECESSION_PERIOD_DAYS:.1f} d precession period"
        )
    return reasons


def evaluate_source(
    record: Mapping[str, Any],
    killswitch: Mapping[str, Any] | None = None,
    *,
    crowding_bp_rp_excess_min: float = CROWDING_BP_RP_EXCESS_MIN,
    scan_law_rel_tol: float = SCAN_LAW_REL_TOL,
) -> GateResult:
    """Evaluate one Gaia source record and return its deterministic GateResult."""
    raw_id = record.get("source_id")
    source_id = str(raw_id).strip() if raw_id is not None and str(raw_id).strip() else None

    reject_reasons: list[str] = []
    crowding_reasons: list[str] = []

    # 1. Astrometric quality filters
    ruwe = _to_float(record.get("ruwe"))
    if ruwe is not None and ruwe > RUWE_MAX:
        reject_reasons.append(f"ASTROMETRY_RUWE: ruwe={ruwe:.3f} > {RUWE_MAX}")

    aen_sig = _to_float(record.get("astrometric_excess_noise_sig"))
    if aen_sig is not None and aen_sig > ASTROMETRIC_EXCESS_NOISE_SIG_MAX:
        reject_reasons.append(
            f"ASTROMETRY_EXCESS_NOISE_SIG: astrometric_excess_noise_sig={aen_sig:.3f} > "
            f"{ASTROMETRIC_EXCESS_NOISE_SIG_MAX}"
        )

    ipd_multi = _to_float(record.get("ipd_frac_multi_peak"))
    if ipd_multi is not None and ipd_multi > IPD_FRAC_MULTI_PEAK_MAX:
        reject_reasons.append(
            f"ASTROMETRY_IPD_MULTI_PEAK: ipd_frac_multi_peak={ipd_multi:.2f} > "
            f"{IPD_FRAC_MULTI_PEAK_MAX:.0f}"
        )

    # 2. Gaia scanning-law harmonics (6h / k for k=1..4 and ~63 d precession)
    period = _to_float(record.get("period"))
    if period is None:
        period = _to_float(record.get("period_days"))
    if period is not None:
        reject_reasons.extend(check_scanning_law_harmonics(period, rel_tol=scan_law_rel_tol))

    # 3. High Galactic crowding zone (|b| < 5 deg, |l| < 20 deg, high BP/RP excess)
    b_deg = _to_float(record.get("b"))
    l_deg = _to_float(record.get("l"))
    bp_rp_excess = _to_float(record.get("phot_bp_rp_excess_factor"))
    if b_deg is not None and l_deg is not None and bp_rp_excess is not None:
        l_signed = _signed_galactic_longitude(l_deg)
        if (
            abs(b_deg) < CROWDING_ABS_B_MAX_DEG
            and abs(l_signed) < CROWDING_ABS_L_MAX_DEG
            and bp_rp_excess > crowding_bp_rp_excess_min
        ):
            crowding_reasons.append(
                f"GALACTIC_CROWDING: |b|={abs(b_deg):.2f} deg < {CROWDING_ABS_B_MAX_DEG:.0f}, "
                f"|l|={abs(l_signed):.2f} deg < {CROWDING_ABS_L_MAX_DEG:.0f}, "
                f"phot_bp_rp_excess_factor={bp_rp_excess:.3f} > {crowding_bp_rp_excess_min:.2f}"
            )

    # 4. External DPAC kill-switch ruleset
    ks_version: str | None = None
    if killswitch is not None:
        ks_version = str(killswitch.get("schema_version") or killswitch.get("release") or "unknown")
        excluded_ids = {str(x).strip() for x in killswitch.get("excluded_source_ids", [])}
        if source_id is not None and source_id in excluded_ids:
            reject_reasons.append(f"DPAC_KILLSWITCH_ID: source_id={source_id} explicitly excluded")

        for rule in killswitch.get("rules", []):
            if not rule.get("active", True):
                continue
            match = rule.get("match")
            if not isinstance(match, Mapping):
                continue
            if _eval_match_block(record, match):
                rule_id = rule.get("id", "UNNAMED_RULE")
                desc = rule.get("description", "")
                severity = rule.get("severity", STATUS_REJECT)
                msg = f"DPAC_KILLSWITCH:{rule_id}: {desc}".strip()
                if severity == STATUS_FLAG_CROWDING:
                    crowding_reasons.append(msg)
                else:
                    reject_reasons.append(msg)

    reasons = reject_reasons + crowding_reasons
    if reject_reasons:
        status = STATUS_REJECT
    elif crowding_reasons:
        status = STATUS_FLAG_CROWDING
    else:
        status = STATUS_PASS

    return GateResult(
        source_id=source_id,
        status=status,
        reasons=reasons,
        known_issues_url=KNOWN_ISSUES_URL,
        killswitch_version=ks_version,
    )


def evaluate_records(
    records: Iterable[Mapping[str, Any]],
    killswitch: Mapping[str, Any] | None = None,
) -> list[GateResult]:
    """Evaluate an iterable of Gaia source records."""
    return [evaluate_source(rec, killswitch=killswitch) for rec in records]


def _read_input_records(path: Path) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8", newline="") as fh:
            return list(csv.DictReader(fh))
    if suffix == ".jsonl":
        records: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                stripped = line.strip()
                if stripped:
                    records.append(json.loads(stripped))
        return records
    if suffix == ".json":
        with path.open("r", encoding="utf-8") as fh:
            payload = json.load(fh)
        if isinstance(payload, list):
            return payload
        if isinstance(payload, dict):
            return [payload]
        raise ValueError(f"Unsupported JSON structure in {path}")
    raise ValueError(f"Unsupported input format '{suffix}' (expected .csv, .jsonl, or .json)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic Gaia DR4 Known-Issues Gate (CLI + importable module)."
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Input file (.csv, .jsonl, or .json) containing Gaia source records.",
    )
    parser.add_argument(
        "--killswitch",
        type=Path,
        default=DEFAULT_KILLSWITCH_PATH,
        help=f"Path to dpac_killswitch.json (default: {DEFAULT_KILLSWITCH_PATH.name}).",
    )
    parser.add_argument(
        "--no-killswitch",
        action="store_true",
        help="Disable external DPAC kill-switch loading.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output JSONL file path (default: stdout).",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Print a compact JSON summary instead of per-source records.",
    )
    args = parser.parse_args(argv)

    killswitch = None if args.no_killswitch else load_killswitch(args.killswitch)
    records = _read_input_records(args.input)
    results = evaluate_records(records, killswitch=killswitch)

    if args.summary:
        counts = {
            STATUS_PASS: sum(1 for r in results if r.status == STATUS_PASS),
            STATUS_FLAG_CROWDING: sum(1 for r in results if r.status == STATUS_FLAG_CROWDING),
            STATUS_REJECT: sum(1 for r in results if r.status == STATUS_REJECT),
        }
        payload = json.dumps(
            {
                "total": len(results),
                "counts": counts,
                "known_issues_url": KNOWN_ISSUES_URL,
            },
            indent=2,
        )
        if args.output:
            args.output.write_text(payload + "\n", encoding="utf-8")
        else:
            sys.stdout.write(payload + "\n")
        return 0

    lines = [json.dumps(r.to_dict(), ensure_ascii=False) for r in results]
    text = "\n".join(lines) + ("\n" if lines else "")
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
