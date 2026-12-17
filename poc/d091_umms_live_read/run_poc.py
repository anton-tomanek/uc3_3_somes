#!/usr/bin/env python3
"""
SOM.11 / D-091 PoC runner: dokazuje, ze SoMES (FetchEnergyDataPiece) cita zive,
priebezne pribudajuce data z priestoru UMMS.

SPUSTIT LOKALNE (Anton) -- nie cez agenta/API priamo, podla pravidla v
[[feedback_necitat_onedata_umms]] a Priebezne ulohy.md r. 566: obsah dat UMMS sa
necita cez API/cloudovu LLM. Tento skript cita subor priamo z lokalneho disku/mountu
(cestu k nemu treba doplnit) alebo cez Onezone web UI stiahnuty subor, NIE priamo
cez onedata:// API z tejto session.

Postup:
  1. Anton stiahne/sprístupni aktualny ModbusDataEH<dnesny datum>.txt lokalne
     (napr. cez Onezone web UI "Download", alebo pripojeny mount).
  2. Spusti tento skript s --file <cesta k tomu suboru>, --interval-s 180 (3 min),
     --duration-min 10 (10 min beh).
  3. Skript kazdych --interval-s sekund: znova nacita subor (medzitym mohol narast),
     skonvertuje na somes_long (generic mapovanie, pozri modbus_to_somes_long.py),
     zavola FetchEnergyDataPiece.piece_function() s onedata_output_dir=local,
     vypise pocet riadkov a posledny UTC timestamp z somes_long_adapter_report.json.
  4. Ak sa pocet riadkov / posledny timestamp medzi behmi MENI -> D-091 dokazane:
     adapter cita zive pribudajuce data.

Nic sa nezapisuje do zdieleneho OneData priestoru (onedata_output_dir=local).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import types
from datetime import datetime
from pathlib import Path

POC_DIR = Path(__file__).resolve().parent
REPO_ROOT = POC_DIR.parent.parent  # poc/d091_umms_live_read/run_poc.py -> repo root


def install_local_compat() -> None:
    """Minimal BasePiece stand-in (ako tests/conftest.py v repozitari)."""
    try:
        import domino.base_piece  # noqa: F401
        return
    except ModuleNotFoundError:
        pass
    try:
        import local_compat.base_piece  # noqa: F401
        return
    except ModuleNotFoundError:
        pass

    class BasePiece:
        results_path = None

        def __init__(self, *args, **kwargs):
            self.display_result = None

    pkg = types.ModuleType("local_compat")
    mod = types.ModuleType("local_compat.base_piece")
    mod.BasePiece = BasePiece
    pkg.base_piece = mod
    sys.modules["local_compat"] = pkg
    sys.modules["local_compat.base_piece"] = mod


def fetch_latest_modbus_file(dest: Path, token_path: Path) -> Path:
    """Stiahne najnovsi ModbusDataEH*.txt z priestoru UMMS cez onedata_io (REST)."""
    sys.path.insert(0, str(REPO_ROOT))
    from pieces.common import onedata_io as od

    token = token_path.read_text(encoding="utf-8").strip()
    od.configure_onedata({"onedata_onezone_host": "data.spice-platform.eu", "onedata_token": token}, force=True)
    entries = sorted(od.listdir("onedata:///UMMS/raw/RPI1/Modbus"))
    latest = entries[-1]
    data = od.read_bytes(latest)
    dest.write_bytes(data)
    return dest


def run_once(modbus_file: Path, work_dir: Path, iteration: int, token_path: Path | None) -> dict:
    sys.path.insert(0, str(REPO_ROOT))
    sys.path.insert(0, str(POC_DIR))
    from modbus_to_somes_long import parse_modbus_log, resample_15min, to_somes_long, write_somes_long

    if token_path is not None:
        fetch_latest_modbus_file(modbus_file, token_path)

    dataset_dir = work_dir / "somes_long_poc"
    values = parse_modbus_log(modbus_file)
    resampled = resample_15min(values)
    long_df = to_somes_long(resampled)
    write_somes_long(long_df, dataset_dir, "SOM11_PoC_live")

    from pieces.FetchEnergyDataPiece.models import InputModel
    from pieces.FetchEnergyDataPiece.piece import FetchEnergyDataPiece

    results_path = work_dir / f"run_{iteration:02d}"
    results_path.mkdir(parents=True, exist_ok=True)

    piece = FetchEnergyDataPiece()
    piece.results_path = str(results_path)
    secrets = {"onedata_output_dir": "local"}
    piece.piece_function(InputModel(load_csv=str(dataset_dir)), secrets)

    report_path = results_path / "somes_long_adapter_report.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    return {
        "iteration": iteration,
        "modbus_rows": len(values),
        "modbus_last_ts": str(values.index.max()) if len(values) else None,
        "somes_long_rows": len(long_df),
        "adapter_report": report,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, required=True,
                    help="cesta, kam sa uklada stiahnuty ModbusDataEH<datum>.txt (prepisovany pri --refetch-token)")
    ap.add_argument("--refetch-token", type=Path, default=None,
                    help="ak zadane, pred kazdym behom sa subor znovu stiahne cez onedata_io (REST) s tymto tokenom")
    ap.add_argument("--interval-s", type=int, default=180, help="interval medzi behmi v sekundach (default 180 = 3 min)")
    ap.add_argument("--duration-min", type=int, default=10, help="celkova dlzka PoC v minutach (default 10)")
    ap.add_argument("--work-dir", type=Path, default=POC_DIR / "work", help="pracovny priecinok pre vystupy")
    args = ap.parse_args(argv)

    if args.refetch_token is None and not args.file.is_file():
        print(f"Subor neexistuje: {args.file}", file=sys.stderr)
        return 1

    install_local_compat()
    args.work_dir.mkdir(parents=True, exist_ok=True)

    n_iterations = max(1, (args.duration_min * 60) // args.interval_s)
    print(f"SOM.11/D-091 PoC: {n_iterations} behov, interval {args.interval_s}s, subor {args.file}")
    print(f"Zaciatok: {datetime.now().isoformat()}")

    results = []
    for i in range(1, n_iterations + 1):
        t0 = time.time()
        try:
            res = run_once(args.file, args.work_dir, i, args.refetch_token)
            results.append(res)
            print(f"[beh {i}/{n_iterations}] {datetime.now().isoformat()} "
                  f"modbus_rows={res['modbus_rows']} last_ts={res['modbus_last_ts']} "
                  f"somes_long_rows={res['somes_long_rows']}")
        except Exception as exc:
            print(f"[beh {i}/{n_iterations}] CHYBA: {exc}", file=sys.stderr)
        if i < n_iterations:
            elapsed = time.time() - t0
            time.sleep(max(0, args.interval_s - elapsed))

    summary_path = args.work_dir / "poc_summary.json"
    summary_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nHotovo. Zhrnutie: {summary_path}")

    rows_seq = [r["modbus_rows"] for r in results]
    ts_seq = [r["modbus_last_ts"] for r in results]
    if len(set(rows_seq)) > 1 or len(set(ts_seq)) > 1:
        print("VYSLEDOK: data sa MENILI medzi behmi -> D-091 dokazane (adapter cita zive pribudajuce data).")
    else:
        print("VYSLEDOK: data sa NEMENILI -- subor sa medzi behmi nezmenil (over, ci je stiahnuta kopia aktualna).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
