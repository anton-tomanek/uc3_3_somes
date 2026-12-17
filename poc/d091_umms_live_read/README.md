# SOM.11 / D-091 — PoC: živé čítanie dát z UMMS cez FetchEnergyDataPiece

**Účel:** dokázať, že `FetchEnergyDataPiece` (tento repozitár, `somes_long` adaptér) vie
čítať živé, priebežne pribúdajúce dáta z priestoru UMMS (nie len statický historický
export). Rozhodnutie D-091, termín 20. 12. 2026.

**Toto NIE JE produkčný kód ani nový piece.** Je to PoC, ktorý dokazuje živé čítanie;
mapovanie stĺpcov je teraz doplnené podľa reálneho popisu od p. Kurcza (pozri nižšie),
ale ešte nie je potvrdené priamo so Stanom/p. Kurczom na dátach — pred produkčným
nasadením treba overiť.

## Čo robí

1. `modbus_to_somes_long.py` — konvertuje denný modbus log z UMMS
   (`raw/RPI1/Modbus/ModbusDataEH<dátum>.txt`, 28 stĺpcov, sekundová perióda, bez
   hlavičky, miestny čas) na formát `somes_long` (DD-23): prevzorkovanie na 15 min,
   prepočet na UTC.

2. `run_poc.py` — opakovane (každých `--interval-s` sekúnd) znova stiahne aktuálny
   modbus log z OneData, skonvertuje ho a zavolá
   `FetchEnergyDataPiece.piece_function()` (`onedata_output_dir=local` — nič sa
   nezapisuje do zdieľaného priestoru). Na konci porovná počty riadkov a posledný
   timestamp medzi behmi.

## Mapovanie 28 stĺpcov

Podľa mailu **J. Kurcza, 11. 12. 2026 13:12**, popisujúceho RPI1 modbus log (poradie
stĺpcov presne podľa jeho textu):

| # | názov | jednotka | popis |
|---|-------|----------|-------|
| 1 | `Pine` | W | celkový výkon iných nemeraných spotrebičov |
| 2–5 | `P_RH2_L1/L2/L3`, `P_RH2` | W | rozvádzač RH2 (fázy + celkový) |
| 6–9 | `P_TC_L1/L2/L3`, `P_TC` | W | tepelné hospodárstvo (fázy + celkový) |
| 10–13 | `P_Hybrid_L1/L2/L3`, `P_Hybrid` | W | dodávka hybridnej FVE (fázy + celkový) |
| 14–17 | `P_ThinFilm_L1/L2/L3`, `P_ThinFilm` | W | dodávka tenkovrstvovej FVE (fázy + celkový) |
| 18–21 | `P_Mono_L1/L2/L3`, `P_Mono` | W | dodávka monokryštalickej FVE (fázy + celkový) |
| 22–25 | `P_Poly1/2/3`, `P_Poly` | W | polykryštalická FVE (polia + celkový) |
| 26 | `P_acu` | W | výkon akumulátorov |
| 27 | `SOC_aku` | % | stav nabitia akumulátorov |
| 28 | `T_acu` | °C | teplota akumulátorov |

Hodnoty v stiahnutom vzorovom súbore (17. 12. 2026) sedia s touto sémantikou — napr.
`SOC_aku` sa pohybuje v rozsahu 0–100 a `T_acu` v rozumnom rozsahu °C — čo mapovanie
podporuje, ale **nie je to formálne potvrdené priamym porovnaním so Stanom/p.
Kurczom**, len odvodené z rozsahu hodnôt. Potvrdiť pred produkčným použitím.

**`quantity` pole** (čo DD-23/`load_frame_from_somes_long` očakáva) je pre všetky série
nastavené na `"load_kw"` — technicky nesprávne pre `SOC_aku` (%) a `T_acu` (°C), ktoré
nie sú výkon/spotreba. Toto je zámerný kompromis len preto, aby ich `FetchEnergyDataPiece`
prijal ako "consumer load" sériu pre tento watch-only PoC — **nepoužívať tento výstup na
nič iné než dôkaz živosti dát (D-091)**.

**Otvorené:** mail p. Kurcza hovorí o priestore `UMMS/raw/PRI1/Mono` (kam mal podľa
neho smerovať cron so zasielaním logu), zatiaľ čo PoC číta z
`UMMS/raw/RPI1/Modbus` — nejasné, či ide o preklep v maili, alebo o dva rôzne/zmenené
priestory. Keďže dáta reálne pritekajú a sémanticky sedia, predpokladáme, že
`RPI1/Modbus` je správna/aktuálna cesta, ale treba to overiť so Stanom/p. Kurczom.

## Výsledok (17. 12. 2026, lokálny beh)

Dva po sebe idúce behy (odstup 3 min) ukázali reálny nárast:
- `modbus_rows`: 39 304 → 39 603 (+299 sekundových vzoriek)
- `somes_long_rows`: 1232 → 1260 (presne +1 nový 15-min interval)
- `period_local`: `2026-12-17 10:45` → `2026-12-17 11:00`

**D-091 dokázané** — SoMES/`FetchEnergyDataPiece` reálne číta živé dáta z UMMS.
(Pôvodný beh použil ešte generické `col_01..col_28` mapovanie; po doplnení reálnych
mien polí bol prepočet overený smoke testom — rovnaký počet riadkov/sérií, adaptér
prešiel bez chyby.)

Beh bol spustený **lokálne** (mimo Domina/testbedu), priamym volaním
`piece_function()` s reálnym OneData pripojením na UMMS. Repozitár bol pred testom
fast-forwardnutý na `main` = `800f181` (0.4.4) — čítanie `somes_long` vo
`FetchEnergyDataPiece` je už v `main`, nič sa v ňom neupravovalo.

## Otvorené otázky pre Stana / p. Kurcza

- Potvrdiť mapovanie 28 stĺpcov vyššie (poradie/mená/znamienkové konvencie), najmä
  `P_acu`/`SOC_aku`/`T_acu`.
- Vyjasniť `UMMS/raw/PRI1/Mono` vs. `UMMS/raw/RPI1/Modbus` (pozri "Otvorené" vyššie).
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
