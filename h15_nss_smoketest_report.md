# Gaia DR4 H+15 min NSS Smoke Test Report

- **Generated (UTC)**: `2026-12-01T13:10:55Z`
- **Mode**: `dry-run`
- **Mirror**: `aip` (`https://gaia.aip.de/tap/sync`)
- **Target table**: `gaiadr4.non_single_star` (hard cap `10000` rows)
- **User-Agent**: `DiscoverIA-Community/1.0 (research@keplercircle.org)`
- **Known-Issues reference**: https://www.cosmos.esa.int/web/gaia-users/known-issues

## 1. Known-Issues Gate Summary

| Status | Count | Share |
| --- | ---: | ---: |
| `PASS_Q1` | 3 | 37.5% |
| `FLAG_CROWDING` | 1 | 12.5% |
| `REJECT_KNOWN_ISSUE` | 4 | 50.0% |
| **Total** | **8** | **100.0%** |

## 2. Period Distribution vs Scanning-Law Harmonics

- Sources near Gaia spin harmonics (`6h / k`, k=1..4) or `63 d` precession (+/-1%): **2**

| Period bin | Count |
| --- | ---: |
| < 1 d | 1 |
| 1 - 10 d | 0 |
| 10 - 100 d | 3 |
| 100 - 1000 d | 3 |
| >= 1000 d | 1 |

## 3. Spectroscopic Mass Function f(M) Summary

- Computable rows: **8**
- Median f(M): **1.0045 M_sun**
- Maximum f(M): **11.9776 M_sun**

## 4. Top Anomalies Passing `PASS_Q1`

| `source_id` | Solution | Period (d) | K1 (km/s) | e | f(M) (M_sun) | RUWE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `4373465352415301632` | AstroSpectroSB1 | 185.600 | 66.70 | 0.45 | 4.0642 | 1.08 |
| `5870569352746779008` | Orbital | 1277.000 | 25.40 | 0.52 | 1.3513 | 1.14 |
| `2000000000000000101` | SB1 | 14.200 | 42.00 | 0.12 | 0.1067 | 1.02 |

## 5. ADQL Query Template

```sql
SELECT TOP 10000 source_id, nss_solution_type, period, eccentricity, semi_amplitude_primary, goodness_of_fit, significance, ruwe, astrometric_excess_noise, astrometric_excess_noise_sig, ipd_frac_multi_peak, l, b, phot_bp_rp_excess_factor, phot_g_mean_mag FROM gaiadr4.non_single_star WHERE period IS NOT NULL
```
