#!/usr/bin/env python3
"""
Multi-Tool Telemetry Bridge for semicon-8d-excursion-hub
Author: David Rainey, M.S. E.C.E.

Merges deterministic outputs from three upstream engineering tools into a single,
schema-validated excursion payload ready for STATE 0 of the Gemini Notebook Hub:
  1. semicon-stdf-yield-analyzer  -> per-site yield_pct, cp, cpk, Shmoo observation
  2. ate-telemetry-triage-agent   -> per-site r_cont_mohm, vdd_droop_pct, module ID
  3. edge-thermal-ewma-monitor    -> per-site tj_c, tj_slope_c_per_sec (dT/dt)

Zero external dependencies (Python 3.9+ standard library only).
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

# Hard physical guardrails mirrored from resources/spec_parameters.yaml
GUARD_R_CONT_MOHM = 450.0
GUARD_TJ_C = 118.0
GUARD_TJ_SLOPE_C_PER_S = 4.5
GUARD_VDD_DROOP_PCT = 8.5
TARGET_CPK_MIN = 1.33


def load_json_file(path: Path) -> Dict[str, Any]:
    """Safely load a JSON file from disk with clear error reporting."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Input telemetry file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON in {path}: {exc}") from exc


def build_demo_inputs() -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """
    Generate realistic sample payloads mirroring the output schemas of
    semicon-stdf-yield-analyzer, ate-telemetry-triage-agent, and edge-thermal-ewma-monitor.
    """
    stdf_output = {
        "lot_id": "LOT-2026-W49-882",
        "device": "CLIENT-CPU-REV-B2",
        "tester_id": "ATE-HF-04",
        "units_tested_per_site": 250,
        "shmoo_observation": (
            "Site_3 failing units exhibit +65 mV upward shift in V_min at 3.2 GHz; "
            "Sites 0-2 show nominal V_min envelope."
        ),
        "sites": {
            "Site_0": {"yield_pct": 98.8, "cp": 2.18, "cpk": 2.02},
            "Site_1": {"yield_pct": 98.4, "cp": 2.14, "cpk": 1.96},
            "Site_2": {"yield_pct": 98.6, "cp": 2.11, "cpk": 1.94},
            "Site_3": {"yield_pct": 84.2, "cp": 2.08, "cpk": 0.74},
        },
    }

    triage_output = {
        "failing_test_module": "ATPG_AT_SPEED_SCAN_BURST_04",
        "sites": {
            "Site_0": {"r_cont_mohm": 116.0, "vdd_droop_pct": 3.1},
            "Site_1": {"r_cont_mohm": 122.0, "vdd_droop_pct": 3.3},
            "Site_2": {"r_cont_mohm": 129.0, "vdd_droop_pct": 3.4},
            "Site_3": {"r_cont_mohm": 512.0, "vdd_droop_pct": 6.8},
        },
    }

    thermal_output = {
        "sites": {
            "Site_0": {"tj_c": 90.8, "tj_slope_c_per_sec": 0.4},
            "Site_1": {"tj_c": 91.2, "tj_slope_c_per_sec": 0.5},
            "Site_2": {"tj_c": 91.5, "tj_slope_c_per_sec": 0.4},
            "Site_3": {"tj_c": 93.4, "tj_slope_c_per_sec": 0.7},
        },
    }

    return stdf_output, triage_output, thermal_output


def merge_telemetry(
    stdf_data: Dict[str, Any],
    triage_data: Dict[str, Any],
    thermal_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Merge per-site metrics from all 3 upstream tools into the Hub's STATE 0 schema."""
    stdf_sites = stdf_data.get("sites", {})
    triage_sites = triage_data.get("sites", {})
    thermal_sites = thermal_data.get("sites", {})

    if not stdf_sites:
        raise ValueError("STDF payload is missing per-site yield/Cpk records under 'sites'.")

    merged_sites: List[Dict[str, Any]] = []
    for site_name in sorted(stdf_sites.keys()):
        if site_name not in triage_sites or site_name not in thermal_sites:
            raise ValueError(
                f"Site '{site_name}' is missing from triage or thermal telemetry inputs."
            )

        merged_sites.append(
            {
                "site": site_name,
                "yield_pct": float(stdf_sites[site_name]["yield_pct"]),
                "cp": float(stdf_sites[site_name]["cp"]),
                "cpk": float(stdf_sites[site_name]["cpk"]),
                "r_cont_mohm": float(triage_sites[site_name]["r_cont_mohm"]),
                "tj_c": float(thermal_sites[site_name]["tj_c"]),
                "tj_slope_c_per_sec": float(thermal_sites[site_name]["tj_slope_c_per_sec"]),
                "vdd_droop_pct": float(triage_sites[site_name]["vdd_droop_pct"]),
            }
        )

    now_utc = datetime.now(timezone.utc)
    return {
        "excursion_alert_id": f"ALT-{now_utc.strftime('%Y%m%d-%H%M%S')}",
        "timestamp_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lot_id": stdf_data["lot_id"],
        "device": stdf_data["device"],
        "tester_id": stdf_data["tester_id"],
        "failing_test_module": triage_data["failing_test_module"],
        "units_tested_per_site": int(stdf_data["units_tested_per_site"]),
        "shmoo_observation": stdf_data.get("shmoo_observation", "Not reported."),
        "site_telemetry": merged_sites,
    }


def run_preflight_summary(payload: Dict[str, Any]) -> List[str]:
    """Flag any deterministic hardware or Cpk guardrail breaches before Hub ingestion."""
    alerts: List[str] = []
    for row in payload["site_telemetry"]:
        site = row["site"]
        if row["r_cont_mohm"] >= GUARD_R_CONT_MOHM:
            alerts.append(
                f"[CRITICAL] {site}: R_cont = {row['r_cont_mohm']:.1f} mOhm "
                f"(>= {GUARD_R_CONT_MOHM:.1f} mOhm guard)"
            )
        if row["tj_c"] >= GUARD_TJ_C:
            alerts.append(
                f"[CRITICAL] {site}: Tj = {row['tj_c']:.1f} degC "
                f"(>= {GUARD_TJ_C:.1f} degC guard)"
            )
        if row["tj_slope_c_per_sec"] >= GUARD_TJ_SLOPE_C_PER_S:
            alerts.append(
                f"[CRITICAL] {site}: dT/dt = {row['tj_slope_c_per_sec']:.2f} degC/s "
                f"(>= {GUARD_TJ_SLOPE_C_PER_S:.2f} degC/s guard)"
            )
        if row["vdd_droop_pct"] >= GUARD_VDD_DROOP_PCT:
            alerts.append(
                f"[CRITICAL] {site}: Vdd droop = {row['vdd_droop_pct']:.1f}% "
                f"(>= {GUARD_VDD_DROOP_PCT:.1f}% guard)"
            )
        if row["cpk"] < TARGET_CPK_MIN:
            alerts.append(
                f"[SPC_ALERT] {site}: Cpk = {row['cpk']:.2f} "
                f"(< {TARGET_CPK_MIN:.2f} min target; Cp = {row['cp']:.2f})"
            )
    return alerts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Merge upstream STDF, ATE triage, and C++17 EWMA thermal outputs for the 8D Hub."
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run with built-in multi-tool demo payloads (no external input files needed).",
    )
    parser.add_argument("--stdf-json", type=Path, help="Path to semicon-stdf-yield-analyzer JSON.")
    parser.add_argument("--triage-json", type=Path, help="Path to ate-telemetry-triage-agent JSON.")
    parser.add_argument("--thermal-json", type=Path, help="Path to edge-thermal-ewma-monitor JSON.")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("examples/bridged_excursion_payload.json"),
        help="Destination path for the merged Hub payload JSON.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        if args.demo:
            stdf_data, triage_data, thermal_data = build_demo_inputs()
        else:
            if not (args.stdf_json and args.triage_json and args.thermal_json):
                print(
                    "[ERROR] Provide --stdf-json, --triage-json, and --thermal-json "
                    "(or run with --demo).",
                    file=sys.stderr,
                )
                return 2
            stdf_data = load_json_file(args.stdf_json)
            triage_data = load_json_file(args.triage_json)
            thermal_data = load_json_file(args.thermal_json)

        payload = merge_telemetry(stdf_data, triage_data, thermal_data)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

        print(f"[OK] Bridged Hub payload written to: {args.output}")
        alerts = run_preflight_summary(payload)
        if alerts:
            print("[PRE-FLIGHT GUARDRAIL SUMMARY]")
            for item in alerts:
                print(f"  - {item}")
        else:
            print("[PRE-FLIGHT GUARDRAIL SUMMARY] All sites nominal.")
        return 0
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
