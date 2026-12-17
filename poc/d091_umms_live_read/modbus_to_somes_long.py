#!/usr/bin/env python3
"""
SOM.11 / D-091 PoC: konvertor denneho modbus logu (ModbusDataEH<datum>.txt, priestor
UMMS, raw/RPI1/Modbus) na format somes_long (DD-23, SOM-DD v1.0, kap. 5.1).

UCEL TOHTO POC (D-091): dokazat, ze SoMES (FetchEnergyDataPiece / somes_long adapter)
cita ZIVE, PRIEBEZNE PRIBUDAJUCE data z priestoru UMMS -- teda ze opakovany beh nad
tym istym datasetom vidi NOVE riadky / posunuty rozsah casu. Nejde o sematicky spravny
vystup (ktore cislo je vykon ktoreho merania) -- to sa overi so Stanom / p. Kurczom
AZ POTOM, ked bude treba realny, pouzitelny somes_long dataset, nie len dokaz zivosti.

Preto kazdy z 28 stlpcov raw modbus logu je tu mapovany GENERICKY na vlastnu seriu
(col_01 .. col_28, quantity "raw_value", source_id "umms_modbus_poc"). Ziadne meno
ani znamienkova konvencia sa tym netvrdi -- su to len watch-only hodnoty na dokaz,
ze sa menia v case.

Vstupny format (overene 17. 12. 2026, ukazka riadku z ModbusDataEH2026-12-17.txt):
  "2026-12-17 00:00:00.068 483.609 1084.0 464.0 ... 21.8"
  -> timestamp (miestny cas, sekundova perioda, 3 desatinne miesta milisekund)
     + presne 28 ciselnych hodnot, BEZ HLAVICKY.

Pouzitie:
  python modbus_to_somes_long.py --file /cesta/ModbusDataEH2026-12-17.txt --out somes_long_poc
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

SITE_TZ = "Europe/Bratislava"
INTERVAL_S = 900  # 15 min, podla DD-23
N_COLUMNS = 28
SOURCE_ID = "umms_modbus_poc"


def parse_modbus_log(path: Path) -> pd.DataFrame:
    """Nacita denny modbus log (timestamp + N_COLUMNS hodnot na riadok, bez hlavicky)."""
    col_names = [f"col_{i:02d}" for i in range(1, N_COLUMNS + 1)]
    names = ["date", "time"] + col_names
    df = pd.read_csv(
        path, sep=r"\s+", header=None, names=names,
        usecols=range(len(names)), engine="python", on_bad_lines="skip",
        dtype=str,
    )
    ts = pd.to_datetime(df["date"] + " " + df["time"], format="%Y-%m-%d %H:%M:%S.%f", errors="coerce")
    values = df[col_names].apply(pd.to_numeric, errors="coerce")
    values.index = ts
    values = values[values.index.notna()].sort_index()
    return values


def resample_15min(values: pd.DataFrame) -> pd.DataFrame:
    """Priemer za 15 min interval (lokalny cas), s n_samples pre kvalitu."""
    grouped = values.resample(f"{INTERVAL_S}s", label="left", closed="left")
    out = grouped.mean()
    out["n_samples"] = grouped.size()
    return out


def to_somes_long(resampled: pd.DataFrame) -> pd.DataFrame:
    """Kazdy stlpec col_NN -> samostatna generic seria v somes_long tvare."""
    local = resampled.index.tz_localize(SITE_TZ, nonexistent="NaT", ambiguous="raise")
    utc = local.tz_convert("UTC")
    col_names = [c for c in resampled.columns if c != "n_samples"]

    rows = []
    for col in col_names:
        value = resampled[col]
        flag = pd.Series("ok", index=value.index)
        flag[value.isna()] = "missing"
        rows.append(pd.DataFrame({
            # quantity "load_kw" je zamerne nespravne meno (data NIE su spotreba kW) --
            # pouzite len preto, aby FetchEnergyDataPiece/load_frame_from_somes_long mal
            # co citat ako "consumer load series" pre tento watch-only PoC. Nepouzivat
            # vystup na nic ine nez dokaz zivosti dat (D-091).
            "datetime": utc, "source_id": SOURCE_ID, "series_id": col,
            "quantity": "load_kw", "value": value.values, "quality_flag": flag.values,
        }))
    return pd.concat(rows, ignore_index=True).sort_values(["series_id", "datetime"]).reset_index(drop=True)


def write_somes_long(long_df: pd.DataFrame, out_dir: Path, dataset_name: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    long_df.to_csv(out_dir / "somes_long.csv", index=False)
    try:
        long_df.to_parquet(out_dir / "somes_long.parquet", index=False)
    except ImportError:
        print("[WARN] pyarrow chyba, parquet sa nezapisal (csv staci pre PoC)", file=sys.stderr)
    manifest = {
        "dataset": dataset_name,
        "version": "poc",
        "note": (
            "SOM.11/D-091 PoC: generic 1:1 mapovanie col_01..col_28 raw modbus stlpcov, "
            "bez semantiky (nevie co je vykon/SOC/teplota). Slici len na dokaz, ze adapter "
            "cita zive pribudajuce data. Semanticke mapovanie dorieisit so Stanom/p. Kurczom "
            "az pre produkcny dataset."
        ),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, required=True, help="cesta k ModbusDataEH<datum>.txt")
    ap.add_argument("--out", type=Path, default=Path("somes_long_poc"), help="vystupny priecinok")
    args = ap.parse_args(argv)

    values = parse_modbus_log(args.file)
    print(f"Nacitanych {len(values)} sekundovych vzoriek, {values.index.min()} .. {values.index.max()}")
    resampled = resample_15min(values)
    print(f"Prevzorkovane na {INTERVAL_S}s: {len(resampled)} intervalov")

    long_df = to_somes_long(resampled)
    write_somes_long(long_df, args.out, "SOM11_PoC_live")
    print(f"-> {args.out}/somes_long.{{csv,parquet}}  ({len(long_df)} riadkov, "
          f"{long_df['series_id'].nunique()} serii)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
