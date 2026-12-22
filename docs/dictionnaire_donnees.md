# Dictionnaire des Données — Neo-Sousse 2030 (`smartcity` & `ops`)

| Métadonnée | Valeur vérifiée (base live) |
| --- | --- |
| **Institution** | Université de Sousse — ENISo, Département d'Informatique Appliquée, IA2 (2026/2027) |
| **Moteur SGBD** | `PostgreSQL 16.8` + TimescaleDB `2.19.3` (`pgcrypto 1.3`, `btree_gist 1.7`) |
| **Périmètre exact** | **32 tables** (29 `smartcity` + 3 `ops`), **217 colonnes**, **37 clés étrangères**, **20 vues** (dont 1 agrégat continu), **2 hypertables** |
| **Conventions** | Documentation en **français** ; identifiants SQL et valeurs d'énumérations en **anglais** |
| **Données** | **Hybride — Tier 1** : sources publiques/modélisées réelles (Open-Meteo CAMS/Solar, OSM Nominatim, Ember/ADEME) + domaines privés synthétiques (`seed = 20262027`) — zéro PII réelle |

---

## 1. Classification de confidentialité (Loi Organique tunisienne n° 2004-63 / INPDP)

| Code | Signification & politique d'accès RBAC |
| :---: | --- |
| `PUB` | Donnée publique ou référentiel urbain — lecture autorisée à tous les rôles. |
| `INT` | Donnée opérationnelle technique (capteurs, mesures, maintenance, flotte, ETL) — lecture autorisée à `role_etl`, `role_analyst`, `role_dashboard`. |
| `PSEUDO` | Donnée pseudonymisée (`analytic_pseudonym`) ou agrégée sans identité directe — exposée via vues dédiées. |
| `PII` | Donnée personnelle citoyenne (**strictement révoquée** en lecture directe sur `smartcity.citizen` pour `role_analyst` et `role_dashboard`). |
| `PII*` | Donnée de contact professionnelle (`technician`, `owner`) ou texte libre (`summary_opinion`). Accessible en maquette pédagogique ; à restreindre via vues dédiées en production réelle. |

---

## 2. Catalogue des énumérations (`CHECK ... IN (...)`)

| Table.Colonne | Valeurs autorisées (exactes SQL) | Définition métier (FR) |
| --- | --- | --- |
| `sensor_type.code` | `'air_quality'`, `'traffic'`, `'energy'`, `'waste'`, `'lighting'` | Qualité de l'air, trafic, énergie, déchets, éclairage public |
| `owner.owner_type` | `'municipality'`, `'private'` | Municipalité de Sousse ou partenaire privé |
| `sensor_status_history.status` | `'active'`, `'maintenance'`, `'out_of_service'` | Actif, en maintenance, hors service |
| `sensor_reading.data_quality` | `'valid'`, `'suspect'`, `'estimated'`, `'recalibrated'` | Valide, suspecte, estimée ou recalibrée |
| `ai_model.task_type` | `'intervention_validation'`, `'failure_prediction'`, `'anomaly_detection'` | Validation d'intervention, prédiction de panne, détection d'anomalies |
| `intervention.nature` | `'predictive'`, `'corrective'`, `'curative'` | **EN 13306** : prédictive (conditionnelle), corrective (palliative), curative (réparation définitive) |
| `intervention.status` | `'planned'`, `'in_progress'`, `'pending_validation'`, `'validated'`, `'rejected'`, `'cancelled'` | Cycle de vie (hors `'cancelled'`, ≥ 2 techniciens distincts obligatoires) |
| `intervention_technician.role` | `'performer'`, `'validator'` | Intervenant ou validateur (PK interdit le double rôle) |
| `ai_validation.verdict` | `'approved'`, `'rejected'`, `'manual_review'` | Approuvé, rejeté ou revue manuelle |
| `consultation.theme` | `'mobility'`, `'environment'`, `'waste'`, `'energy'`, `'lighting'`, `'urban_planning'` | Thématique de la consultation citoyenne |
| `consultation_participation.channel` | `'mobile_app'`, `'web'`, `'in_person_workshop'`, `'urban_kiosk'` | Canal de contribution |
| `citizen_eco_action.action_type` | `'low_carbon_trip'`, `'waste_report'`, `'energy_challenge'`, `'composting'`, `'carpooling'` | Action éco-citoyenne valorisée |
| `citizen_eco_action.validation_source` | `'automatic'`, `'sensor'`, `'moderator'`, `'self_reported'` | Origine de validation |
| `autonomous_vehicle.status` | `'in_service'`, `'charging'`, `'maintenance'`, `'out_of_service'` | État opérationnel du véhicule autonome |
| `energy_type.code` | `'electric'`, `'hydrogen'`, `'solar_electric'`, `'hybrid'`, `'thermal_reference'` | Énergies flotte + référence thermique contrefactuelle |
| `ops.etl_run.status` | `'running'`, `'succeeded'`, `'partial'`, `'failed'` | Statut d'exécution du pipeline ETL |
| `ops.etl_run.source_kind` | `'real_api'`, `'modeled_cams'`, `'real_open_data'`, `'hybrid_proxy'`, `'synthetic_private'` | Classification de provenance Tier 1 (`sql/07_data_provenance.sql`) |

---

## 3. Référentiel des métriques et unités (`smartcity.metric_type`)

| Type capteur | `code` | Libellé | Unité | Min valide | Max valide | Seuil alerte | Seuil critique |
| --- | --- | --- | :---: | ---: | ---: | ---: | ---: |
| `air_quality` | `pm25` | PM2.5 Concentration | `ug/m3` | 0.0 | 500.0 | 15.0 | 35.0 |
| `air_quality` | `pm10` | PM10 Concentration | `ug/m3` | 0.0 | 1000.0 | 45.0 | 75.0 |
| `air_quality` | `no2` | Nitrogen Dioxide (NO2) | `ug/m3` | 0.0 | 400.0 | 25.0 | 60.0 |
| `air_quality` | `o3` | Ozone (O3) | `ug/m3` | 0.0 | 400.0 | 100.0 | 160.0 |
| `air_quality` | `co` | Carbon Monoxide (CO) | `mg/m3` | 0.0 | 50.0 | 4.0 | 10.0 |
| `air_quality` | `aqi` | Air Quality Index (AQI) | `index` | 0.0 | 500.0 | 100.0 | 150.0 |
| `energy` | `power_kw` | Active Power Load | `kW` | 0.0 | 5000.0 | 850.0 | 1200.0 |
| `energy` | `energy_kwh` | Cumulative Interval Energy | `kWh` | 0.0 | 10000.0 | 1500.0 | 2200.0 |
| `lighting` | `illuminance_lux` | Ambient Illuminance | `lux` | 0.0 | 100000.0 | — | — |
| `lighting` | `consumption_w` | Luminaire Power Draw | `W` | 0.0 | 2000.0 | 350.0 | 500.0 |
| `traffic` | `vehicle_flow_h` | Hourly Vehicle Flow | `veh/h` | 0.0 | 6000.0 | 1800.0 | 2600.0 |
| `traffic` | `avg_speed_kmh` | Average Traffic Speed | `km/h` | 0.0 | 130.0 | — | — |
| `traffic` | `occupancy_pct` | Lane Occupancy Rate | `%` | 0.0 | 100.0 | 70.0 | 88.0 |
| `waste` | `fill_level_pct` | Container Fill Level | `%` | 0.0 | 100.0 | 75.0 | 90.0 |
| `waste` | `bin_temp_c` | Container Internal Temp | `C` | -10.0 | 80.0 | 38.0 | 48.0 |

---

## 4. Dictionnaire complet par table (29 `smartcity` + 3 `ops`)

### 4.1 `smartcity.district` — Arrondissements / Délégations
Référentiel géographique des 4 délégations urbaines de Sousse + 2 extensions métropolitaines. *(Volume live : **6** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `district_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique de l'arrondissement |
| `code` | `VARCHAR(32)` | NON | — | UK | — | `PUB` | Code court unique de la délégation |
| `name` | `VARCHAR(100)` | NON | — | UK | — | `PUB` | Nom officiel (4 délégations Sousse + 2 extensions) |
| `is_metro_extension` | `BOOLEAN` | NON | `false` | — | bool | `PUB` | `false` = commune de Sousse, `true` = extension métropolitaine |
| `area_km2` | `NUMERIC(7,2)` | NON | — | — | km² | `PUB` | Superficie de la zone |
| `estimated_population` | `INTEGER` | NON | — | — | hab. | `PUB` | Population estimée synthétique |
| `center_lat` | `DOUBLE PRECISION` | NON | — | — | °N | `PUB` | Latitude du centroïde (bbox Sousse) |
| `center_lon` | `DOUBLE PRECISION` | NON | — | — | °E | `PUB` | Longitude du centroïde (bbox Sousse) |
| `boundary_geojson` | `JSONB` | OUI | — | — | GeoJSON | `PUB` | Polygone de délimitation pour la carte PyDeck |

- **Contraintes `CHECK`** : `chk_district_geojson_object`: `CHECK (boundary_geojson IS NULL OR jsonb_typeof(boundary_geojson) = 'object'::text)` ; `district_area_km2_check`: `CHECK (area_km2 > 0::numeric)` ; `district_center_lat_check`: `CHECK (center_lat >= 35.6::double precision AND center_lat <= 36.1::double precision)` ; `district_center_lon_check`: `CHECK (center_lon >= 10.4::double precision AND center_lon <= 10.8::double precision)` ; `district_estimated_population_check`: `CHECK (estimated_population > 0)`

### 4.2 `smartcity.urban_station` — Stations urbaines
Points d'arrêt normalisés des véhicules autonomes (origine/destination des trajets). *(Volume live : **18** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `station_id` | `INTEGER` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique de la station |
| `code` | `VARCHAR(32)` | NON | — | UK | — | `PUB` | Code métier unique de la station |
| `name` | `VARCHAR(120)` | NON | — | — | — | `PUB` | Nom de la station urbaine |
| `district_id` | `SMALLINT` | NON | — | FK → `smartcity.district(district_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Arrondissement d'implantation |
| `latitude` | `DOUBLE PRECISION` | NON | — | — | °N | `PUB` | Latitude GPS |
| `longitude` | `DOUBLE PRECISION` | NON | — | — | °E | `PUB` | Longitude GPS |

- **Contraintes `CHECK`** : `urban_station_latitude_check`: `CHECK (latitude >= 35.6::double precision AND latitude <= 36.1::double precision)` ; `urban_station_longitude_check`: `CHECK (longitude >= 10.4::double precision AND longitude <= 10.8::double precision)`

### 4.3 `smartcity.sensor_type` — Types de capteurs
Catalogue des 5 familles de capteurs urbains. *(Volume live : **5** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `sensor_type_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique du type de capteur |
| `code` | `VARCHAR(30)` | NON | — | UK | — | `PUB` | Code canonique (`air_quality`, `traffic`, `energy`, `waste`, `lighting`) |
| `label` | `VARCHAR(80)` | NON | — | UK | — | `PUB` | Libellé descriptif unique |
| `description` | `TEXT` | OUI | — | — | — | `PUB` | Description fonctionnelle |

- **Contraintes `CHECK`** : `sensor_type_code_check`: `CHECK (code::text = ANY (ARRAY['air_quality'::character varying, 'traffic'::character varying, 'energy'::character varying, 'waste'::character varying, 'lighting'::character varying]::text[]))`

### 4.4 `smartcity.metric_type` — Types de métriques
Catalogue des grandeurs physiques mesurées, unités et seuils d'alerte/critiques. *(Volume live : **15** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `metric_type_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique de la métrique |
| `sensor_type_id` | `SMALLINT` | NON | — | FK → `smartcity.sensor_type(sensor_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Type de capteur autorisé à émettre cette métrique |
| `code` | `VARCHAR(40)` | NON | — | UK | — | `PUB` | Code canonique unique (`pm25`, `no2`, `vehicle_flow_h`, ...) |
| `label` | `VARCHAR(100)` | NON | — | — | — | `PUB` | Libellé lisible de la grandeur |
| `unit` | `VARCHAR(20)` | NON | — | — | — | `PUB` | Unité physique de mesure |
| `min_valid_value` | `DOUBLE PRECISION` | NON | — | — | selon métrique | `PUB` | Borne inférieure physique admissible |
| `max_valid_value` | `DOUBLE PRECISION` | NON | — | — | selon métrique | `PUB` | Borne supérieure physique admissible |
| `warn_threshold` | `DOUBLE PRECISION` | OUI | — | — | selon métrique | `PUB` | Seuil d'avertissement réglementaire |
| `crit_threshold` | `DOUBLE PRECISION` | OUI | — | — | selon métrique | `PUB` | Seuil critique d'alerte |

- **Contraintes `CHECK`** : `chk_metric_crit_bounds`: `CHECK (crit_threshold IS NULL OR crit_threshold >= min_valid_value AND crit_threshold <= max_valid_value)` ; `chk_metric_range`: `CHECK (max_valid_value > min_valid_value)` ; `chk_metric_warn_bounds`: `CHECK (warn_threshold IS NULL OR warn_threshold >= min_valid_value AND warn_threshold <= max_valid_value)`

### 4.5 `smartcity.owner` — Propriétaires de capteurs
Municipalité ou partenaires privés détenteurs de capteurs (externalisé en 3FN/BCNF). *(Volume live : **5** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `owner_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant unique du propriétaire |
| `owner_type` | `VARCHAR(20)` | NON | — | — | — | `PUB` | Catégorie : `municipality` ou `private` |
| `name` | `VARCHAR(150)` | NON | — | UK | — | `PUB` | Raison sociale / nom unique du propriétaire |
| `address` | `TEXT` | OUI | — | — | — | `INT` | Adresse postale du siège |
| `phone` | `VARCHAR(30)` | OUI | — | — | — | `PII*` | Téléphone de contact (professionnel) |
| `email` | `VARCHAR(254)` | OUI | — | UK | — | `PII*` | Email de contact unique (optionnel, regex validée) |

- **Contraintes `CHECK`** : `owner_email_check`: `CHECK (email IS NULL OR email::text ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'::text)` ; `owner_owner_type_check`: `CHECK (owner_type::text = ANY (ARRAY['municipality'::character varying, 'private'::character varying]::text[]))`

### 4.6 `smartcity.sensor` — Capteurs intelligents
Parc IoT géolocalisé identifié par UUID (sans attribut de statut courant redondant). *(Volume live : **120** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `sensor_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant universel unique du capteur (exigence PDF §1) |
| `sensor_type_id` | `SMALLINT` | NON | — | FK → `smartcity.sensor_type(sensor_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Type fonctionnel du capteur |
| `owner_id` | `UUID` | NON | — | FK → `smartcity.owner(owner_id)` (`ON DELETE RESTRICT`) | UUID | `INT` | Propriétaire (municipalité ou partenaire privé) |
| `district_id` | `SMALLINT` | NON | — | FK → `smartcity.district(district_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Arrondissement de localisation |
| `latitude` | `DOUBLE PRECISION` | NON | — | — | °N | `PUB` | Latitude GPS (bbox Sousse) |
| `longitude` | `DOUBLE PRECISION` | NON | — | — | °E | `PUB` | Longitude GPS (bbox Sousse) |
| `installed_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Date/heure d'installation |
| `retired_at` | `TIMESTAMPTZ` | OUI | — | — | UTC | `INT` | Date/heure de retrait éventuel (`NULL` si actif) |

- **Contraintes `CHECK`** : `chk_sensor_retired_after_install`: `CHECK (retired_at IS NULL OR retired_at > installed_at)` ; `sensor_latitude_check`: `CHECK (latitude >= 35.6::double precision AND latitude <= 36.1::double precision)` ; `sensor_longitude_check`: `CHECK (longitude >= 10.4::double precision AND longitude <= 10.8::double precision)`

### 4.7 `smartcity.sensor_status_history` — Historique des statuts capteur
Source de vérité unique du cycle de vie capteur ; intervalles disjoints (GiST). *(Volume live : **523** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `history_id` | `BIGINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `INT` | Identifiant séquentiel de la période de statut |
| `sensor_id` | `UUID` | NON | — | FK → `smartcity.sensor(sensor_id)` (`ON DELETE CASCADE`) | UUID | `INT` | Capteur concerné |
| `status` | `VARCHAR(20)` | NON | — | — | — | `INT` | Statut : `active`, `maintenance`, `out_of_service` |
| `started_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Début de la période (borne incluse `[`) |
| `ended_at` | `TIMESTAMPTZ` | OUI | — | — | UTC | `INT` | Fin de la période (borne exclue `)` ; `NULL` = statut actuel) |
| `reason` | `TEXT` | OUI | — | — | — | `INT` | Motif du changement d'état |

- **Contraintes d'exclusion** : `excl_sensor_status_no_overlap`: `EXCLUDE USING gist (sensor_id WITH =, tstzrange(started_at, COALESCE(ended_at, 'infinity'::timestamp with time zone), '[)'::text) WITH &&)`
- **Contraintes `CHECK`** : `chk_sensor_status_window`: `CHECK (ended_at IS NULL OR ended_at > started_at)` ; `sensor_status_history_status_check`: `CHECK (status::text = ANY (ARRAY['active'::character varying, 'maintenance'::character varying, 'out_of_service'::character varying]::text[]))`

### 4.8 `smartcity.sensor_reading` — Mesures temporelles IoT
Hypertable TimescaleDB (chunk 7 j, compressée > 30 j). BCNF stricte (sans `sensor_type_id`). *(Volume live : **245 571** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `ts` | `TIMESTAMPTZ` | NON | — | **PK** | UTC | `INT` | Horodatage de la mesure (dimension temporelle hypertable) |
| `sensor_id` | `UUID` | NON | — | **PK** ; FK → `smartcity.sensor(sensor_id)` (`ON DELETE RESTRICT`) | UUID | `INT` | Capteur émetteur |
| `metric_type_id` | `SMALLINT` | NON | — | **PK** ; FK → `smartcity.metric_type(metric_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Métrique mesurée (compatibilité vérifiée par trigger) |
| `value` | `DOUBLE PRECISION` | NON | — | — | selon métrique | `INT` | Valeur numérique mesurée (hors `NaN` / `±Infinity`) |
| `data_quality` | `VARCHAR(20)` | NON | `'valid'::character varying` | — | — | `INT` | Qualité : `valid`, `suspect`, `estimated`, `recalibrated` |
| `etl_run_id` | `BIGINT` | OUI | — | FK → `ops.etl_run(etl_run_id)` (`ON DELETE SET NULL`) | — | `INT` | Lot ETL ayant ingéré la mesure (lignage) |

- **Contraintes `CHECK`** : `sensor_reading_data_quality_check`: `CHECK (data_quality::text = ANY (ARRAY['valid'::character varying, 'suspect'::character varying, 'estimated'::character varying, 'recalibrated'::character varying]::text[]))` ; `sensor_reading_value_check`: `CHECK (value = value AND (value <> ALL (ARRAY['Infinity'::double precision, '-Infinity'::double precision])))`

### 4.9 `smartcity.specialty` — Spécialités techniques
Domaines de compétence technique des intervenants. *(Volume live : **6** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `specialty_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique de la spécialité |
| `code` | `VARCHAR(40)` | NON | — | UK | — | `PUB` | Code canonique unique |
| `label` | `VARCHAR(120)` | NON | — | UK | — | `PUB` | Libellé unique de la spécialité |

### 4.10 `smartcity.certification_body` — Organismes d'accréditation
Cible de la décomposition BCNF (A.8) : chaque organisme couvre une unique spécialité. *(Volume live : **6** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `body_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique de l'organisme |
| `name` | `VARCHAR(150)` | NON | — | UK | — | `PUB` | Nom unique de l'organisme d'accréditation |
| `specialty_id` | `SMALLINT` | NON | — | FK → `smartcity.specialty(specialty_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Unique spécialité accréditée (`body_id → specialty_id`) |
| `country` | `VARCHAR(80)` | NON | — | — | — | `PUB` | Pays d'établissement |

### 4.11 `smartcity.technician` — Techniciens certifiés
Annuaire des techniciens habilités (PII professionnelle). *(Volume live : **18** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `technician_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `PII*` | Identifiant unique du technicien |
| `badge_number` | `VARCHAR(30)` | NON | — | UK | — | `INT` | Matricule professionnel unique |
| `last_name` | `VARCHAR(80)` | NON | — | — | — | `PII*` | Nom de famille |
| `first_name` | `VARCHAR(80)` | NON | — | — | — | `PII*` | Prénom |
| `email` | `VARCHAR(254)` | NON | — | UK | — | `PII*` | Adresse email professionnelle unique |
| `phone` | `VARCHAR(30)` | OUI | — | — | — | `PII*` | Téléphone professionnel |
| `is_active` | `BOOLEAN` | NON | `true` | — | bool | `INT` | Statut d'activité du technicien |

- **Contraintes `CHECK`** : `technician_email_check`: `CHECK (email::text ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'::text)`

### 4.12 `smartcity.technician_certification` — Certifications techniciens
Historique et validité temporelle des certificats délivrés aux techniciens. *(Volume live : **37** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `certification_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant unique du certificat |
| `technician_id` | `UUID` | NON | — | FK → `smartcity.technician(technician_id)` (`ON DELETE RESTRICT`) | UUID | `INT` | Technicien titulaire |
| `body_id` | `SMALLINT` | NON | — | FK → `smartcity.certification_body(body_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Organisme émetteur (détermine la spécialité) |
| `certificate_number` | `VARCHAR(60)` | NON | — | UK | — | `INT` | Numéro officiel unique du certificat |
| `issued_at` | `DATE` | NON | — | — | date | `INT` | Date de délivrance |
| `expires_at` | `DATE` | NON | — | — | date | `INT` | Date d'expiration (`> issued_at`) |

- **Contraintes `CHECK`** : `chk_cert_validity_window`: `CHECK (expires_at > issued_at)`

### 4.13 `smartcity.maintenance_cost_ref` — Référentiel de coûts curatifs
Coût moyen et CO₂ d'une panne curative par type de capteur et année (calcul économies Q4). *(Volume live : **10** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `cost_ref_id` | `INTEGER` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique de la référence annuelle |
| `sensor_type_id` | `SMALLINT` | NON | — | FK → `smartcity.sensor_type(sensor_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Type de capteur concerné |
| `valid_year` | `SMALLINT` | NON | — | — | année | `PUB` | Année de validité (2020–2100) |
| `avg_curative_cost_tnd` | `NUMERIC(10,2)` | NON | — | — | TND | `PUB` | Coût moyen contrefactuel d'une panne curative |
| `failure_co2_emission_kg` | `NUMERIC(10,3)` | NON | — | — | kg CO₂ | `PUB` | Émission CO₂ estimée d'une panne curative évitée |
| `source` | `VARCHAR(150)` | NON | — | — | — | `PUB` | Source documentaire / hypothèse synthétique |

- **Unicités composites** : `UNIQUE (sensor_type_id, valid_year)`
- **Contraintes `CHECK`** : `maintenance_cost_ref_avg_curative_cost_tnd_check`: `CHECK (avg_curative_cost_tnd > 0::numeric)` ; `maintenance_cost_ref_failure_co2_emission_kg_check`: `CHECK (failure_co2_emission_kg >= 0::numeric)` ; `maintenance_cost_ref_valid_year_check`: `CHECK (valid_year >= 2020 AND valid_year <= 2100)`

### 4.14 `smartcity.ai_model` — Modèles d'IA
Registre versionné des modèles de validation, prédiction et détection d'anomalies. *(Volume live : **3** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `ai_model_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `INT` | Identifiant unique du modèle IA |
| `name` | `VARCHAR(100)` | NON | — | — | — | `INT` | Nom du modèle |
| `version` | `VARCHAR(30)` | NON | — | — | — | `INT` | Version sémantique (unicité `(name, version)`) |
| `task_type` | `VARCHAR(40)` | NON | — | — | — | `INT` | Tâche : `intervention_validation`, `failure_prediction`, `anomaly_detection` |
| `deployed_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Date/heure de déploiement |
| `is_active` | `BOOLEAN` | NON | `true` | — | bool | `INT` | Modèle actuellement actif |

- **Unicités composites** : `UNIQUE (name, version)`
- **Contraintes `CHECK`** : `ai_model_task_type_check`: `CHECK (task_type::text = ANY (ARRAY['intervention_validation'::character varying, 'failure_prediction'::character varying, 'anomaly_detection'::character varying]::text[]))`

### 4.15 `smartcity.intervention` — Interventions de maintenance
Opérations prédictives, correctives ou curatives (EN 13306) ; ≥ 2 techniciens distincts. *(Volume live : **180** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `intervention_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant unique de l'intervention |
| `sensor_id` | `UUID` | NON | — | FK → `smartcity.sensor(sensor_id)` (`ON DELETE RESTRICT`) | UUID | `INT` | Capteur maintenu |
| `cost_ref_id` | `INTEGER` | NON | — | FK → `smartcity.maintenance_cost_ref(cost_ref_id)` (`ON DELETE RESTRICT`) | — | `INT` | Référence curative annuelle applicable (trigger) |
| `nature` | `VARCHAR(20)` | NON | — | — | — | `INT` | Nature EN 13306 : `predictive`, `corrective`, `curative` |
| `started_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Début de l'intervention |
| `ended_at` | `TIMESTAMPTZ` | OUI | — | — | UTC | `INT` | Fin de l'intervention (`NULL` si en cours) |
| `cost_tnd` | `NUMERIC(10,2)` | NON | — | — | TND | `INT` | Coût réel facturé |
| `co2_impact_kg` | `NUMERIC(10,3)` | NON | `0` | — | kg CO₂ | `INT` | Empreinte carbone directe de l'intervention (déplacement, pièces) |
| `status` | `VARCHAR(25)` | NON | — | — | — | `INT` | Statut du workflow de validation |
| `description` | `TEXT` | OUI | — | — | — | `INT` | Compte-rendu technique |

- **Contraintes `CHECK`** : `chk_intervention_window`: `CHECK (ended_at IS NULL OR ended_at > started_at)` ; `intervention_co2_impact_kg_check`: `CHECK (co2_impact_kg >= 0::numeric)` ; `intervention_cost_tnd_check`: `CHECK (cost_tnd >= 0::numeric)` ; `intervention_nature_check`: `CHECK (nature::text = ANY (ARRAY['predictive'::character varying, 'corrective'::character varying, 'curative'::character varying]::text[]))` ; `intervention_status_check`: `CHECK (status::text = ANY (ARRAY['planned'::character varying, 'in_progress'::character varying, 'pending_validation'::character varying, 'validated'::character varying, 'rejected'::character varying, 'cancelled'::character varying]::text[]))`

### 4.16 `smartcity.intervention_technician` — Affectations techniciens
Association N:N empêchant qu'un même technicien soit à la fois `performer` et `validator`. *(Volume live : **377** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `intervention_id` | `UUID` | NON | — | **PK** ; FK → `smartcity.intervention(intervention_id)` (`ON DELETE CASCADE`) | UUID | `INT` | Intervention concernée |
| `technician_id` | `UUID` | NON | — | **PK** ; FK → `smartcity.technician(technician_id)` (`ON DELETE RESTRICT`) | UUID | `INT` | Technicien assigné (unicité PK = pas de double rôle) |
| `role` | `VARCHAR(20)` | NON | — | — | — | `INT` | Rôle : `performer` ou `validator` |
| `assigned_at` | `TIMESTAMPTZ` | NON | `now()` | — | UTC | `INT` | Horodatage d'affectation |
| `comment` | `TEXT` | OUI | — | — | — | `INT` | Observation ou motif de validation/rejet |

- **Contraintes `CHECK`** : `intervention_technician_role_check`: `CHECK (role::text = ANY (ARRAY['performer'::character varying, 'validator'::character varying]::text[]))`

### 4.17 `smartcity.ai_validation` — Validations IA
Verdicts et scores de confiance produits par les modèles IA sur les interventions. *(Volume live : **146** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `ai_validation_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant unique de l'évaluation IA |
| `intervention_id` | `UUID` | NON | — | FK → `smartcity.intervention(intervention_id)` (`ON DELETE CASCADE`) | UUID | `INT` | Intervention évaluée |
| `ai_model_id` | `SMALLINT` | NON | — | FK → `smartcity.ai_model(ai_model_id)` (`ON DELETE RESTRICT`) | — | `INT` | Version du modèle IA exécuté |
| `evaluated_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Horodatage d'inférence |
| `verdict` | `VARCHAR(20)` | NON | — | — | — | `INT` | Verdict : `approved`, `rejected`, `manual_review` |
| `confidence_score` | `NUMERIC(5,4)` | NON | — | — | 0–1 | `INT` | Score de confiance du modèle |
| `explanation` | `TEXT` | OUI | — | — | — | `INT` | Explication synthétique du verdict |

- **Unicités composites** : `UNIQUE (intervention_id, ai_model_id, evaluated_at)`
- **Contraintes `CHECK`** : `ai_validation_confidence_score_check`: `CHECK (confidence_score >= 0::numeric AND confidence_score <= 1::numeric)` ; `ai_validation_verdict_check`: `CHECK (verdict::text = ANY (ARRAY['approved'::character varying, 'rejected'::character varying, 'manual_review'::character varying]::text[]))`

### 4.18 `smartcity.citizen` — Citoyens engagés (PII isolée)
Profils nominatifs soumis à la Loi 2004-63 / INPDP. Accès direct révoqué à `role_analyst`/`role_dashboard`. *(Volume live : **400** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `citizen_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `PII` | Identifiant technique privé du citoyen |
| `analytic_pseudonym` | `VARCHAR(40)` | NON | — | UK | — | `PSEUDO` | Pseudonyme analytique unique exposé dans les vues Q3/I6 |
| `last_name` | `VARCHAR(80)` | NON | — | — | — | `PII` | Nom de famille (accès direct révoqué) |
| `first_name` | `VARCHAR(80)` | NON | — | — | — | `PII` | Prénom (accès direct révoqué) |
| `address` | `TEXT` | OUI | — | — | — | `PII` | Adresse postale (accès direct révoqué) |
| `district_id` | `SMALLINT` | NON | — | FK → `smartcity.district(district_id)` (`ON DELETE RESTRICT`) | — | `PSEUDO` | Arrondissement de résidence |
| `phone` | `VARCHAR(30)` | OUI | — | — | — | `PII` | Numéro de téléphone (accès direct révoqué) |
| `email` | `VARCHAR(254)` | NON | — | UK | — | `PII` | Email unique (accès direct révoqué) |
| `data_consent` | `BOOLEAN` | NON | `false` | — | bool | `PSEUDO` | Consentement explicite Loi 2004-63 |
| `consented_at` | `TIMESTAMPTZ` | OUI | — | — | UTC | `PSEUDO` | Horodatage de recueil du consentement (`NOT NULL` si `true`) |
| `registered_at` | `TIMESTAMPTZ` | NON | `now()` | — | UTC | `PSEUDO` | Date d'inscription |

- **Contraintes `CHECK`** : `chk_citizen_consent_timestamp`: `CHECK (data_consent = true AND consented_at IS NOT NULL OR data_consent = false AND consented_at IS NULL)` ; `citizen_email_check`: `CHECK (email::text ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'::text)`

### 4.19 `smartcity.mobility_type` — Types de mobilité
Modes de déplacement urbains et indicateur bas-carbone. *(Volume live : **8** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `mobility_type_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique du mode de mobilité |
| `code` | `VARCHAR(40)` | NON | — | UK | — | `PUB` | Code canonique unique |
| `label` | `VARCHAR(100)` | NON | — | UK | — | `PUB` | Libellé unique |
| `is_low_carbon` | `BOOLEAN` | NON | — | — | bool | `PUB` | `true` si mode doux / bas-carbone |

### 4.20 `smartcity.citizen_mobility_preference` — Préférences de mobilité citoyennes
Association N:N atomique (1FN) avec priorité et fréquence hebdomadaire. *(Volume live : **1 210** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `citizen_id` | `UUID` | NON | — | **PK** ; FK → `smartcity.citizen(citizen_id)` (`ON DELETE CASCADE`) | UUID | `PSEUDO` | Citoyen concerné |
| `mobility_type_id` | `SMALLINT` | NON | — | **PK** ; FK → `smartcity.mobility_type(mobility_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Mode de mobilité préféré |
| `priority` | `SMALLINT` | NON | — | — | 1–5 | `PSEUDO` | Rang de préférence (1 = prioritaire) |
| `weekly_frequency` | `SMALLINT` | NON | — | — | traj./sem | `PSEUDO` | Fréquence hebdomadaire déclarée (0–100) |

- **Contraintes `CHECK`** : `citizen_mobility_preference_priority_check`: `CHECK (priority >= 1 AND priority <= 5)` ; `citizen_mobility_preference_weekly_frequency_check`: `CHECK (weekly_frequency >= 0 AND weekly_frequency <= 100)`

### 4.21 `smartcity.consultation` — Consultations citoyennes
Concertations municipales (globales ou ciblées par arrondissement). *(Volume live : **12** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `consultation_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `PUB` | Identifiant unique de la consultation |
| `title` | `VARCHAR(200)` | NON | — | — | — | `PUB` | Titre de la consultation |
| `theme` | `VARCHAR(30)` | NON | — | — | — | `PUB` | Thématique municipale |
| `district_id` | `SMALLINT` | OUI | — | FK → `smartcity.district(district_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Arrondissement ciblé (`NULL` = toute la ville) |
| `opens_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `PUB` | Ouverture des contributions |
| `closes_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `PUB` | Clôture des contributions (`> opens_at`) |
| `engagement_points` | `INTEGER` | NON | — | — | pts | `PUB` | Points attribués par participation |
| `estimated_co2_impact_kg` | `NUMERIC(10,3)` | NON | `0` | — | kg CO₂ | `PUB` | Impact carbone estimé de l'initiative |

- **Unicités composites** : `UNIQUE (title, opens_at)`
- **Contraintes `CHECK`** : `chk_consultation_window`: `CHECK (closes_at > opens_at)` ; `consultation_engagement_points_check`: `CHECK (engagement_points >= 0)` ; `consultation_estimated_co2_impact_kg_check`: `CHECK (estimated_co2_impact_kg >= 0::numeric)` ; `consultation_theme_check`: `CHECK (theme::text = ANY (ARRAY['mobility'::character varying, 'environment'::character varying, 'waste'::character varying, 'energy'::character varying, 'lighting'::character varying, 'urban_planning'::character varying]::text[]))`

### 4.22 `smartcity.consultation_participation` — Participations aux consultations
Historique des participations validé dans la fenêtre `[opens_at, closes_at]`. *(Volume live : **1 400** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `participation_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `PSEUDO` | Identifiant unique de participation |
| `citizen_id` | `UUID` | NON | — | FK → `smartcity.citizen(citizen_id)` (`ON DELETE CASCADE`) | UUID | `PSEUDO` | Citoyen participant |
| `consultation_id` | `UUID` | NON | — | FK → `smartcity.consultation(consultation_id)` (`ON DELETE CASCADE`) | UUID | `PUB` | Consultation concernée |
| `participated_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `PSEUDO` | Date/heure de vote (trigger fenêtre) |
| `channel` | `VARCHAR(30)` | NON | — | — | — | `PSEUDO` | Canal utilisé (`mobile_app`, `web`, ...) |
| `summary_opinion` | `TEXT` | OUI | — | — | — | `PII*` | Synthèse d'avis (à modérer/anonymiser en prod) |

- **Unicités composites** : `UNIQUE (citizen_id, consultation_id)`
- **Contraintes `CHECK`** : `consultation_participation_channel_check`: `CHECK (channel::text = ANY (ARRAY['mobile_app'::character varying, 'web'::character varying, 'in_person_workshop'::character varying, 'urban_kiosk'::character varying]::text[]))`

### 4.23 `smartcity.citizen_eco_action` — Actions écologiques citoyennes
Frontière Option A (INPDP) : aucun lien FK vers `sensor` ni `vehicle_trip`. *(Volume live : **2 500** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `action_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `PSEUDO` | Identifiant unique de l'action |
| `citizen_id` | `UUID` | NON | — | FK → `smartcity.citizen(citizen_id)` (`ON DELETE CASCADE`) | UUID | `PSEUDO` | Citoyen auteur |
| `action_type` | `VARCHAR(30)` | NON | — | — | — | `PSEUDO` | Type d'action éco-citoyenne |
| `performed_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `PSEUDO` | Horodatage de réalisation |
| `co2_saved_kg` | `NUMERIC(10,3)` | NON | — | — | kg CO₂ | `PSEUDO` | Réduction d'empreinte carbone estimée |
| `awarded_points` | `INTEGER` | NON | — | — | pts | `PSEUDO` | Points crédités au score d'engagement |
| `validation_source` | `VARCHAR(20)` | NON | — | — | — | `PSEUDO` | Méthode de validation (`automatic`, `sensor`, ...) |

- **Contraintes `CHECK`** : `citizen_eco_action_action_type_check`: `CHECK (action_type::text = ANY (ARRAY['low_carbon_trip'::character varying, 'waste_report'::character varying, 'energy_challenge'::character varying, 'composting'::character varying, 'carpooling'::character varying]::text[]))` ; `citizen_eco_action_awarded_points_check`: `CHECK (awarded_points >= 0)` ; `citizen_eco_action_co2_saved_kg_check`: `CHECK (co2_saved_kg >= 0::numeric)` ; `citizen_eco_action_validation_source_check`: `CHECK (validation_source::text = ANY (ARRAY['automatic'::character varying, 'sensor'::character varying, 'moderator'::character varying, 'self_reported'::character varying]::text[]))`

### 4.24 `smartcity.vehicle_type` — Types de véhicules autonomes
Catégories de flotte municipale et capacité passagers. *(Volume live : **5** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `vehicle_type_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique du type de véhicule |
| `code` | `VARCHAR(40)` | NON | — | UK | — | `PUB` | Code canonique unique |
| `label` | `VARCHAR(100)` | NON | — | UK | — | `PUB` | Libellé unique |
| `passenger_capacity` | `SMALLINT` | NON | — | — | pass. | `PUB` | Capacité maximale en passagers |

- **Contraintes `CHECK`** : `vehicle_type_passenger_capacity_check`: `CHECK (passenger_capacity > 0)`

### 4.25 `smartcity.energy_type` — Types d'énergie
Sources énergétiques de la flotte et étalon `thermal_reference`. *(Volume live : **5** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `energy_type_id` | `SMALLINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique du type d'énergie |
| `code` | `VARCHAR(30)` | NON | — | UK | — | `PUB` | Code (`electric`, `hydrogen`, `solar_electric`, `hybrid`, `thermal_reference`) |
| `label` | `VARCHAR(80)` | NON | — | UK | — | `PUB` | Libellé unique |
| `is_renewable` | `BOOLEAN` | NON | — | — | bool | `PUB` | Source renouvelable ou non |

- **Contraintes `CHECK`** : `energy_type_code_check`: `CHECK (code::text = ANY (ARRAY['electric'::character varying, 'hydrogen'::character varying, 'solar_electric'::character varying, 'hybrid'::character varying, 'thermal_reference'::character varying]::text[]))`

### 4.26 `smartcity.emission_factor` — Facteurs d'émission CO₂
Facteurs versionnés par énergie et année (`g_co2_per_km`, reproductibilité Q5). *(Volume live : **10** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `factor_id` | `INTEGER` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `PUB` | Identifiant unique du facteur |
| `energy_type_id` | `SMALLINT` | NON | — | FK → `smartcity.energy_type(energy_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Énergie qualifiée |
| `valid_year` | `SMALLINT` | NON | — | — | année | `PUB` | Année de validité (2020–2100) |
| `g_co2_per_km` | `NUMERIC(8,3)` | NON | — | — | g CO₂/km | `PUB` | Intensité carbone par km |
| `source` | `VARCHAR(150)` | NON | — | — | — | `PUB` | Source / référence méthodologique synthétique |

- **Unicités composites** : `UNIQUE (energy_type_id, valid_year)`
- **Contraintes `CHECK`** : `emission_factor_g_co2_per_km_check`: `CHECK (g_co2_per_km >= 0::numeric)` ; `emission_factor_valid_year_check`: `CHECK (valid_year >= 2020 AND valid_year <= 2100)`

### 4.27 `smartcity.autonomous_vehicle` — Véhicules autonomes municipaux
Parc de véhicules suivis en temps réel. *(Volume live : **24** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `vehicle_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant unique du véhicule |
| `license_plate` | `VARCHAR(30)` | NON | — | UK | — | `INT` | Plaque d'immatriculation unique |
| `vehicle_type_id` | `SMALLINT` | NON | — | FK → `smartcity.vehicle_type(vehicle_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Type de véhicule |
| `energy_type_id` | `SMALLINT` | NON | — | FK → `smartcity.energy_type(energy_type_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Énergie utilisée |
| `status` | `VARCHAR(20)` | NON | — | — | — | `INT` | Statut : `in_service`, `charging`, `maintenance`, `out_of_service` |
| `commissioned_at` | `DATE` | NON | — | — | date | `INT` | Date de mise en service |
| `range_km` | `NUMERIC(7,2)` | NON | — | — | km | `INT` | Autonomie nominale |

- **Contraintes `CHECK`** : `autonomous_vehicle_range_km_check`: `CHECK (range_km > 0::numeric)` ; `autonomous_vehicle_status_check`: `CHECK (status::text = ANY (ARRAY['in_service'::character varying, 'charging'::character varying, 'maintenance'::character varying, 'out_of_service'::character varying]::text[]))`

### 4.28 `smartcity.vehicle_position` — Positions GPS temps réel
Hypertable TimescaleDB (chunk 1 j, compressée > 30 j) de télémétrie flotte. *(Volume live : **59 739** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `ts` | `TIMESTAMPTZ` | NON | — | **PK** | UTC | `INT` | Horodatage GPS (dimension temporelle hypertable) |
| `vehicle_id` | `UUID` | NON | — | **PK** ; FK → `smartcity.autonomous_vehicle(vehicle_id)` (`ON DELETE CASCADE`) | UUID | `INT` | Véhicule émetteur |
| `latitude` | `DOUBLE PRECISION` | NON | — | — | °N | `INT` | Latitude GPS (bbox Sousse) |
| `longitude` | `DOUBLE PRECISION` | NON | — | — | °E | `INT` | Longitude GPS (bbox Sousse) |
| `speed_kmh` | `NUMERIC(6,2)` | NON | — | — | km/h | `INT` | Vitesse instantanée (0–180) |
| `heading_deg` | `NUMERIC(5,2)` | OUI | — | — | ° | `INT` | Cap boussole (`[0, 360)`) |
| `energy_level_pct` | `NUMERIC(5,2)` | NON | — | — | % | `INT` | Niveau de batterie / réservoir (0–100) |
| `passenger_count` | `SMALLINT` | NON | `0` | — | pass. | `INT` | Nombre de passagers à bord |

- **Contraintes `CHECK`** : `vehicle_position_energy_level_pct_check`: `CHECK (energy_level_pct >= 0::numeric AND energy_level_pct <= 100::numeric)` ; `vehicle_position_heading_deg_check`: `CHECK (heading_deg IS NULL OR heading_deg >= 0::numeric AND heading_deg < 360::numeric)` ; `vehicle_position_latitude_check`: `CHECK (latitude >= 35.6::double precision AND latitude <= 36.1::double precision)` ; `vehicle_position_longitude_check`: `CHECK (longitude >= 10.4::double precision AND longitude <= 10.8::double precision)` ; `vehicle_position_passenger_count_check`: `CHECK (passenger_count >= 0)` ; `vehicle_position_speed_kmh_check`: `CHECK (speed_kmh >= 0::numeric AND speed_kmh <= 180::numeric)`

### 4.29 `smartcity.vehicle_trip` — Trajets de véhicules autonomes
Trajets normalisés entre stations avec facteurs d'émission véhicule et référence. *(Volume live : **4 000** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `trip_id` | `UUID` | NON | `gen_random_uuid()` | **PK** | UUID | `INT` | Identifiant unique du trajet |
| `vehicle_id` | `UUID` | NON | — | FK → `smartcity.autonomous_vehicle(vehicle_id)` (`ON DELETE RESTRICT`) | UUID | `INT` | Véhicule ayant effectué le trajet |
| `origin_station_id` | `INTEGER` | NON | — | FK → `smartcity.urban_station(station_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Station de départ |
| `destination_station_id` | `INTEGER` | NON | — | FK → `smartcity.urban_station(station_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Station d'arrivée (`<> origin_station_id`) |
| `departed_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Départ effectif |
| `arrived_at` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Arrivée effective (`> departed_at`) |
| `distance_km` | `NUMERIC(8,3)` | NON | — | — | km | `INT` | Distance parcourue (`> 0`) |
| `energy_consumed_kwh` | `NUMERIC(9,3)` | NON | — | — | kWh | `INT` | Énergie consommée (`>= 0`) |
| `total_passengers` | `SMALLINT` | NON | — | — | pass. | `INT` | Passagers transportés sur le trajet |
| `vehicle_factor_id` | `INTEGER` | NON | — | FK → `smartcity.emission_factor(factor_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Facteur d'émission du véhicule (année départ) |
| `baseline_factor_id` | `INTEGER` | NON | — | FK → `smartcity.emission_factor(factor_id)` (`ON DELETE RESTRICT`) | — | `PUB` | Facteur contrefactuel `thermal_reference` (année départ) |

- **Contraintes `CHECK`** : `chk_trip_distinct_stations`: `CHECK (origin_station_id <> destination_station_id)` ; `chk_trip_window`: `CHECK (arrived_at > departed_at)` ; `vehicle_trip_distance_km_check`: `CHECK (distance_km > 0::numeric)` ; `vehicle_trip_energy_consumed_kwh_check`: `CHECK (energy_consumed_kwh >= 0::numeric)` ; `vehicle_trip_total_passengers_check`: `CHECK (total_passengers >= 0)`

### 4.30 `ops.etl_run` — Exécutions ETL & Provenance
Journal d'audit des pipelines avec équation de réconciliation `CHECK` et colonnes de provenance Tier 1 (`sql/07_data_provenance.sql`). *(Volume live : **10** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `etl_run_id` | `BIGINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `INT` | Identifiant séquentiel du lot ETL |
| `pipeline_name` | `VARCHAR(80)` | NON | — | — | — | `INT` | Nom du pipeline exécuté |
| `started_at` | `TIMESTAMPTZ` | NON | `now()` | — | UTC | `INT` | Début d'exécution |
| `finished_at` | `TIMESTAMPTZ` | OUI | — | — | UTC | `INT` | Fin d'exécution (`>= started_at`) |
| `status` | `VARCHAR(20)` | NON | — | — | — | `INT` | Statut : `running`, `succeeded`, `partial`, `failed` |
| `rows_read` | `INTEGER` | NON | `0` | — | lignes | `INT` | Total lu depuis Bronze |
| `rows_loaded` | `INTEGER` | NON | `0` | — | lignes | `INT` | Total inséré dans Gold |
| `rows_rejected` | `INTEGER` | NON | `0` | — | lignes | `INT` | Total mis en quarantaine dans `ops.etl_reject` |
| `rows_duplicated` | `INTEGER` | NON | `0` | — | lignes | `INT` | Total ignoré car doublon / déjà présent |
| `source_checksum` | `VARCHAR(64)` | OUI | — | — | SHA-256 | `INT` | Empreinte de contrôle du lot source |
| `error_message` | `TEXT` | OUI | — | — | — | `INT` | Message d'erreur en cas d'échec |
| `source_kind` | `VARCHAR(32)` | NON | `'synthetic_private'::character varying` | — | — | `PUB` | Provenance : `real_api`, `modeled_cams`, `real_open_data`, `hybrid_proxy`, `synthetic_private` |
| `source_url` | `TEXT` | OUI | — | — | URL | `PUB` | Point de terminaison API ou source documentaire citée |
| `source_note` | `TEXT` | OUI | — | — | — | `PUB` | Précisions méthodologiques (ex. résolution CAMS, formule proxy) |

- **Contraintes `CHECK`** : `chk_etl_run_finished_after_start`: `CHECK (finished_at IS NULL OR finished_at >= started_at)` ; `chk_etl_run_row_reconciliation`: `CHECK ((status::text = ANY (ARRAY['running'::character varying, 'failed'::character varying]::text[])) OR rows_read = (rows_loaded + rows_rejected + rows_duplicated))` ; `chk_etl_run_source_kind`: `CHECK (source_kind::text = ANY (ARRAY['real_api'::character varying, 'modeled_cams'::character varying, 'real_open_data'::character varying, 'hybrid_proxy'::character varying, 'synthetic_private'::character varying]::text[]))` ; `etl_run_rows_duplicated_check`: `CHECK (rows_duplicated >= 0)` ; `etl_run_rows_loaded_check`: `CHECK (rows_loaded >= 0)` ; `etl_run_rows_read_check`: `CHECK (rows_read >= 0)` ; `etl_run_rows_rejected_check`: `CHECK (rows_rejected >= 0)` ; `etl_run_status_check`: `CHECK (status::text = ANY (ARRAY['running'::character varying, 'succeeded'::character varying, 'partial'::character varying, 'failed'::character varying]::text[]))`

### 4.31 `ops.etl_reject` — Quarantaine des rejets ETL
Enregistrements invalides isolés en JSONB avec `rule_code` explicite. *(Volume live : **8 838** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `reject_id` | `BIGINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `INT` | Identifiant unique du rejet |
| `etl_run_id` | `BIGINT` | NON | — | FK → `ops.etl_run(etl_run_id)` (`ON DELETE CASCADE`) | — | `INT` | Lot ETL d'origine |
| `source_file` | `VARCHAR(255)` | NON | — | — | — | `INT` | Nom du fichier source Bronze |
| `line_number` | `INTEGER` | OUI | — | — | — | `INT` | Numéro de ligne incriminée |
| `rule_code` | `VARCHAR(60)` | NON | — | — | — | `INT` | Code normalisé de la règle violée |
| `error_detail` | `TEXT` | NON | — | — | — | `INT` | Description de l'anomalie |
| `raw_payload` | `JSONB` | NON | — | — | JSONB | `INT` | Charge utile brute mise en quarantaine |
| `created_at` | `TIMESTAMPTZ` | NON | `now()` | — | UTC | `INT` | Horodatage d'enregistrement du rejet |

- **Contraintes `CHECK`** : `etl_reject_line_number_check`: `CHECK (line_number IS NULL OR line_number >= 0)`

### 4.32 `ops.periodic_report` — Rapports périodiques
Métadonnées et synthèse JSON des rapports quotidiens de qualité de l'air. *(Volume live : **1** lignes)*

| Colonne | Type SQL | Null | Défaut | Clé / FK (`ON DELETE`) | Unité | Class. | Description |
| --- | --- | :---: | --- | --- | :---: | :---: | --- |
| `report_id` | `BIGINT` | NON | `IDENTITY (BY DEFAULT)` | **PK** | — | `INT` | Identifiant unique du rapport généré |
| `report_type` | `VARCHAR(60)` | NON | — | — | — | `INT` | Type de rapport (ex. `daily_air_quality`) |
| `period_start` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Début de la période analysée |
| `period_end` | `TIMESTAMPTZ` | NON | — | — | UTC | `INT` | Fin de la période (`> period_start`) |
| `generated_at` | `TIMESTAMPTZ` | NON | `now()` | — | UTC | `INT` | Horodatage de génération |
| `artifact_path` | `TEXT` | NON | — | — | chemin | `INT` | Chemin de l'artifact généré (`data/reports/...`) |
| `summary_json` | `JSONB` | NON | `'{}'::jsonb` | — | JSONB | `INT` | Synthèse structurée du rapport |
| `etl_run_id` | `BIGINT` | OUI | — | FK → `ops.etl_run(etl_run_id)` (`ON DELETE SET NULL`) | — | `INT` | Lot ETL associé (optionnel) |

- **Contraintes `CHECK`** : `chk_periodic_report_window`: `CHECK (period_end > period_start)`

---

## 5. Vues, agrégat continu et fonctions analytiques déployés

| Objet SQL | Type | Description |
| --- | --- | --- |
| `smartcity.ca_air_quality_hourly` | Agrégat continu (`materialized_only = false`) | Moyennes/min/max/count horaires par `(sensor_id, metric_type_id)` sur `valid`/`recalibrated` (politique : `start_offset = 95 days`, `end_offset = 1 hour`, `schedule_interval = 1 hour`). |
| `smartcity.v_sensor_current_status` | Vue utilitaire | État actuel des capteurs (ligne ouverte `ended_at IS NULL` de `sensor_status_history`). |
| `smartcity.v_intervention_enriched` | Vue utilitaire | Durée dérivée (min), économies TND & CO₂ vs `maintenance_cost_ref`, décompte techniciens & dernier verdict IA. |
| `smartcity.v_vehicle_trip_enriched` | Vue utilitaire | Durée dérivée (s), CO₂ réel/référence/économisé (kg, g/km, kg/passager). |
| `smartcity.v_citizen_public_profile` | Vue INPDP (`PSEUDO`) | Profil citoyen pseudonymisé sans aucune colonne PII directe. |
| `smartcity.v_citizen_engagement_score` | Vue INPDP (`PSEUDO`) | Score dynamique d'engagement (citoyens `data_consent = TRUE` uniquement, `PERCENT_RANK`). |
| `smartcity.fn_q1_polluted_zones(p_ref_ts, p_hours)` | Fonction SQL (`STABLE`) | **Q1** : classement multi-polluants des arrondissements sur fenêtre glissante. |
| `smartcity.v_q1_polluted_zones_24h` | Vue | Raccourci **Q1** sur les 24 dernières heures (`now()`). |
| `smartcity.fn_q2_sensor_availability(p_start, p_end)` | Fonction SQL (`STABLE`) | **Q2** : taux SLA pondéré dans le temps vs snapshot instantané par arrondissement. |
| `smartcity.v_q2_sensor_availability_30d` | Vue | Raccourci **Q2** sur les 30 derniers jours. |
| `smartcity.v_q3_top_eco_citizens` | Vue INPDP (`PSEUDO`) | **Q3** : palmarès des citoyens les plus engagés (zéro PII). |
| `smartcity.fn_q4_predictive_interventions(p_ref_ts)` | Fonction SQL (`STABLE`) | **Q4** : interventions prédictives du mois calendaire (`Africa/Tunis`) et économies TND/CO₂. |
| `smartcity.v_q4_predictive_interventions_current_month` | Vue | Raccourci **Q4** pour le mois courant (`Africa/Tunis`). |
| `smartcity.v_q4_predictive_interventions_monthly` | Vue | Évolution mensuelle **Q4** des interventions prédictives et économies. |
| `smartcity.v_q5_top_co2_trips` | Vue | **Q5** : trajets autonomes classés par CO₂ économisé total (kg) et efficacité (g/km). |
| `smartcity.v_q5_top_co2_corridors` | Vue | **Q5** : corridors origine→destination agrégés par réduction de CO₂. |
| `smartcity.v_i1_traffic_pollution_lag` | Vue | **I1** : corrélation décalée Trafic → Pollution (`PM2.5`, `NO2`) aux lags 0, 1, 2 et 3 h. |
| `smartcity.v_i2_maintenance_mtbf_roi` | Vue | **I2** : MTBF, MTTR moyen/médian, taux de récidive à 30 j et ROI par type/nature. |
| `smartcity.v_i3_ai_validation_audit` | Vue | **I3** : matrice de confusion verdict IA vs validateur humain et calibration par tranche de confiance. |
| `smartcity.v_i4_sensor_anomalies` | Vue | **I4** : capteurs figés (`frozen_sensor`, ε = `1e-9`) et pics (`high_spike`/`low_spike`, `|z| > 3` sur 7 j). |
| `smartcity.v_i5_corridor_prioritization` | Vue | **I5** : score de priorité corridors (`0.40` pollution + `0.35` efficacité CO₂ + `0.25` demande citoyenne). |
| `smartcity.v_i6_district_sustainability_index` | Vue | **I6** : indice composite de durabilité 0–100 (5 piliers équipondérés à 20 %). |
| `ops.v_data_provenance_summary` | Vue d'exploitation (`PUB`) | Synthèse Tier 1 par `(pipeline_name, source_kind)` : dernier run, volumes cumulés (`cumulative_rows_loaded`, `cumulative_rows_rejected`), `source_url`, `source_note`. |
