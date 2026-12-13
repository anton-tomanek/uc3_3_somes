Import tento jeden subor: UC3.3_SOMES.json

Pieces repo: https://github.com/scditech/uc3_3_somes
Image: ghcr.io/scditech/uc3_3_somes:0.4.4-group0
28 nodov, sekvencne, 2 GiB na pod.

Lokalne cesty (ako zeleny slim beh):
  /home/shared_storage/somes/slim/load.csv
  /home/shared_storage/somes/slim/prices.csv
  /home/shared_storage/somes/scenario.yaml
  /home/shared_storage/somes/connectors
  /home/shared_storage/somes/model_registry
  /home/shared_storage/somes/measured_last_day.csv

Od 0.4.0: uzol 200 plan_day_reference_csv = /home/shared_storage/somes/slim/load.csv
(planovaci den = den po poslednom merani); connectors/grid_constraints.json musi mat
import_limit_kw aj export_limit_kw (alebo scenario.yaml), inak G19 (od 0.4.3 plati G06 nizsie).

OneData import ostava v GitLab uc3/workflows.

Pred Create: Storage Source = Local. Meno len pismena/cisla/_.

Od 0.4.1: historia z referencneho datasetu somes_long (DD-23) – load_csv uzlov 100, 103 a
plan_day_reference_csv uzla 200 mozu ukazovat na priecinok datasetu, napr.
  onedata:///SCDI/UC3.3_SOMES/reference/UMMS_SAV_ref_v1.0
Vystupy len lokalne (OneData len citat, staci read-only token): repository secret
  onedata_output_dir = local

Od 0.4.2: uzol 209 (ExplainablePredictionPiece) odstraneny (spec W27, DD OI-08) –
28 uzlov; zavislosti shap a lime odobrate. Stare workflow s uzlom 209 treba importovat znova.

Od 0.4.3 (G06 cast A, DD-01, DD-08): limity pripojenia nemaju v kode predvolene hodnoty.
  Povinne: import_limit_kw (alebo mrk.contract_kw), export_limit_kw, inverter_limit_kw,
  connection_capacity_kw – v connectors/grid_constraints.json alebo scenario.yaml (grid.*).
  Chybajuci kluc = chyba CFG-001 v uzle 106; 0 = tvrdy limit; null = bez limitu.
  Kontrola napatia len ak je zadany short_circuit_power_mva (potom aj grid_r_x_ratio,
  power_factor, voltage_band_pu); inak "not_evaluated". Zdroj kazdej hodnoty je v
  grid_constraints.json uzla 106 (sources).

Od 0.4.4: oprava pripomienok k PR #6 – stary demo grid_constraints.json (0.4.2, bez
  power_factor) sa pri allow_demo_fallback=true vytvori znova; power_factor mimo (0, 1]
  a grid_r_x_ratio <= 0 = chyba CFG-001. Pre R1 pouzit 0.4.4 (0.4.3 tieto opravy nema).
