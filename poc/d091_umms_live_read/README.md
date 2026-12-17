# SOM.11 / D-091 — PoC: živé čítanie dát z UMMS cez FetchEnergyDataPiece

**Účel:** dokázať, že `FetchEnergyDataPiece` (tento repozitár, `somes_long` adaptér) vie
čítať živé, priebežne pribúdajúce dáta z priestoru UMMS (nie len statický historický
export). Rozhodnutie D-091, termín 20. 12. 2026.

**Toto NIE JE produkčný kód ani nový piece.** Je to jednorazový PoC, ktorý zámerne
obchádza sémantické mapovanie dát, aby overil len jednu vec: že opakovaný beh nad tým
istým zdrojom vidí nové riadky / posunutý časový rozsah.

## Čo robí

1. `modbus_to_somes_long.py` — konvertuje denný modbus log z UMMS
   (`raw/RPI1/Modbus/ModbusDataEH<dátum>.txt`, 28 stĺpcov, sekundová perióda, bez
   hlavičky, miestny čas) na formát `somes_long` (DD-23): prevzorkovanie na 15 min,
   prepočet na UTC.

   **Mapovanie 28 stĺpcov je zámerne GENERICKÉ** (`col_01`..`col_28`, `quantity =
   "load_kw"` len technicky, aby to adaptér prijal ako "consumer load" sériu). Nerieši
   sémantiku — čo je `P_acu`, `SOC_aku`, `T_acu`, `P_Poly1-3` a jednotlivé meradlá. To je
   otvorená otázka pre Stana / p. Kurcza, pozri nižšie.

2. `run_poc.py` — opakovane (každých `--interval-s` sekúnd) znova stiahne aktuálny
   modbus log z OneData, skonvertuje ho a zavolá
   `FetchEnergyDataPiece.piece_function()` (`onedata_output_dir=local` — nič sa
   nezapisuje do zdieľaného priestoru). Na konci porovná počty riadkov a posledný
   timestamp medzi behmi.

## Výsledok (17. 12. 2026, lokálny beh)

Dva po sebe idúce behy (odstup 3 min) ukázali reálny nárast:
- `modbus_rows`: 39 304 → 39 603 (+299 sekundových vzoriek)
- `somes_long_rows`: 1232 → 1260 (presne +1 nový 15-min interval)
- `period_local`: `2026-12-17 10:45` → `2026-12-17 11:00`

**D-091 dokázané** — SoMES/`FetchEnergyDataPiece` reálne číta živé dáta z UMMS.

Beh bol spustený **lokálne** (mimo Domina/testbedu), priamym volaním
`piece_function()` s reálnym OneData pripojením na UMMS. Repozitár bol pred testom
fast-forwardnutý na `main` = `800f181` (0.4.4) — čítanie `somes_long` vo
`FetchEnergyDataPiece` je už v `main`, nič sa v ňom neupravovalo.

## Otvorené otázky pre Stana / p. Kurcza

- **Presné poradie/mená 28 stĺpcov** v `ModbusDataEH<dátum>.txt` — bez toho vieme len
  dokázať, že dáta tečú, nie ich správne namapovať na `P_acu`/`SOC_aku`/`T_acu`/
  `P_Poly1-3`/jednotlivé meradlá pre produkčné nasadenie.
- Má zmysel túto logiku (refetch + resample + `somes_long` konverzia) zapracovať do
  existujúceho Stanovho konvertora, alebo je to duplicitná práca?

## Spustenie

```bash
# jednorazová konverzia
python modbus_to_somes_long.py --file /cesta/ModbusDataEH2026-12-17.txt --out somes_long_poc

# opakovaný beh s refetchom z OneData (token v ~/.config/onedata/umms_read_token)
python run_poc.py --file /tmp/modbus_latest.txt \
  --refetch-token ~/.config/onedata/umms_read_token \
  --interval-s 180 --duration-min 10
```
