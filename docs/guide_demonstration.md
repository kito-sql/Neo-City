# Guide de Démonstration — Neo-Sousse 2030 (ENISo IA2 2026/2027)

Ce guide structure la soutenance en direct autour des **5 critères d'évaluation officiels** (`__PM 26-27_.pdf`, p. 4) et de la **traçabilité des données réelles Tier 1** (`ops.v_data_provenance_summary`).

> [!NOTE]
> Vérifier que Docker Desktop est lancé et que l'environnement est initialisé (`uv run python scripts/bootstrap.py --reset`, ou `--skip-live-fetch` hors ligne). Les profils citoyens, techniciens, maintenance, flotte et trafic/énergie/déchets restent **synthétiques** ; la qualité de l'air (CAMS), l'éclairage proxy (Open-Meteo), la géographie (OSM Nominatim) et les facteurs d'émission (Ember/ADEME) sont **sourcés publiquement**.

---

## Préparation avant la soutenance (2 minutes)

```powershell
# 1. Vérifier le conteneur PostgreSQL 16.8 + TimescaleDB 2.19.3
docker compose ps

# 2. (Optionnel) Réinitialiser proprement à partir du cache local
uv run python scripts/bootstrap.py --reset --skip-live-fetch

# 3. Lancer le tableau de bord Streamlit (rôle lecture seule role_dashboard)
uv run streamlit run dashboard/app.py
```

---

## Scénario aligné sur les 5 critères d'évaluation

### Critère 1 — Rigueur de la modélisation conceptuelle et relationnelle (4 min)

1. **Présenter les livrables théoriques** :
   - Ouvrir [rapport_theorique.html](rapport_theorique.html) (version imprimable A4 épurée) ou [rapport_theorique.md](rapport_theorique.md).
   - Parcourir la vue d'ensemble des 5 domaines, les **9 pièges de redondance** (§5) et la **décomposition BCNF (A.8)** : `certificate(technician_id, specialty_id, body_id)` → `certification_body` + `technician_certification`, ainsi que l'omission de `sensor_type_id` dans `sensor_reading`.
2. **Prouver les contraintes actives et la confidentialité INPDP** :
   ```powershell
   uv run pytest tests/test_schema_constraints.py tests/test_rbac_privacy.py -v
   ```
   - Rejet d'intervention à 0 ou 1 technicien (`DEFERRABLE`), double rôle `performer`/`validator`, certificat expiré, intervalles capteur chevauchants (GiST), métrique incompatible.
   - Option A confirmée : `0` FK entre `citizen`/`citizen_eco_action` et `sensor`/`vehicle_trip`.
   - `ns_analyst` et `ns_dashboard` bloqués en lecture directe sur `smartcity.citizen` (`InsufficientPrivilege`).

### Critère 2 — Performance des requêtes (2 min)

1. Ouvrir [benchmarks.md](benchmarks.md) (mesuré sur la volumétrie initiale de **277 707 relevés** ; le corpus Tier 1 compte **245 571 relevés**, même ordre de grandeur).
2. Commenter les plans `EXPLAIN (ANALYZE, BUFFERS)` :
   - gains majeurs sur **I5 (`> 234,2×`)**, **I6 (`> 189,3×`)**, **TS-GPS (`7,32×`)** et **Q1 (`1,87×`)** ;
   - discussion honnête du surcoût d'union temps réel sur `I1`/`I4` lorsque la série est déjà horaire.

### Critère 3 — Qualité de l'interface utilisateur et transparence de provenance (4 min)

1. **`app.py`** : noter le bandeau sobre de provenance branché en direct sur `ops.v_data_provenance_summary` et les KPI exécutifs (AQI CAMS, SLA %, Q4 prédictif TND, CO₂ flotte, indice I6).
2. **`1_Air_Quality_Map` (Q1)** : basculer entre les modes de visualisation exclusifs (`Heatmap`, `3D Columns`, `Zone Choropleth`) ; commenter la **résolution spatiale CAMS** (~11–40 km : 4 séries distinctes sur 6 centroïdes).
3. **`2_Sensors_Availability` (Q2)** : comparer disponibilité SLA pondérée dans le temps vs snapshot instantané.
4. **`3_Maintenance_IA` (Q4 + I2 + I3)** : présenter les `20` interventions prédictives du mois courant (`25 367,88 TND` économisés, `442,92 kg CO₂`), le MTBF/MTTR et la matrice de confusion IA vs humain.
5. **`4_Citizens_Mobility` (Q3)** : confirmer visuellement l'affichage exclusif de `analytic_pseudonym` (zéro PII).
6. **`5_Autonomous_Vehicles` (Q5 + I5)** : explorer les corridors OSM réels (18 stations Nominatim), les économies CO₂ appuyées sur Ember/ADEME (`178,0 g/km` thermique vs `12,1`–`148,95 g/km`), et la priorisation I5.
7. **`7_Compliance_Reports`** : parcourir la table de provenance (URL, `source_kind`, lignes cumulées, limites), la conformité Loi 2004-63 / EN 13306 et le rapport quotidien téléchargeable (HTML / MD / JSON).

### Critère 4 — Cohérence des jeux de données, provenance Tier 1 et tests (3 min)

1. **`6_Sustainability_ETL_SQL`** : inspecter les **5 pipelines** dans `ops.etl_run` (10 exécutions : 2 passes par pipeline, Run #2 = `0` ligne chargée) et les rejets en quarantaine (`ops.etl_reject` : `8 838` lignes sur le lot synthétique).
2. Vérifier la réconciliation et l'idempotence par tests automatisés :
   ```powershell
   uv run pytest tests/test_etl_idempotency.py tests/test_business_queries.py -v
   ```
3. *(Optionnel)* Régénérer le rapport quotidien :
   ```powershell
   uv run python -m neosousse.reports.daily_air_quality --once
   ```

### Critère 5 — Innovation analytique (2 min)

Mettre l'accent sur l'honnêteté scientifique des analyses **I1–I6** appliquées à des **données CAMS réelles non trafiquées** :
- **I1 (`v_i1_traffic_pollution_lag`)** : `PM2.5` faiblement corrélé au trafic local synthétique (`-0,0375` à `+0,0532`, météorologie régionale dominante), tandis que **`NO2` culmine positivement au décalage de 1 h** (`+0,2404` moyen, jusqu'à `+0,3190` à Hammam Sousse).
- **I4 (`v_i4_sensor_anomalies`)** : **`0` capteur figé** (comportement authentique du modèle CAMS, jamais figé à variance nulle sur 7 j), avec détection de **`1 535` pics hauts** et **`73` pics bas** réels.
- **I2 / I3 / I5 / I6** : MTBF/ROI, calibration IA, priorisation de corridors et indice composite de durabilité (*Akouda* #1 à `80,00` jusqu'à *Sousse Jawhara* #5 à `28,00`).

---

## Vérification finale

```powershell
uv run pytest -v
uv run ruff check src dashboard scripts tests
```

## Questions probables du jury

| Question | Réponse concise |
| --- | --- |
| *Pourquoi ne pas utiliser directement l'ANPE (RNSQA) ou la Commune de Sousse ?* | L'ANPE/RNSQA ne publie pas d'API REST ouverte de séries horaires brutes (accès administratif via bureau d'accès à l'information). Les portails municipaux et Wikipédia sont statiques/administratifs, inadaptés aux séries temporelles IoT. |
| *Quelles sont les limites des données Open-Meteo CAMS ?* | Ce sont des sorties de modèle atmosphérique régional (~11–40 km), pas des capteurs de rue : 4 séries distinctes couvrent nos 6 centroïdes. D'où la classification explicite `modeled_cams`. |
| *Pourquoi `sensor_reading` n'a-t-il pas `sensor_type_id` ?* | Créerait la DF `sensor_id → sensor_type_id` (violation 2FN/3FN/BCNF sur la PK composite). Le trigger garantit la compatibilité tout en conservant la BCNF stricte. |
| *Pourquoi aucune FK entre `citizen` et `vehicle_trip` ?* | **Option A** : minimisation des données (Loi 2004-63 / INPDP), pas de traçage individuel des déplacements. |
