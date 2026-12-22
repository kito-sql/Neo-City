# Rapport Théorique — Neo-Sousse 2030 : Smart City Analytics Platform

| Champ | Valeur |
| --- | --- |
| **Institution** | Université de Sousse — École Nationale d'Ingénieurs de Sousse (ENISo) |
| **Département** | Département d'Informatique Appliquée |
| **Filière / Section** | IA2 — Année universitaire **2026/2027** |
| **Projet de module** | *Smart City Analytics Platform* — Plateforme Intelligente de Gestion des Données Urbaines (*Bases de Données*, intitulé inféré du contexte du module) |
| **Document de référence** | `__PM 26-27_.pdf` (4 pages, version fournie) |
| **Auteur(s)** | `[Nom(s) de l'étudiant / binôme]` |
| **Encadrant(s)** | `[Nom de l'enseignant / encadrant]` |
| **Date de soutenance** | `[Date de soutenance]` |
| **Convention linguistique** | Rapport académique et dictionnaire en **français** ; identifiants SQL, code, vues et API en **anglais** (voir glossaire FR ↔ EN, Annexe B) |
| **Statut des données** | **Hybride — Tier 1** : sources publiques/modélisées réelles (Open-Meteo CAMS, Open-Meteo Solar, OSM Nominatim, Ember/ADEME) + domaines privés/PII **synthétiques** (`seed = 20262027`) |

> [!WARNING]
> **Avertissement sur l'authenticité et la provenance des données (Tier 1)**
> La plateforme combine des **données publiques et modélisées réelles** — frontières et stations OpenStreetMap Nominatim (`real_open_data`), facteurs d'émission cités Ember/ADEME (`real_open_data`), séries horaires atmosphériques **Copernicus CAMS via Open-Meteo** (`modeled_cams`, grille ~11–40 km et non capteurs de rue), proxy d'éclairage public Open-Meteo Solar (`hybrid_proxy`) — avec des **données 100 % synthétiques** (`synthetic_private`, `seed = 20262027`) pour les domaines privés ou nominatifs (citoyens, techniciens, maintenance, flotte, trafic/énergie/déchets). **Aucune donnée personnelle réelle** n'est utilisée. La traçabilité par pipeline est enregistrée dans `ops.etl_run` et `ops.v_data_provenance_summary`.

---

## Table des matières

1. [Audit exécutif du cahier des charges (`__PM 26-27_.pdf`)](#1-audit-exécutif-du-cahier-des-charges-__pm-26-27_pdf)
2. [A.1 — Modélisation Conceptuelle (Diagramme E/A)](#2-a1--modélisation-conceptuelle-diagramme-ea)
3. [A.2 — Cardinalités et Contraintes d'Intégrité](#3-a2--cardinalités-et-contraintes-dintégrité)
4. [A.3 — Modèle Relationnel Normalisé (32 tables)](#4-a3--modèle-relationnel-normalisé-32-tables)
5. [A.4 — Analyse des Redondances et Pièges de Normalisation](#5-a4--analyse-des-redondances-et-pièges-de-normalisation)
6. [A.5 — Dépendances Fonctionnelles (Couverture Minimale $F_{min}$)](#6-a5--dépendances-fonctionnelles-couverture-minimale-f_min)
7. [A.6 — Clés, Identifiants et Politiques Référentielles](#7-a6--clés-identifiants-et-politiques-référentielles)
8. [A.7 — Vérification des Formes Normales (1FN → 2FN → 3FN → BCNF)](#8-a7--vérification-des-formes-normales-1fn--2fn--3fn--bcnf)
9. [A.8 — Décomposition Optimisée en BCNF](#9-a8--décomposition-optimisée-en-bcnf)
10. [Annexe A — Architecture Technique, Volumétrie et Performances](#10-annexe-a--architecture-technique-volumétrie-et-performances)
11. [Annexe B — Glossaire Bilingue Français ↔ Anglais](#11-annexe-b--glossaire-bilingue-français--anglais)
12. [Annexe C — Traçabilité des Questions Métiers (Q1–Q5) et Analyses Innovantes (I1–I6)](#12-annexe-c--traçabilité-des-questions-métiers-q1q5-et-analyses-innovantes-i1i6)

---

## 1. Audit exécutif du cahier des charges (`__PM 26-27_.pdf`)

Une lecture critique des 4 pages de l'énoncé officiel met en évidence plusieurs lacunes structurelles, sémantiques et réglementaires qui doivent être résolues explicitement avant l'implémentation SQL.

### 1.1 Synthèse des anomalies et lacunes par sévérité

| Sévérité | Nb | Constats principaux dans `__PM 26-27_.pdf` |
| --- | :---: | --- |
| **CRITIQUE** | 6 | Absence de table de mesures temporelles (`sensor_reading`) pour Q1 ; absence d'entité `district` (arrondissement) et de modèle spatial pour Q2/Q1 ; absence d'historique des statuts capteur (`sensor_status_history`) rendant impossible le calcul d'un vrai taux de disponibilité ; absence de référentiel de coûts évités (`maintenance_cost_ref`) pour Q4 ; absence des entités technicien/certification/modèle IA et de la contrainte multi-lignes « ≥ 2 techniciens » ; absence de télémétrie GPS temps réel (`vehicle_position`) et de facteurs d'émission versionnés (`emission_factor`) pour Q5. |
| **ÉLEVÉE** | 7 | Propriétaire embarqué dans capteur (violation 3FN) ; attributs dérivés (`duree`, `score_engagement`, `co2_economise`) ; attributs multivalués citoyens (violation 1FN) ; chevauchement terminologique EN 13306 entre *corrective* et *curative* ; exposition de données personnelles sans consentement/pseudonymisation (Loi 2004-63 / INPDP) ; piège BCNF polymorphique si `sensor_type_id` est dupliqué dans `sensor_reading` ; ambiguïté temporelle de « ce mois-ci » sans fuseau horaire (`Africa/Tunis`) ni date de référence paramétrable. |
| **MOYENNE** | 5 | Barème des 5 critères d'évaluation non pondéré, absence de taille d'équipe/échéance/format de remise ; aucun volume de données cible pour prouver la performance des requêtes ; absence de lien inter-domaine mesurable entre engagement citoyen et empreinte carbone ; formule et échelle du score écologique non définies ; métrique de classement Q5 ambiguë (kg total vs g/km vs agrégation corridor). |
| **FAIBLE** | 3 | Titre exact du module et nom de l'enseignant absents de l'en-tête ; glyphe de trait d'union insécable dégradé dans `"NeoSousse 2030"` (extrait en `NeoSousse 2030`, p. 1) ; guillemets typographiques incohérents (`”...”` vs `"..."` p. 1, `d‘Évaluation` p. 4). |

### 1.2 Lacunes de métadonnées et de gouvernance

1. **En-tête incomplet** : le document mentionne *Département d'Informatique Appliquée*, *PROJET DE MODULE*, *Section : IA2* et *Année universitaire : 2026/2027*, sans intitulé formel du module ni contacts pédagogiques. Ce rapport utilise donc des espaces réservés neutres (`[Nom(s) de l'étudiant / binôme]`, `[Nom de l'enseignant / encadrant]`, `[Date de soutenance]`).
2. **Critères non pondérés (p. 4)** : les cinq critères (*Rigueur de la modélisation*, *Performance des requêtes*, *Qualité de l'interface utilisateur*, *Cohérence des jeux de données et scénarios de test*, *Innovation analytique*) ne comportent pas de coefficients ni de seuils de validation.
3. **Volumétrie non spécifiée** : une démonstration sur quelques dizaines de lignes ne prouve pas la performance SQL. L'architecture déploie un jeu de données cible réaliste (environ **260 000+ mesures capteurs** et **60 000+ positions GPS**, chiffres exacts confirmés en Annexe A) sur **TimescaleDB**.
4. **Conventions linguistiques** : l'énoncé étant en français, tous les livrables académiques et l'interface utilisateur de documentation sont rédigés en français, tandis que l'ensemble du code SQL/Python/Streamlit adopte l'**anglais** pour l'interopérabilité logicielle (glossaire complet en Annexe B).

### 1.3 Matrice de traçabilité : Questions métiers (p. 2) ↔ Besoins fonctionnels (pp. 1–2)

| Question métier (PDF p. 2) | Source PDF | Écart identifié dans l'énoncé | Résolution dans le schéma `smartcity` |
| --- | --- | --- | --- |
| **Q1.** Zones les plus polluées sur les **dernières 24 heures** | §1 Capteurs | **CRITIQUE** : aucune entité de relevés/mesures, aucun code polluant (`PM2.5`, `PM10`, `NO2`, `O3`, `CO`, `AQI`), aucune unité ni horodatage. | Ajout de `metric_type`, hypertable TimescaleDB `sensor_reading`, agrégat continu `ca_air_quality_hourly` et fonction paramétrée `fn_q1_polluted_zones(p_ref_ts, p_hours)`. |
| **Q2.** **Taux de disponibilité** des capteurs **par arrondissement** | §1 Capteurs | **CRITIQUE** : seul le statut courant existe ; pas d'entité `district` ni d'historique horodaté. Un ratio instantané `actif/total` n'est **pas** un taux SLA. | Ajout de `district` et `sensor_status_history` (contrainte `EXCLUDE USING gist` sans chevauchement). Fonction `fn_q2_sensor_availability(p_start, p_end)` exposant **à la fois** le SLA pondéré dans le temps et le taux instantané. |
| **Q3.** Citoyens les plus engagés dans la **réduction de leur empreinte carbone** | §3 Citoyens | **ÉLEVÉE** : score écologique mentionné sans formule ni période, et aucune entité d'actions éco-citoyennes reliée au CO₂. PII exposées sans consentement. | Ajout de `citizen_eco_action`, `consultation`, `consultation_participation`, `mobility_type`, `citizen_mobility_preference`. Score calculé dynamiquement dans `v_citizen_engagement_score` et vue pseudonymisée `v_q3_top_eco_citizens`. |
| **Q4.** Nombre d'**interventions prédictives ce mois-ci** et **économie générée** | §2 Maintenance | **CRITIQUE** : coût enregistré sans **coût de référence contrefactuel** pour calculer l'économie. Manquent `technician`, `certification`, `ai_model`, `ai_validation` et la règle ≥ 2 techniciens distincts. | Ajout de `specialty`, `certification_body`, `technician`, `technician_certification`, `maintenance_cost_ref`, `ai_model`, `ai_validation`, `intervention_technician` + trigger `DEFERRABLE`. Fonction `fn_q4_predictive_interventions(p_ref_ts)` bornée en `Africa/Tunis`. |
| **Q5.** Trajets de véhicules autonomes avec la **plus grande réduction de CO₂** | §4 Véhicules | **CRITIQUE / MOYENNE** : pas de télémétrie GPS temps réel, pas de stations normalisées, pas de distance ni de facteur d'émission versionné. Métrique de classement ambiguë. | Ajout de `urban_station`, `vehicle_type`, `energy_type`, `emission_factor` (versionné par année), hypertable `vehicle_position` et `vehicle_trip`. Vues `v_q5_top_co2_trips` (kg absolus et g/km) et `v_q5_top_co2_corridors`. |

### 1.4 Clarification normative de la maintenance (EN 13306)

La norme européenne **EN 13306** (terminologie de la maintenance) définit deux grandes familles : la maintenance **préventive** (incluant la maintenance *prédictive / conditionnelle*) et la maintenance **corrective**, laquelle englobe la maintenance **palliative** (dépannage provisoire) et la maintenance **curative** (réparation définitive de la cause racine).

Comme le cahier des charges énumère côte à côte « *prédictive, corrective, curative* » (p. 2), notre domaine `intervention.nature` retient explicitement les trois valeurs en levant toute ambiguïté :

| Valeur SQL (`intervention.nature`) | Définition normalisée retenue pour Neo-Sousse 2030 | Correspondance EN 13306 |
| --- | --- | --- |
| `'predictive'` | Intervention proactive déclenchée par alerte ML ou dérive de mesure **avant** panne fonctionnelle. | Préventive conditionnelle / prédictive |
| `'corrective'` | Réglage, recalibrage ou dépannage palliatif rétablissant temporairement le service après alerte de dégradation. | Corrective palliative |
| `'curative'` | Remplacement ou réparation définitive de la cause racine après défaillance totale (`out_of_service`). | Corrective curative |

### 1.5 Conformité à la Loi Organique tunisienne n° 2004-63 (INPDP)

Les profils citoyens (`last_name`, `first_name`, `address`, `phone`, `email`, préférences de mobilité, opinions de consultation) et les journaux techniciens constituent des **données à caractère personnel** encadrées en Tunisie par la **Loi Organique n° 2004-63 du 27 juillet 2004** sous le contrôle de l'**INPDP** (*Instance Nationale de Protection des Données Personnelles*). L'architecture implémente le principe de *Privacy by Design* :

1. **Consentement explicite et traçable** : colonnes `data_consent` (`BOOLEAN`) et `consented_at` (`TIMESTAMPTZ`) avec contrainte `CHECK` imposant un horodatage lorsque le consentement est accordé (et `NULL` sinon).
2. **Pseudonymisation analytique** : colonne unique `analytic_pseudonym` (ex. `CIT-XXXX...`) utilisée exclusivement dans les vues analytiques `v_citizen_public_profile`, `v_citizen_engagement_score` et `v_q3_top_eco_citizens`.
3. **Isolation RBAC stricte** : les rôles `role_analyst` (`ns_analyst`) et `role_dashboard` (`ns_dashboard`) ne disposent **d'aucun droit `SELECT`** sur `smartcity.citizen` ni sur ses colonnes nominatives (`REVOKE ALL ON TABLE smartcity.citizen`). Ils lisent uniquement les vues pseudonymisées. *(Remarque de gouvernance : dans cette maquette pédagogique, les coordonnées professionnelles de `smartcity.technician` et `smartcity.owner` restent lisibles par les rôles analytiques ; en mise en production réelle, elles devront également être encapsulées derrière des vues filtrées.)*
4. **Minimisation et Option A** : aucune liaison nominative entre un citoyen et un capteur ou un trajet autonome individuel (pas de traçage individuel des déplacements).
5. **Durée de conservation (recommandation de gouvernance)** : en contexte réel, les données brutes nominatives devraient être purgées/anonymisées à échéance contractuelle (ex. 24 mois après retrait de consentement) et les traces GPS brutes agrégées/compressées après 30 jours.

### 1.6 Justification du choix architectural : Option A (lien citoyen ↔ carbone)

Pour relier l'engagement citoyen (Q3) à la réduction d'empreinte carbone sans violer la minimisation des données ni alourdir le schéma, quatre options ont été évaluées :

- **Option A (retenue)** : les citoyens sont liés à la réduction carbone **uniquement via `smartcity.citizen_eco_action`** (actions éco-citoyennes agrégées/validées : trajet bas-carbone, signalement déchets, défi énergie, compostage, covoiturage), **sans clé étrangère directe** vers `sensor` ou `vehicle_trip`.
  - *Avantages* : conformité maximale à la Loi 2004-63 (aucun profilage de trajets individuels ni corrélation citoyen ↔ capteur), schéma BCNF épuré, couplage faible entre contextes bornés (*Citizens* vs *IoT* vs *Autonomous Fleet*).
  - *Extension future documentée (**Option B**)* : l'ajout ultérieur d'une table `citizen_sensor_report(report_id, citizen_id, sensor_id, reported_at, issue_type, status)` permettrait le signalement participatif de capteurs défaillants, avec pseudonymisation stricte et contrôle de consentement dédié.

### 1.7 Géographie et déterminisme temporel

- **Arrondissements de Neo-Sousse 2030** : les **4 délégations urbaines officielles** de la commune de Sousse — *Sousse Médina*, *Sousse Jawhara*, *Sousse Riadh* et *Sousse Sidi Abdelhamid* (`is_metro_extension = false`) — sont complétées par **2 extensions métropolitaines** adjacentes du gouvernorat de Sousse — *Hammam Sousse* et *Akouda* (`is_metro_extension = true`) — afin d'enrichir les corridors autonomes et cartes thermiques tout en les identifiant explicitement.
- **Fuseau horaire** : tous les horodatages sont stockés en `TIMESTAMPTZ` (UTC interne) ; les calculs métiers mensuels/journaliers (Q4, rapports quotidiens) projettent explicitement vers `Africa/Tunis` (UTC+1, sans heure d'été).
- **Reproductibilité** : toutes les fonctions SQL analytiques (`fn_q1_polluted_zones`, `fn_q2_sensor_availability`, `fn_q4_predictive_interventions`) acceptent un paramètre de référence temporelle `p_ref_ts TIMESTAMPTZ DEFAULT now()`, garantissant des démonstrations stables même plusieurs mois après la génération des données.

---

## 2. A.1 — Modélisation Conceptuelle (Diagramme E/A)

Le modèle conceptuel couvre **5 contextes bornés** (*Bounded Contexts*) dans le schéma métier `smartcity` (29 entités/associations normalisées), complétés par un schéma technique d'exploitation `ops` (3 tables, présentées en A.3) :

1. **Référentiel Géographique** : `district`, `urban_station`
2. **Parc Capteurs & Séries Temporelles IoT** : `sensor_type`, `metric_type`, `owner`, `sensor`, `sensor_status_history`, `sensor_reading`
3. **Maintenance, Certifications & Validation IA** : `specialty`, `certification_body`, `technician`, `technician_certification`, `maintenance_cost_ref`, `ai_model`, `intervention`, `intervention_technician`, `ai_validation`
4. **Citoyens Engagés & Consultations** : `citizen`, `mobility_type`, `citizen_mobility_preference`, `consultation`, `consultation_participation`, `citizen_eco_action`
5. **Flotte de Véhicules Autonomes & Émissions** : `vehicle_type`, `energy_type`, `emission_factor`, `autonomous_vehicle`, `vehicle_position`, `vehicle_trip`

### Diagramme Entité-Association complet (`smartcity` — 29 tables)

> Les identifiants SQL sont en **anglais** (source de vérité) ; les étiquettes des relations incluent la glose métier **française**.

```mermaid
erDiagram
    district {
        smallint district_id PK "Arrondissement"
        varchar code UK
        varchar name UK
        bool is_metro_extension
        numeric area_km2
        int estimated_population
        float center_lat
        float center_lon
        jsonb boundary_geojson
    }
    urban_station {
        int station_id PK "Station urbaine"
        varchar code UK
        varchar name
        smallint district_id FK
        float latitude
        float longitude
    }
    sensor_type {
        smallint sensor_type_id PK "Type de capteur"
        varchar code UK
        varchar label UK
        text description
    }
    metric_type {
        smallint metric_type_id PK "Type de metrique"
        smallint sensor_type_id FK
        varchar code UK
        varchar label
        varchar unit
        float min_valid_value
        float max_valid_value
        float warn_threshold
        float crit_threshold
    }
    owner {
        uuid owner_id PK "Proprietaire"
        varchar owner_type
        varchar name UK
        text address
        varchar phone
        varchar email UK
    }
    sensor {
        uuid sensor_id PK "Capteur IoT"
        smallint sensor_type_id FK
        uuid owner_id FK
        smallint district_id FK
        float latitude
        float longitude
        timestamptz installed_at
        timestamptz retired_at
    }
    sensor_status_history {
        bigint history_id PK "Historique statut"
        uuid sensor_id FK
        varchar status
        timestamptz started_at
        timestamptz ended_at
        text reason
    }
    sensor_reading {
        timestamptz ts PK "Mesure temporelle"
        uuid sensor_id PK,FK
        smallint metric_type_id PK,FK
        float value
        varchar data_quality
        bigint etl_run_id FK
    }
    specialty {
        smallint specialty_id PK "Specialite"
        varchar code UK
        varchar label UK
    }
    certification_body {
        smallint body_id PK "Organisme certif."
        varchar name UK
        smallint specialty_id FK
        varchar country
    }
    technician {
        uuid technician_id PK "Technicien"
        varchar badge_number UK
        varchar last_name
        varchar first_name
        varchar email UK
        varchar phone
        bool is_active
    }
    technician_certification {
        uuid certification_id PK "Certification"
        uuid technician_id FK
        smallint body_id FK
        varchar certificate_number UK
        date issued_at
        date expires_at
    }
    maintenance_cost_ref {
        int cost_ref_id PK "Ref. cout curatif"
        smallint sensor_type_id FK
        smallint valid_year
        numeric avg_curative_cost_tnd
        numeric failure_co2_emission_kg
        varchar source
    }
    ai_model {
        smallint ai_model_id PK "Modele IA"
        varchar name
        varchar version
        varchar task_type
        timestamptz deployed_at
        bool is_active
    }
    intervention {
        uuid intervention_id PK "Intervention"
        uuid sensor_id FK
        int cost_ref_id FK
        varchar nature
        timestamptz started_at
        timestamptz ended_at
        numeric cost_tnd
        numeric co2_impact_kg
        varchar status
        text description
    }
    intervention_technician {
        uuid intervention_id PK,FK "Affectation tech."
        uuid technician_id PK,FK
        varchar role
        timestamptz assigned_at
        text comment
    }
    ai_validation {
        uuid ai_validation_id PK "Validation IA"
        uuid intervention_id FK
        smallint ai_model_id FK
        timestamptz evaluated_at
        varchar verdict
        numeric confidence_score
        text explanation
    }
    citizen {
        uuid citizen_id PK "Citoyen (PII isolee)"
        varchar analytic_pseudonym UK
        varchar last_name
        varchar first_name
        text address
        smallint district_id FK
        varchar phone
        varchar email UK
        bool data_consent
        timestamptz consented_at
        timestamptz registered_at
    }
    mobility_type {
        smallint mobility_type_id PK "Type mobilite"
        varchar code UK
        varchar label UK
        bool is_low_carbon
    }
    citizen_mobility_preference {
        uuid citizen_id PK,FK "Pref. mobilite"
        smallint mobility_type_id PK,FK
        smallint priority
        smallint weekly_frequency
    }
    consultation {
        uuid consultation_id PK "Consultation"
        varchar title
        varchar theme
        smallint district_id FK
        timestamptz opens_at
        timestamptz closes_at
        int engagement_points
        numeric estimated_co2_impact_kg
    }
    consultation_participation {
        uuid participation_id PK "Participation"
        uuid citizen_id FK
        uuid consultation_id FK
        timestamptz participated_at
        varchar channel
        text summary_opinion
    }
    citizen_eco_action {
        uuid action_id PK "Action eco-citoyenne"
        uuid citizen_id FK
        varchar action_type
        timestamptz performed_at
        numeric co2_saved_kg
        int awarded_points
        varchar validation_source
    }
    vehicle_type {
        smallint vehicle_type_id PK "Type vehicule"
        varchar code UK
        varchar label UK
        smallint passenger_capacity
    }
    energy_type {
        smallint energy_type_id PK "Type energie"
        varchar code UK
        varchar label UK
        bool is_renewable
    }
    emission_factor {
        int factor_id PK "Facteur emission"
        smallint energy_type_id FK
        smallint valid_year
        numeric g_co2_per_km
        varchar source
    }
    autonomous_vehicle {
        uuid vehicle_id PK "Vehicule autonome"
        varchar license_plate UK
        smallint vehicle_type_id FK
        smallint energy_type_id FK
        varchar status
        date commissioned_at
        numeric range_km
    }
    vehicle_position {
        timestamptz ts PK "Position GPS"
        uuid vehicle_id PK,FK
        float latitude
        float longitude
        numeric speed_kmh
        numeric heading_deg
        numeric energy_level_pct
        smallint passenger_count
    }
    vehicle_trip {
        uuid trip_id PK "Trajet autonome"
        uuid vehicle_id FK
        int origin_station_id FK
        int destination_station_id FK
        timestamptz departed_at
        timestamptz arrived_at
        numeric distance_km
        numeric energy_consumed_kwh
        smallint total_passengers
        int vehicle_factor_id FK
        int baseline_factor_id FK
    }

    district ||--o{ urban_station : "contient"
    district ||--o{ sensor : "localise"
    district ||--o{ citizen : "abrite_residence"
    district ||--o{ consultation : "cible_optionnel"

    sensor_type ||--o{ sensor : "categorise"
    sensor_type ||--o{ metric_type : "definit"
    sensor_type ||--o{ maintenance_cost_ref : "tarife_par_an"
    owner ||--o{ sensor : "possede"
    sensor ||--|{ sensor_status_history : "trace_statuts"
    sensor ||--o{ sensor_reading : "emet"
    metric_type ||--o{ sensor_reading : "qualifie"

    sensor ||--o{ intervention : "subit"
    maintenance_cost_ref ||--o{ intervention : "reference_cout"
    intervention ||--|{ intervention_technician : "mobilise_min_2"
    technician ||--o{ intervention_technician : "participe"
    technician ||--o{ technician_certification : "detient"
    certification_body ||--o{ technician_certification : "delivre"
    specialty ||--o{ certification_body : "couverte_par"
    intervention ||--o{ ai_validation : "evaluee_par"
    ai_model ||--o{ ai_validation : "execute"

    citizen ||--o{ citizen_mobility_preference : "prefere"
    mobility_type ||--o{ citizen_mobility_preference : "concerne"
    citizen ||--o{ consultation_participation : "participe"
    consultation ||--o{ consultation_participation : "recueille"
    citizen ||--o{ citizen_eco_action : "realise"

    vehicle_type ||--o{ autonomous_vehicle : "typifie"
    energy_type ||--o{ autonomous_vehicle : "alimente"
    energy_type ||--o{ emission_factor : "mesure_par_an"
    autonomous_vehicle ||--o{ vehicle_position : "emet_gps"
    autonomous_vehicle ||--o{ vehicle_trip : "effectue"
    urban_station ||--o{ vehicle_trip : "origine"
    urban_station ||--o{ vehicle_trip : "destination"
    emission_factor ||--o{ vehicle_trip : "facteur_vehicule"
    emission_factor ||--o{ vehicle_trip : "facteur_reference"
```

---

## 3. A.2 — Cardinalités et Contraintes d'Intégrité

### 3.1 Tableau exhaustif des associations (Notation Merise `(min, max)` et Crow's Foot)

| # | Entité source | Rôle / Association | Entité cible | Cardinalité source → cible | Cardinalité cible → source | Justification métier |
| :---: | --- | --- | --- | :---: | :---: | --- |
| 1 | `district` | contient | `urban_station` | `(0, N)` | `(1, 1)` | Un arrondissement regroupe zéro à plusieurs stations urbaines ; toute station appartient à un unique arrondissement. |
| 2 | `district` | localise | `sensor` | `(0, N)` | `(1, 1)` | Un arrondissement accueille zéro à plusieurs capteurs (supporte un nouvel arrondissement sans capteur) ; chaque capteur est ancré dans un seul arrondissement. |
| 3 | `district` | abrite (résidence) | `citizen` | `(0, N)` | `(1, 1)` | Un citoyen réside dans un unique arrondissement de rattachement municipal (utile aux agrégations I6). |
| 4 | `district` | cible (optionnel) | `consultation` | `(0, N)` | `(0, 1)` | Une consultation peut être **à l'échelle de toute la ville** (`district_id IS NULL`) ou ciblée sur un arrondissement précis. |
| 5 | `sensor_type` | catégorise | `sensor` | `(0, N)` | `(1, 1)` | Un type (ex. `air_quality`) classe zéro à plusieurs capteurs ; chaque capteur relève d'un unique type. |
| 6 | `sensor_type` | définit | `metric_type` | `(0, N)` | `(1, 1)` | Chaque type de capteur possède son catalogue de métriques autorisées (ex. `pm25`, `pm10` pour `air_quality`) ; une métrique appartient à un type unique. |
| 7 | `sensor_type` | tarife | `maintenance_cost_ref` | `(0, N)` | `(1, 1)` | Un coût curatif de référence annuel est défini pour chaque couple `(sensor_type_id, valid_year)`. |
| 8 | `owner` | possède | `sensor` | `(0, N)` | `(1, 1)` | La municipalité ou un partenaire privé peut posséder plusieurs capteurs ; chaque capteur a un propriétaire unique. |
| 9 | `sensor` | trace | `sensor_status_history` | **`(1, N)`** | `(1, 1)` | **Obligation métier (trigger différé)** : tout capteur créé doit disposer d'au moins une ligne initiale de statut. |
| 10 | `sensor` | émet | `sensor_reading` | `(0, N)` | `(1, 1)` | Un capteur nouvellement installé n'a peut-être pas encore émis ; chaque mesure provient d'un capteur unique. |
| 11 | `metric_type` | qualifie | `sensor_reading` | `(0, N)` | `(1, 1)` | Chaque mesure porte sur exactement une métrique (cohérence avec `sensor.sensor_type_id` vérifiée par trigger). |
| 12 | `ops.etl_run` | charge (optionnel) | `sensor_reading` | `(0, N)` | `(0, 1)` | Traçabilité de lignage (*data lineage*) reliant chaque mesure au lot ETL l'ayant insérée (`NULL` autorisé pour tests manuels/seeds directs). |
| 13 | `sensor` | subit | `intervention` | `(0, N)` | `(1, 1)` | Un capteur peut subir zéro à plusieurs interventions au cours de son cycle de vie. |
| 14 | `maintenance_cost_ref` | référence | `intervention` | `(0, N)` | `(1, 1)` | Chaque intervention pointe vers la référence curative annuelle correspondant au type de capteur et à l'année (en `Africa/Tunis`). |
| 15 | `intervention` | mobilise | `intervention_technician` | **`(2, N)`** | `(1, 1)` | **Exigence PDF §2** : toute intervention non annulée mobilise **au moins 2 techniciens distincts** (`≥ 1 performer` et `≥ 1 validator`), garanti par PK composite + trigger `DEFERRABLE`. |
| 16 | `technician` | participe | `intervention_technician` | `(0, N)` | `(1, 1)` | Un technicien peut intervenir sur plusieurs opérations (ou aucune s'il vient d'être embauché). |
| 17 | `specialty` | couverte par | `certification_body` | `(0, N)` | `(1, 1)` | **Règle BCNF (A.8)** : une spécialité peut être accréditée par plusieurs organismes, mais chaque organisme n'accrédite qu'**une seule** spécialité. |
| 18 | `certification_body` | délivre | `technician_certification` | `(0, N)` | `(1, 1)` | Un organisme délivre zéro à plusieurs certificats ; chaque certificat émane d'un unique organisme. |
| 19 | `technician` | détient | `technician_certification` | `(0, N)` | `(1, 1)` | Un technicien peut détenir plusieurs certifications (historique de renouvellements inclus). |
| 20 | `intervention` | évaluée par | `ai_validation` | `(0, N)` | `(1, 1)` | Une intervention peut être évaluée par zéro à plusieurs passages de modèles IA (ex. comparaison v1 vs v2). |
| 21 | `ai_model` | exécute | `ai_validation` | `(0, N)` | `(1, 1)` | Un modèle IA produit zéro à plusieurs verdicts horodatés. |
| 22 | `citizen` | préfère | `citizen_mobility_preference` | `(0, N)` | `(1, 1)` | Un citoyen déclare zéro à plusieurs modes de mobilité préférés avec priorité et fréquence. |
| 23 | `mobility_type` | concerne | `citizen_mobility_preference` | `(0, N)` | `(1, 1)` | Un mode de mobilité est référencé par zéro à plusieurs profils citoyens. |
| 24 | `citizen` | participe | `consultation_participation` | `(0, N)` | `(1, 1)` | Un citoyen participe à zéro à plusieurs consultations. |
| 25 | `consultation` | recueille | `consultation_participation` | `(0, N)` | `(1, 1)` | Une consultation recueille zéro à plusieurs participations (unicité `(citizen_id, consultation_id)`). |
| 26 | `citizen` | réalise | `citizen_eco_action` | `(0, N)` | `(1, 1)` | Un citoyen peut réaliser zéro à plusieurs actions écologiques valorisées en CO₂ économisé et points. |
| 27 | `vehicle_type` | typifie | `autonomous_vehicle` | `(0, N)` | `(1, 1)` | Chaque véhicule autonome relève d'un type unique (navette, bus, utilitaire, etc.). |
| 28 | `energy_type` | alimente | `autonomous_vehicle` | `(0, N)` | `(1, 1)` | Chaque véhicule utilise une énergie principale unique. |
| 29 | `energy_type` | mesure | `emission_factor` | `(0, N)` | `(1, 1)` | Un facteur d'émission annuel (`g_co2_per_km`) est versionné par couple `(energy_type_id, valid_year)`. |
| 30 | `autonomous_vehicle` | émet GPS | `vehicle_position` | `(0, N)` | `(1, 1)` | Un véhicule émet une série temporelle de coordonnées GPS et télémétries de bord. |
| 31 | `autonomous_vehicle` | effectue | `vehicle_trip` | `(0, N)` | `(1, 1)` | Un véhicule réalise zéro à plusieurs trajets entre stations urbaines. |
| 32 | `urban_station` | origine de | `vehicle_trip` | `(0, N)` | `(1, 1)` | Station de départ normalisée (`origin_station_id`). |
| 33 | `urban_station` | destination de | `vehicle_trip` | `(0, N)` | `(1, 1)` | Station d'arrivée normalisée (`destination_station_id`). |
| 34 | `emission_factor` | facteur véhicule | `vehicle_trip` | `(0, N)` | `(1, 1)` | Facteur d'émission de l'énergie du véhicule à l'année du trajet (`vehicle_factor_id`). |
| 35 | `emission_factor` | facteur référence | `vehicle_trip` | `(0, N)` | `(1, 1)` | Facteur contrefactuel `'thermal_reference'` à l'année du trajet (`baseline_factor_id`). |
| 36 | `ops.etl_run` | génère | `ops.etl_reject` | `(0, N)` | `(1, 1)` | Un lot ETL consigne zéro à plusieurs lignes rejetées en quarantaine. |
| 37 | `ops.etl_run` | déclenche (opt.) | `ops.periodic_report` | `(0, N)` | `(0, 1)` | Un rapport périodique peut être rattaché au lot ETL ayant alimenté sa période. |

### 3.2 Contraintes d'intégrité au-delà des cardinalités (Triggers, `CHECK`, `EXCLUDE`)

Les cardinalités graphiques ne suffisent pas à exprimer les invariants temporels, inter-lignes et inter-tables exigés par l'énoncé. Le modèle déploie **10 triggers métiers personnalisés** (plus 3 triggers internes TimescaleDB : 2 `ts_insert_blocker` et 1 `ts_cagg_invalidation_trigger`), **1 contrainte `EXCLUDE USING gist`** et l'ensemble des contraintes `CHECK` vérifiées directement via `pg_trigger` et `pg_constraint` :

| Invariant métier | Mécanisme PostgreSQL (nom exact) | Moment d'évaluation |
| --- | --- | --- |
| **≥ 2 techniciens distincts par intervention** (≥ 1 `performer`, ≥ 1 `validator`) | PK `(intervention_id, technician_id)` + `trg_check_intervention_technicians_i` & `trg_check_intervention_technicians_it` (`DEFERRABLE INITIALLY DEFERRED`, hors `status = 'cancelled'`) | Fin de transaction (`COMMIT`) |
| **Certification valide le jour de l'intervention** | `trg_check_technician_certification` (affectation) et `trg_check_intervention_date_certs` (mise à jour `started_at`) vérifiant `issued_at <= d AND expires_at >= d` (`Africa/Tunis`) | Par ligne (`BEFORE`) |
| **Intervalles de statut capteur disjoints** + 1 seul statut ouvert | `excl_sensor_status_no_overlap` (`EXCLUDE USING gist (sensor_id WITH =, tstzrange(started_at, COALESCE(ended_at, 'infinity'::timestamptz), '[)') WITH &&)`) + index unique partiel `uq_sensor_status_open` (`WHERE ended_at IS NULL`) | Immédiat (GiST / B-Tree) |
| **Statut initial obligatoire à la création d'un capteur** | `trg_check_sensor_initial_status_s` & `trg_check_sensor_initial_status_h` (`DEFERRABLE INITIALLY DEFERRED`) vérifiant ≥ 1 ligne dans `sensor_status_history` | Fin de transaction (`COMMIT`) |
| **Compatibilité métrique ↔ type de capteur** (sans casser BCNF) | `trg_check_sensor_reading_metric_compat` vérifiant `sensor.sensor_type_id = metric_type.sensor_type_id` | Par ligne (`BEFORE`) |
| **Participation incluse dans la fenêtre de consultation** | `trg_check_participation_window` vérifiant `participated_at` dans `[opens_at, closes_at]` | Par ligne (`BEFORE`) |
| **Cohérence référentiel coût maintenance** | `trg_check_intervention_cost_ref` vérifiant `cost_ref.sensor_type_id = sensor.sensor_type_id` et `valid_year = EXTRACT(YEAR FROM started_at AT TIME ZONE 'Africa/Tunis')` | Par ligne (`BEFORE`) |
| **Cohérence facteurs d'émission du trajet** | `trg_check_trip_emission_factors` vérifiant `vehicle_factor_id` ↔ `(vehicle.energy_type_id, année départ)` et `baseline_factor_id` ↔ `('thermal_reference', année départ)` | Par ligne (`BEFORE`) |
| **Consentement Loi 2004-63 cohérent** | `chk_citizen_consent_timestamp` (`(data_consent = TRUE AND consented_at IS NOT NULL) OR (data_consent = FALSE AND consented_at IS NULL)`) | Immédiat |
| **Réconciliation exacte des lots ETL** | `chk_etl_run_row_reconciliation` (`status IN ('running','failed') OR rows_read = rows_loaded + rows_rejected + rows_duplicated`) | Immédiat |
| **Cohérence chronologique, numérique et bornes GPS** | `CHECK` (`ended_at > started_at`, `arrived_at > departed_at`, `expires_at > issued_at`, `closes_at > opens_at`, `retired_at > installed_at`, `origin_station_id <> destination_station_id`, exclusion `NaN`/`±Infinity` sur `sensor_reading.value`, bbox Sousse `lat ∈ [35.6, 36.1]`, `lon ∈ [10.4, 10.8]`) | Immédiat |

---

## 4. A.3 — Modèle Relationnel Normalisé (32 tables)

**Conventions de notation** : les attributs de **clé primaire (PK)** sont en **<u>gras souligné</u>**, les **clés étrangères (FK)** sont préfixées de `#` (une colonne à la fois PK et FK combine les deux marques), et les **clés candidates uniques (UK)** sont indiquées entre accolades `[UK]`.

### 4.1 Schéma métier `smartcity` (29 tables)

1. `district`(**<u>district\_id</u>**, code `[UK1]`, name `[UK2]`, is\_metro\_extension, area\_km2, estimated\_population, center\_lat, center\_lon, boundary\_geojson)
2. `urban_station`(**<u>station\_id</u>**, code `[UK]`, name, #district\_id, latitude, longitude)
3. `sensor_type`(**<u>sensor\_type\_id</u>**, code `[UK1]`, label `[UK2]`, description)
4. `metric_type`(**<u>metric\_type\_id</u>**, #sensor\_type\_id, code `[UK]`, label, unit, min\_valid\_value, max\_valid\_value, warn\_threshold, crit\_threshold)
5. `owner`(**<u>owner\_id</u>**, owner\_type, name `[UK1]`, address, phone, email `[UK2*]`) *(note : `email` nullable ; unicité appliquée aux valeurs non nulles)*
6. `sensor`(**<u>sensor\_id</u>**, #sensor\_type\_id, #owner\_id, #district\_id, latitude, longitude, installed\_at, retired\_at)
7. `sensor_status_history`(**<u>history\_id</u>**, #sensor\_id, status, started\_at, ended\_at, reason)
8. `sensor_reading`(**<u>ts</u>**, **<u>#sensor\_id</u>**, **<u>#metric\_type\_id</u>**, value, data\_quality, #etl\_run\_id) *(hypertable TimescaleDB, `chunk = 7 jours`)*
9. `specialty`(**<u>specialty\_id</u>**, code `[UK1]`, label `[UK2]`)
10. `certification_body`(**<u>body\_id</u>**, name `[UK]`, #specialty\_id, country)
11. `technician`(**<u>technician\_id</u>**, badge\_number `[UK1]`, last\_name, first\_name, email `[UK2]`, phone, is\_active)
12. `technician_certification`(**<u>certification\_id</u>**, #technician\_id, #body\_id, certificate\_number `[UK]`, issued\_at, expires\_at)
13. `maintenance_cost_ref`(**<u>cost\_ref\_id</u>**, #sensor\_type\_id `[UK]`, valid\_year `[UK]`, avg\_curative\_cost\_tnd, failure\_co2\_emission\_kg, source)
14. `ai_model`(**<u>ai\_model\_id</u>**, name `[UK]`, version `[UK]`, task\_type, deployed\_at, is\_active)
15. `intervention`(**<u>intervention\_id</u>**, #sensor\_id, #cost\_ref\_id, nature, started\_at, ended\_at, cost\_tnd, co2\_impact\_kg, status, description)
16. `intervention_technician`(**<u>#intervention\_id</u>**, **<u>#technician\_id</u>**, role, assigned\_at, comment)
17. `ai_validation`(**<u>ai\_validation\_id</u>**, #intervention\_id `[UK]`, #ai\_model\_id `[UK]`, evaluated\_at `[UK]`, verdict, confidence\_score, explanation)
18. `citizen`(**<u>citizen\_id</u>**, analytic\_pseudonym `[UK1]`, last\_name, first\_name, address, #district\_id, phone, email `[UK2]`, data\_consent, consented\_at, registered\_at)
19. `mobility_type`(**<u>mobility\_type\_id</u>**, code `[UK1]`, label `[UK2]`, is\_low\_carbon)
20. `citizen_mobility_preference`(**<u>#citizen\_id</u>**, **<u>#mobility\_type\_id</u>**, priority, weekly\_frequency)
21. `consultation`(**<u>consultation\_id</u>**, title `[UK]`, theme, #district\_id, opens\_at `[UK]`, closes\_at, engagement\_points, estimated\_co2\_impact\_kg)
22. `consultation_participation`(**<u>participation\_id</u>**, #citizen\_id `[UK]`, #consultation\_id `[UK]`, participated\_at, channel, summary\_opinion)
23. `citizen_eco_action`(**<u>action\_id</u>**, #citizen\_id, action\_type, performed\_at, co2\_saved\_kg, awarded\_points, validation\_source)
24. `vehicle_type`(**<u>vehicle\_type\_id</u>**, code `[UK1]`, label `[UK2]`, passenger\_capacity)
25. `energy_type`(**<u>energy\_type\_id</u>**, code `[UK1]`, label `[UK2]`, is\_renewable)
26. `emission_factor`(**<u>factor\_id</u>**, #energy\_type\_id `[UK]`, valid\_year `[UK]`, g\_co2\_per\_km, source)
27. `autonomous_vehicle`(**<u>vehicle\_id</u>**, license\_plate `[UK]`, #vehicle\_type\_id, #energy\_type\_id, status, commissioned\_at, range\_km)
28. `vehicle_position`(**<u>ts</u>**, **<u>#vehicle\_id</u>**, latitude, longitude, speed\_kmh, heading\_deg, energy\_level\_pct, passenger\_count) *(hypertable TimescaleDB, `chunk = 1 jour`)*
29. `vehicle_trip`(**<u>trip\_id</u>**, #vehicle\_id, #origin\_station\_id, #destination\_station\_id, departed\_at, arrived\_at, distance\_km, energy\_consumed\_kwh, total\_passengers, #vehicle\_factor\_id, #baseline\_factor\_id)

### 4.2 Schéma d'exploitation ETL et reporting `ops` (3 tables)

30. `ops.etl_run`(**<u>etl\_run\_id</u>**, pipeline\_name, started\_at, finished\_at, status, rows\_read, rows\_loaded, rows\_rejected, rows\_duplicated, source\_checksum, error\_message, source\_kind, source\_url, source\_note) *(migration additive `sql/07_data_provenance.sql`)*
31. `ops.etl_reject`(**<u>reject\_id</u>**, #etl\_run\_id, source\_file, line\_number, rule\_code, error\_detail, raw\_payload, created\_at)
32. `ops.periodic_report`(**<u>report\_id</u>**, report\_type, period\_start, period\_end, generated\_at, artifact\_path, summary\_json, #etl\_run\_id)

> **Vérification sur base live** : l'ensemble des contraintes `[UK]` ci-dessus correspond exactement aux **29 contraintes `UNIQUE`** retournées par `pg_constraint` (voir [dictionnaire_donnees.md](dictionnaire_donnees.md)).

---

## 5. A.4 — Analyse des Redondances et Pièges de Normalisation

Neuf pièges majeurs de redondance et de dénormalisation présents implicitement ou explicitement dans `__PM 26-27_.pdf` ont été identifiés et éliminés de manière systématique :

| # | Redondance / Piège issu du PDF | Type d'anomalie | Mécanisme d'élimination retenu | Compromis / Remarque |
| :---: | --- | --- | --- | --- |
| **1** | **Propriétaire embarqué dans `sensor`** (`owner_name`, `address`, `phone`, `email`) | **3FN** (DF transitive `sensor_id → owner_id → coordonnees`) : duplique l'adresse de la municipalité sur des dizaines de capteurs. | Extraction de la table `owner` (`owner_type IN ('municipality', 'private')`) ; seul `#owner_id` (et `installed_at`) reste dans `sensor`. | Zéro anomalie de mise à jour lors d'un changement de téléphone ou d'email partenaire. |
| **2** | **Attribut dérivé `duration`** aux côtés de `(started_at, ended_at)` ou `(departed_at, arrived_at)` | Redondance de calcul : risque de désynchronisation entre la durée stockée et l'écart réel des bornes. | Suppression de la colonne physique dans `intervention` et `vehicle_trip` ; calcul dynamique en SQL dans `v_intervention_enriched` (`duration_minutes`) et `v_vehicle_trip_enriched` (`duration_sec`). | Coût CPU négligeable à la lecture ; cohérence garantie par construction. |
| **3** | **Score écologique mutable `engagement_score`** stocké sur `citizen` | Redondance dérivée : devient obsolète à chaque nouvelle participation ou action éco-citoyenne. | Suppression de la colonne sur `citizen` ; agrégation transparente et pondérée dans `v_citizen_engagement_score`. | Formule auditable et versionnable sans campagne de recalcul massif (`UPDATE`). |
| **4** | **Économie carbone figée `co2_saved_kg`** dans `vehicle_trip` | Redondance dérivée non auditable : impossible de vérifier quelle hypothèse de référence a servi au calcul. | Référence à deux facteurs versionnés (`#vehicle_factor_id`, `#baseline_factor_id` vers `emission_factor`) ; calcul dans `v_vehicle_trip_enriched` : `distance_km * (baseline - vehicle) / 1000`. | Préserve la reproductibilité historique lors de la mise à jour des facteurs 2027+. |
| **5** | **Statut courant `current_status`** dupliqué dans `sensor` | Redondance d'état : risque de contradiction avec la ligne ouverte (`ended_at IS NULL`) de `sensor_status_history`. | Source de vérité unique dans `sensor_status_history` + index partiel `WHERE ended_at IS NULL` + vue `v_sensor_current_status`. | Garantit la cohérence absolue entre l'état instantané et le calcul SLA Q2. |
| **6** | **Données de station / arrondissement dupliquées** dans `vehicle_trip` | **3FN** (DF transitive `station_id → district_id, name, lat, lon`) si on stocke à la fois `station_id` et les attributs géographiques. | Normalisation de `urban_station` ; `vehicle_trip` ne stocke que `#origin_station_id` et `#destination_station_id`. | Permet la renommage ou le recalage GPS d'une station en une seule ligne. |
| **7** | **Attributs multivalués** (`mobility_preferences`, `participations`, `technicians`, `trips`) | **1FN** : stocker des listes CSV ou tableaux JSON dans les tables parentes interdit les FK et dégrade les jointures. | Décomposition atomique en tables dédiées : `citizen_mobility_preference`, `consultation_participation`, `intervention_technician`, `vehicle_trip`. | Indexation relationnelle complète et contraintes référentielles natives. |
| **8** | **Clé étrangère composite avec `sensor_type_id` dans `sensor_reading`** | **2FN / 3FN / BCNF** : ajouter `sensor_type_id` à `sensor_reading` crée la DF `sensor_id → sensor_type_id` (partie stricte de la PK `(ts, sensor_id, metric_type_id)`). | **Suppression** de `sensor_type_id` dans `sensor_reading` ; compatibilité garantie par ETL + trigger `BEFORE INSERT OR UPDATE`. | **Arbitrage explicite** : BCNF stricte et réduction de volume (2 octets × 260k+ lignes) contre un léger surcoût à l'insertion (analysé en A.8). |
| **9** | **Relation ternaire naïve `certificate(technician_id, specialty_id, body_id)`** | **3FN mais NON-BCNF** : chaque organisme n'accréditant qu'une spécialité, `body_id → specialty_id` provoque des anomalies d'insertion/suppression/mise à jour. | Décomposition en `certification_body(body_id, name, specialty_id, country)` + `technician_certification(...)`. | Preuve mathématique complète (clôtures, jointure sans perte, préservation des DF) en section 9 (A.8). |

---

## 6. A.5 — Dépendances Fonctionnelles (Couverture Minimale $F_{min}$)

Rappel méthodologique : une **couverture minimale (canonique)** $F_{min}$ vérifie trois propriétés :
1. Chaque DF a un **attribut unique à droite** ($X \to A$) ;
2. Aucun **attribut superflu à gauche** ($X$ est irréductible) ;
3. Aucune **DF redondante** (retirer une DF modifie la fermeture $F^+$).

Pour plus de lisibilité, nous regroupons par notation factorisée `X → {A, B}` les DF élémentaires `X → A` et `X → B` partageant exactement le même déterminant minimal $X$, et signalons toute **équivalence de clé candidate** ($K_1 \leftrightarrow K_2$) évitant la redondance transitive. Les attributs de `F_min` respectent strictement les noms SQL déployés.

### 6.1 Contexte Géographique

- **`district`** :
  - `district_id → {code, name, is_metro_extension, area_km2, estimated_population, center_lat, center_lon, boundary_geojson}`
  - `code → district_id` ; `name → district_id` *(aucune DF entre attributs descriptifs ; les équivalences minimales rendent toute fermeture $K^+$ complète)*
- **`urban_station`** :
  - `station_id → {code, name, district_id, latitude, longitude}`
  - `code → station_id`

### 6.2 Contexte Capteurs & Séries Temporelles IoT

- **`sensor_type`** :
  - `sensor_type_id → {code, label, description}`
  - `code → sensor_type_id` ; `label → sensor_type_id`
- **`metric_type`** :
  - `metric_type_id → {sensor_type_id, code, label, unit, min_valid_value, max_valid_value, warn_threshold, crit_threshold}`
  - `code → metric_type_id`
- **`owner`** :
  - `owner_id → {owner_type, name, address, phone, email}`
  - `name → owner_id` *(contrainte d'unicité partielle supplémentaire sur `email` lorsqu'il est non nul)*
- **`sensor`** :
  - `sensor_id → {sensor_type_id, owner_id, district_id, latitude, longitude, installed_at, retired_at}`
- **`sensor_status_history`** :
  - `history_id → {sensor_id, status, started_at, ended_at, reason}`
  - *(Contrainte temporelle supplémentaire : `(sensor_id, started_at) → {history_id, status, ended_at, reason}` car les intervalles sont disjoints par GiST — pas de deux lignes ayant le même `started_at` pour un capteur).*
- **`sensor_reading`** :
  - `{ts, sensor_id, metric_type_id} → {value, data_quality, etl_run_id}`
  - *(Aucun déterminant partiel : ni `sensor_id`, ni `metric_type_id`, ni `ts` seul ne détermine `value` ou `data_quality`.)*

### 6.3 Contexte Maintenance, Certifications & Validation IA

- **`specialty`** :
  - `specialty_id → {code, label}`
  - `code → specialty_id` ; `label → specialty_id`
- **`certification_body`** :
  - `body_id → {name, specialty_id, country}`
  - `name → body_id` *(chaque organisme couvre exactement une spécialité)*
- **`technician`** :
  - `technician_id → {badge_number, last_name, first_name, email, phone, is_active}`
  - `badge_number → technician_id` ; `email → technician_id`
- **`technician_certification`** :
  - `certification_id → {technician_id, body_id, certificate_number, issued_at, expires_at}`
  - `certificate_number → certification_id`
- **`maintenance_cost_ref`** :
  - `cost_ref_id → {sensor_type_id, valid_year, avg_curative_cost_tnd, failure_co2_emission_kg, source}`
  - `{sensor_type_id, valid_year} → cost_ref_id`
- **`ai_model`** :
  - `ai_model_id → {name, version, task_type, deployed_at, is_active}`
  - `{name, version} → ai_model_id`
- **`intervention`** :
  - `intervention_id → {sensor_id, cost_ref_id, nature, started_at, ended_at, cost_tnd, co2_impact_kg, status, description}`
  - *(Note : `cost_ref_id` ne détermine aucun autre attribut local de `intervention`, `sensor_type_id` n'y étant pas stocké.)*
- **`intervention_technician`** :
  - `{intervention_id, technician_id} → {role, assigned_at, comment}`
- **`ai_validation`** :
  - `ai_validation_id → {intervention_id, ai_model_id, evaluated_at, verdict, confidence_score, explanation}`
  - `{intervention_id, ai_model_id, evaluated_at} → ai_validation_id`

### 6.4 Contexte Citoyens Engagés & Consultations

- **`citizen`** :
  - `citizen_id → {analytic_pseudonym, last_name, first_name, address, district_id, phone, email, data_consent, consented_at, registered_at}`
  - `analytic_pseudonym → citizen_id` ; `email → citizen_id`
- **`mobility_type`** :
  - `mobility_type_id → {code, label, is_low_carbon}`
  - `code → mobility_type_id` ; `label → mobility_type_id`
- **`citizen_mobility_preference`** :
  - `{citizen_id, mobility_type_id} → {priority, weekly_frequency}`
- **`consultation`** :
  - `consultation_id → {title, theme, district_id, opens_at, closes_at, engagement_points, estimated_co2_impact_kg}`
  - `{title, opens_at} → consultation_id`
- **`consultation_participation`** :
  - `participation_id → {citizen_id, consultation_id, participated_at, channel, summary_opinion}`
  - `{citizen_id, consultation_id} → participation_id`
- **`citizen_eco_action`** :
  - `action_id → {citizen_id, action_type, performed_at, co2_saved_kg, awarded_points, validation_source}`

### 6.5 Contexte Véhicules Autonomes & Émissions

- **`vehicle_type`** :
  - `vehicle_type_id → {code, label, passenger_capacity}`
  - `code → vehicle_type_id` ; `label → vehicle_type_id`
- **`energy_type`** :
  - `energy_type_id → {code, label, is_renewable}`
  - `code → energy_type_id` ; `label → energy_type_id`
- **`emission_factor`** :
  - `factor_id → {energy_type_id, valid_year, g_co2_per_km, source}`
  - `{energy_type_id, valid_year} → factor_id`
- **`autonomous_vehicle`** :
  - `vehicle_id → {license_plate, vehicle_type_id, energy_type_id, status, commissioned_at, range_km}`
  - `license_plate → vehicle_id`
- **`vehicle_position`** :
  - `{ts, vehicle_id} → {latitude, longitude, speed_kmh, heading_deg, energy_level_pct, passenger_count}`
- **`vehicle_trip`** :
  - `trip_id → {vehicle_id, origin_station_id, destination_station_id, departed_at, arrived_at, distance_km, energy_consumed_kwh, total_passengers, vehicle_factor_id, baseline_factor_id}`

### 6.6 Schéma d'exploitation `ops`

- **`ops.etl_run`** :
  - `etl_run_id → {pipeline_name, started_at, finished_at, status, rows_read, rows_loaded, rows_rejected, rows_duplicated, source_checksum, error_message, source_kind, source_url, source_note}`
- **`ops.etl_reject`** :
  - `reject_id → {etl_run_id, source_file, line_number, rule_code, error_detail, raw_payload, created_at}`
- **`ops.periodic_report`** :
  - `report_id → {report_type, period_start, period_end, generated_at, artifact_path, summary_json, etl_run_id}`

> **Contrôle de non-redondance sur $F_{min}$** : pour toute table ayant une clé artificielle $K_s$ et une clé naturelle $K_n$, on ne conserve **pas** `K_n → attribut` dans $F_{min}$ puisque `K_n → K_s` et `K_s → attribut` suffisent par transitivité à préserver l'intégralité de $F^+$. C'est exactement la définition d'une couverture canonique sans arêtes transitives redondantes.

---

## 7. A.6 — Clés, Identifiants et Politiques Référentielles

### 7.1 Arbitrage clés de substitution (*surrogate keys*) vs clés naturelles

| Famille de tables | Type de PK retenu | Justification technique & métier |
| --- | --- | --- |
| Entités exposées / distribuées (`sensor`, `owner`, `technician`, `technician_certification`, `intervention`, `ai_validation`, `citizen`, `consultation`, `consultation_participation`, `citizen_eco_action`, `autonomous_vehicle`, `vehicle_trip`) | **`UUID`** (`gen_random_uuid()`) | Exigence explicite du PDF pour les capteurs (p. 1) ; évite l'énumération séquentielle des ID (sécurité / confidentialité citoyenne), permet la génération déterministe côté ETL (idempotence) et la fusion multi-sources sans collision. |
| Tables de référence / dimensions stables (`district`, `urban_station`, `sensor_type`, `metric_type`, `specialty`, `certification_body`, `maintenance_cost_ref`, `ai_model`, `mobility_type`, `vehicle_type`, `energy_type`, `emission_factor`) | **`SMALLINT` / `INT` (`GENERATED ALWAYS AS IDENTITY`)** | Compact (2–4 octets) pour accélérer les jointures sur les centaines de milliers de lignes temporelles et les index TimescaleDB, tout en protégeant l'immutabilité des clés contre les renommages métier (`code`, `name`). |
| Tables d'événements techniques (`sensor_status_history`, `ops.*`) | **`BIGINT` (`IDENTITY`)** | Fort volume potentiel, tri chronologique efficace. |
| Séries temporelles et associations N:N (`sensor_reading`, `vehicle_position`, `intervention_technician`, `citizen_mobility_preference`) | **Clé composite naturelle** | Empêche structurellement les doublons (ex. un même technicien ne peut pas avoir deux rôles sur une même intervention ; un capteur n'émet qu'une mesure par `(metric_type_id, ts)`). Requis par TimescaleDB (`ts` inclus dans toute contrainte `PRIMARY KEY`). |

### 7.2 Inventaire des 37 clés étrangères et politiques `ON DELETE` (vérifiées via `pg_constraint`)

Répartition exacte des **37 clés étrangères** (35 dans `smartcity`, 2 dans `ops`) :

| Politique `ON DELETE` | Nb | Relations concernées | Justification |
| --- | :---: | --- | --- |
| **`RESTRICT`** | **26** | Toutes les références vers dimensions et entités historiques (`district`, `urban_station`, `sensor_type`, `metric_type`, `owner`, `sensor` depuis `sensor_reading`/`intervention`, `specialty`, `certification_body`, `technician`, `maintenance_cost_ref`, `ai_model`, `mobility_type`, `vehicle_type`, `energy_type`, `emission_factor`, `autonomous_vehicle` depuis `vehicle_trip`) | Protège l'intégrité historique et empêche les suppressions en cascade destructrices (on utilise `retired_at` ou `is_active = FALSE`). |
| **`CASCADE`** | **9** | `ops.etl_reject.etl_run_id`, `ai_validation.intervention_id`, `citizen_eco_action.citizen_id`, `citizen_mobility_preference.citizen_id`, `consultation_participation.citizen_id`, `consultation_participation.consultation_id`, `intervention_technician.intervention_id`, `sensor_status_history.sensor_id`, `vehicle_position.vehicle_id` | Entités faibles / journaux d'existence dépendante du parent (permet aussi l'effacement conforme au droit à l'oubli Loi 2004-63 sur un profil citoyen). |
| **`SET NULL`** | **2** | `ops.periodic_report.etl_run_id`, `smartcity.sensor_reading.etl_run_id` | Références optionnelles de pur lignage technique (*data lineage*) : purger un ancien `etl_run` ne détruit ni les mesures IoT ni les rapports archivés. |

*(La liste exhaustive colonne par colonne figure dans [dictionnaire_donnees.md](dictionnaire_donnees.md).)*

---

## 8. A.7 — Vérification des Formes Normales (1FN → 2FN → 3FN → BCNF)

**Rappel des critères formels** (sur chaque relation $R$ et sa couverture $F_{min}$) :
- **1FN** : tous les attributs sont atomiques (scalaires, pas de groupes répétitifs) ; *remarque sur `JSONB` : `boundary_geojson`, `raw_payload`, `summary_json` sont des valeurs documentaires opaques jamais décomposées en jointures relationnelles métiers ni soumises à des DF internes.*
- **2FN** : 1FN **et** aucun attribut non-prime ne dépend d'une partie stricte d'une clé candidate (automatiquement vraie si toutes les clés candidates sont de taille 1).
- **3FN** : 2FN **et** pour toute DF non triviale $X \to A \in F^+$, soit $X$ est une super-clé, soit $A$ est un attribut prime.
- **BCNF** : pour toute DF non triviale $X \to A \in F^+$, **$X$ est obligatoirement une super-clé** (condition strictement plus forte que 3FN).

| # | Table | Clés candidates (toutes minimales) | Fermeture représentative $X^+$ | 1FN | 2FN | 3FN | BCNF | Justification formelle |
| :---: | --- | --- | --- | :---: | :---: | :---: | :---: | --- |
| 1 | `district` | `{district_id}`, `{code}`, `{name}` | `{district_id}^+ = {code}^+ = {name}^+ = T` | Oui | Oui | Oui | **Oui** | Tout déterminant de $F_{min}$ est une clé candidate (super-clé). `boundary_geojson` traité comme géométrie scalaire opaque. |
| 2 | `urban_station` | `{station_id}`, `{code}` | `{station_id}^+ = {code}^+ = T` | Oui | Oui | Oui | **Oui** | Clés simples, déterminants = super-clés. |
| 3 | `sensor_type` | `{sensor_type_id}`, `{code}`, `{label}` | `{sensor_type_id}^+ = {code}^+ = {label}^+ = T` | Oui | Oui | Oui | **Oui** | 3 clés candidates simples, zéro DF transitive. |
| 4 | `metric_type` | `{metric_type_id}`, `{code}` | `{metric_type_id}^+ = {code}^+ = T` | Oui | Oui | Oui | **Oui** | `unit`, seuils dépendent directement de la métrique complète. |
| 5 | `owner` | `{owner_id}`, `{name}` *(+ `email` unique si non nul)* | `{owner_id}^+ = {name}^+ = T` | Oui | Oui | Oui | **Oui** | Clés candidates simples, aucune DF entre coordonnées. |
| 6 | `sensor` | `{sensor_id}` | `{sensor_id}^+ = T` | Oui | Oui | Oui | **Oui** | Attributs du propriétaire externalisés (`owner`). |
| 7 | `sensor_status_history` | `{history_id}` *(+ unicité temporelle `sensor_id, started_at`)* | `{history_id}^+ = T` | Oui | Oui | Oui | **Oui** | Aucune DF non-super-clé. |
| 8 | `sensor_reading` | `{ts, sensor_id, metric_type_id}` | `{ts, sensor_id, metric_type_id}^+ = T` | Oui | Oui | Oui | **Oui** | **Crucial** : `sensor_type_id` omis (sinon `sensor_id → sensor_type_id` violerait 2FN/3FN/BCNF). |
| 9 | `specialty` | `{specialty_id}`, `{code}`, `{label}` | `{specialty_id}^+ = {code}^+ = {label}^+ = T` | Oui | Oui | Oui | **Oui** | Déterminants tous super-clés. |
| 10 | `certification_body` | `{body_id}`, `{name}` | `{body_id}^+ = {name}^+ = T` | Oui | Oui | Oui | **Oui** | Résultat de la décomposition BCNF (section 9). |
| 11 | `technician` | `{technician_id}`, `{badge_number}`, `{email}` | `{technician_id}^+ = {badge_number}^+ = {email}^+ = T` | Oui | Oui | Oui | **Oui** | 3 clés candidates simples, zéro DF entre non-primes. |
| 12 | `technician_certification` | `{certification_id}`, `{certificate_number}` | `{certification_id}^+ = {certificate_number}^+ = T` | Oui | Oui | Oui | **Oui** | `specialty_id` absent (évite la DF transitive `body_id → specialty_id`). |
| 13 | `maintenance_cost_ref` | `{cost_ref_id}`, `{sensor_type_id, valid_year}` | `{cost_ref_id}^+ = {sensor_type_id, valid_year}^+ = T` | Oui | Oui | Oui | **Oui** | Ni `sensor_type_id` ni `valid_year` seul ne fixe le coût. |
| 14 | `ai_model` | `{ai_model_id}`, `{name, version}` | `{ai_model_id}^+ = {name, version}^+ = T` | Oui | Oui | Oui | **Oui** | `task_type` peut évoluer entre versions d'un même modèle. |
| 15 | `intervention` | `{intervention_id}` | `{intervention_id}^+ = T` | Oui | Oui | Oui | **Oui** | `duration` omise (dérivée) ; `sensor_type_id` omis (pas de transitivité via `cost_ref_id`). |
| 16 | `intervention_technician` | `{intervention_id, technician_id}` | `{intervention_id, technician_id}^+ = T` | Oui | Oui | Oui | **Oui** | `role` dépend de la paire complète (PK empêche le double rôle). |
| 17 | `ai_validation` | `{ai_validation_id}`, `{intervention_id, ai_model_id, evaluated_at}` | `{ai_validation_id}^+ = T` | Oui | Oui | Oui | **Oui** | Deux clés candidates ; un modèle peut réévaluer une intervention à des instants distincts. |
| 18 | `citizen` | `{citizen_id}`, `{analytic_pseudonym}`, `{email}` | `{citizen_id}^+ = {analytic_pseudonym}^+ = {email}^+ = T` | Oui | Oui | Oui | **Oui** | Score écologique omis (dérivé) ; préférences et participations externalisées. |
| 19 | `mobility_type` | `{mobility_type_id}`, `{code}`, `{label}` | `{mobility_type_id}^+ = {code}^+ = {label}^+ = T` | Oui | Oui | Oui | **Oui** | 3 clés candidates simples. |
| 20 | `citizen_mobility_preference` | `{citizen_id, mobility_type_id}` | `{citizen_id, mobility_type_id}^+ = T` | Oui | Oui | Oui | **Oui** | `priority` et `weekly_frequency` dépendent du couple complet. |
| 21 | `consultation` | `{consultation_id}`, `{title, opens_at}` | `{consultation_id}^+ = {title, opens_at}^+ = T` | Oui | Oui | Oui | **Oui** | Deux clés candidates minimales. |
| 22 | `consultation_participation` | `{participation_id}`, `{citizen_id, consultation_id}` | `{participation_id}^+ = {citizen_id, consultation_id}^+ = T` | Oui | Oui | Oui | **Oui** | Unicité garantie par citoyen et consultation. |
| 23 | `citizen_eco_action` | `{action_id}` | `{action_id}^+ = T` | Oui | Oui | Oui | **Oui** | Clé simple ; aucune DF interne `action_type → awarded_points` (les points varient selon intensité/barème). |
| 24 | `vehicle_type` | `{vehicle_type_id}`, `{code}`, `{label}` | `{vehicle_type_id}^+ = {code}^+ = {label}^+ = T` | Oui | Oui | Oui | **Oui** | 3 clés candidates simples. |
| 25 | `energy_type` | `{energy_type_id}`, `{code}`, `{label}` | `{energy_type_id}^+ = {code}^+ = {label}^+ = T` | Oui | Oui | Oui | **Oui** | 3 clés candidates simples. |
| 26 | `emission_factor` | `{factor_id}`, `{energy_type_id, valid_year}` | `{factor_id}^+ = {energy_type_id, valid_year}^+ = T` | Oui | Oui | Oui | **Oui** | Ni l'énergie ni l'année seule ne détermine `g_co2_per_km`. |
| 27 | `autonomous_vehicle` | `{vehicle_id}`, `{license_plate}` | `{vehicle_id}^+ = {license_plate}^+ = T` | Oui | Oui | Oui | **Oui** | Déterminants tous super-clés. |
| 28 | `vehicle_position` | `{ts, vehicle_id}` | `{ts, vehicle_id}^+ = T` | Oui | Oui | Oui | **Oui** | Toutes les mesures GPS/batterie dépendent du couple `(ts, vehicle_id)`. |
| 29 | `vehicle_trip` | `{trip_id}` | `{trip_id}^+ = T` | Oui | Oui | Oui | **Oui** | `duration` et `co2_saved_kg` omis ; stations et facteurs normalisés. |
| 30 | `ops.etl_run` | `{etl_run_id}` | `{etl_run_id}^+ = T` | Oui | Oui | Oui | **Oui** | Clé simple technique. |
| 31 | `ops.etl_reject` | `{reject_id}` | `{reject_id}^+ = T` | Oui | Oui | Oui | **Oui** | `raw_payload` JSONB traité comme trace documentaire opaque. |
| 32 | `ops.periodic_report` | `{report_id}` | `{report_id}^+ = T` | Oui | Oui | Oui | **Oui** | `summary_json` JSONB traité comme instantané documentaire opaque. |

**Conclusion A.7** : **100 % des 32 relations déployées (29 `smartcity` + 3 `ops`) satisfont la BCNF** (et a fortiori 1FN, 2FN et 3FN). *(Un point d'attention académique sur les colonnes `JSONB` est noté honnêtement : elles servent de conteneurs documentaires de sortie/quarantaine et ne participent à aucune dépendance fonctionnelle interne.)*

---

## 9. A.8 — Décomposition Optimisée en BCNF

### 9.1 Cas réel 3FN mais NON-BCNF : `certificate(technician_id, specialty_id, body_id)`

Considérons la conception naïve issue de l'exigence « *techniciens certifiés* » :

$$R = \text{certificate}(\text{technician\_id}, \text{specialty\_id}, \text{body\_id})$$

avec les deux règles métiers suivantes :
- **$DF_1$** : $\{\text{technician\_id}, \text{specialty\_id}\} \rightarrow \text{body\_id}$ *(à un instant donné, un technicien obtient une spécialité auprès d'un organisme unique)* ;
- **$DF_2$** : $\text{body\_id} \rightarrow \text{specialty\_id}$ *(chaque organisme d'accréditation couvre exactement une spécialité)*.

#### Étape 1 — Calcul des clés candidates par fermeture $X^+$
- $\{\text{technician\_id}, \text{specialty\_id}\}^+ = \{\text{technician\_id}, \text{specialty\_id}, \text{body\_id}\}$ *(via $DF_1$)* → **Clé candidate $K_1$**.
- $\{\text{technician\_id}, \text{body\_id}\}^+ = \{\text{technician\_id}, \text{body\_id}, \text{specialty\_id}\}$ *(via $DF_2$)* → **Clé candidate $K_2$**.
- $\{\text{body\_id}\}^+ = \{\text{body\_id}, \text{specialty\_id}\} \neq R$ *(n'est pas une super-clé)*.
- Attributs **primes** (appartenant à au moins une clé candidate) : **tous** ($\text{technician\_id}, \text{specialty\_id}, \text{body\_id}$).

#### Étape 2 — Diagnostic 3FN vs BCNF
- **Est-elle en 3FN ? OUI.** Dans $DF_1$, le membre gauche est la clé candidate $K_1$. Dans $DF_2$, le membre droit (`specialty_id`) est un **attribut prime**.
- **Est-elle en BCNF ? NON.** Dans $DF_2 : \text{body\_id} \rightarrow \text{specialty\_id}$, le déterminant `body_id` **n'est pas une super-clé**.

#### Étape 3 — Anomalies concrètes induites par la non-BCNF
- **Anomalie d'insertion** : impossible d'enregistrer un nouvel organisme d'accréditation `TUNAC-Lighting` et sa spécialité `lighting` tant qu'aucun technicien n'est encore certifié par cet organisme (`technician_id` ne peut être `NULL`).
- **Anomalie de mise à jour** : si un organisme change de spécialité (ou de libellé normalisé), il faut mettre à jour $N$ lignes pour tous ses techniciens, au risque d'états contradictoires.
- **Anomalie de suppression** : la suppression du dernier technicien certifié par un organisme fait disparaître l'information associant cet organisme à sa spécialité.

#### Étape 4 — Algorithme de décomposition BCNF (projection sur $DF_2$ violatrice)

On décompose selon la DF violatrice $DF_2 : \text{body\_id} \rightarrow \text{specialty\_id}$ :

- **$R_1$** (enrichie des métadonnées métier) :
  $$\text{certification\_body}(\underline{\text{body\_id}}, \text{name}, \#\text{specialty\_id}, \text{country})$$
  $F_1 = \{\text{body\_id} \to \text{specialty\_id}, \text{name}, \text{country} ; \text{name} \to \text{body\_id}\}$ → **BCNF vérifiée**.
- **$R_2$** (enrichie des métadonnées d'historique/validité) :
  $$\text{technician\_certification}(\underline{\text{certification\_id}}, \#\text{technician\_id}, \#\text{body\_id}, \text{certificate\_number}, \text{issued\_at}, \text{expires\_at})$$
  Sur la projection cœur $\{\text{technician\_id}, \text{body\_id}\}$, aucune DF non triviale ne subsiste ($F_2 = \emptyset$) → **BCNF vérifiée**.

#### Étape 5 — Preuve de jointure sans perte (*Lossless-Join*, Théorème de Heath)
Sur le schéma projeté $\{R_1^{\text{core}} = (\text{body\_id}, \text{specialty\_id}),\ R_2^{\text{core}} = (\text{technician\_id}, \text{body\_id})\}$ :
$$R_1^{\text{core}} \cap R_2^{\text{core}} = \{\text{body\_id}\}$$
Or $\{\text{body\_id}\} \rightarrow \{\text{specialty\_id}\} = R_1^{\text{core}} \setminus R_2^{\text{core}}$, donc $R_1^{\text{core}} \cap R_2^{\text{core}}$ est une **super-clé de $R_1^{\text{core}}$**.
Par le théorème de Heath, la jointure naturelle reconstitue exactement $R$ **sans aucun tuple parasite** :
$$R_1^{\text{core}} \bowtie R_2^{\text{core}} = R$$

#### Étape 6 — Vérification de la préservation des dépendances fonctionnelles
C'est ici qu'apparaît le **théorème fondamental du compromis BCNF** :
- **$DF_2 : \text{body\_id} \rightarrow \text{specialty\_id}$** est **préservée** localement dans $R_1$ (`certification_body`).
- **$DF_1 : \{\text{technician\_id}, \text{specialty\_id}\} \rightarrow \text{body\_id}$** couvre des attributs répartis entre $R_1$ et $R_2$ : elle n'est **pas préservée structurellement** par la seule décomposition en deux tables.

> **Résolution pragmatique en production** : dans le cycle de vie réel d'un technicien, un certificat possède des dates de validité (`issued_at`, `expires_at`) et peut être **renouvelé** au fil des ans auprès d'un autre organisme de la même spécialité. La relation historique `technician_certification` autorise donc légitimement plusieurs lignes pour un couple `(technician_id, specialty_id)` à des périodes différentes. Si une règle métier stricte exigeait *un seul organisme actif à la fois par technicien et spécialité*, elle serait garantie par un trigger PostgreSQL sur `technician_certification` joint à `certification_body` (contrôle de non-chevauchement sur `(technician_id, specialty_id)`), préservant ainsi **à la fois** la BCNF et la cohérence sémantique.

### 9.2 Second cas BCNF subtil : `sensor_reading` sans `sensor_type_id` (Arbitrage Trigger vs FK Composite)

Une approche classique pour interdire qu'un capteur de *trafic* n'émette une mesure de *PM2.5* consiste à dupliquer `sensor_type_id` dans `sensor_reading` afin de créer une double clé étrangère composite : `(sensor_id, sensor_type_id) → sensor` et `(metric_type_id, sensor_type_id) → metric_type`.

- **Conséquence théorique** : dans `sensor_reading(ts, sensor_id, metric_type_id, sensor_type_id, value, ...)`, la dépendance `sensor_id → sensor_type_id` apparaît alors que `sensor_id` n'est qu'une **partie stricte** de la clé primaire `{ts, sensor_id, metric_type_id}`. Cela **viole simultanément la 2FN, la 3FN et la BCNF** et duplique `sensor_type_id` sur plus de 260 000 lignes !
- **Notre choix (BCNF stricte)** : omettre `sensor_type_id` dans `sensor_reading` et imposer la compatibilité via :
  1. validation en amont dans le pipeline ETL (`src/neosousse/etl/validators.py`) ;
  2. trigger PostgreSQL `BEFORE INSERT OR UPDATE` vérifiant `sensor.sensor_type_id = metric_type.sensor_type_id`.
- **Compromis assumé** :
  - *Pour* : schéma strictement BCNF, zéro anomalie de mise à jour, stockage réduit sur l'hypertable principale.
  - *Contre* : une recherche indexée PK sur `sensor` et `metric_type` par ligne insérée (coût maîtrisé par cache mémoire PostgreSQL des tables de dimensions de 120 et 15 lignes).
- **Généralisation cohérente** : la même discipline est appliquée à `intervention` (pas de `sensor_type_id` malgré `cost_ref_id`) et à `vehicle_trip` (pas de `energy_type_id` malgré `vehicle_factor_id` / `baseline_factor_id`).

---

## 10. Annexe A — Architecture Technique, Volumétrie et Performances

> [!NOTE]
> Les chiffres ci-dessous proviennent directement de l'introspection SQL live (`information_schema`, `pg_constraint`, `pg_trigger`, `pg_views`, `timescaledb_information.*`), des journaux `ops.etl_run` post-bootstrap (`seed = 20262027`, ancre temporelle `2026-12-22T12:00:00Z`) et du rapport [benchmarks.md](benchmarks.md).

### A.1 Stack déployée (vérifiée live)
- **SGBD** : **PostgreSQL 16.8** + **TimescaleDB 2.19.3** (image `timescale/timescaledb:2.19.3-pg16`, extensions `pgcrypto 1.3`, `btree_gist 1.7`), port `127.0.0.1:5433`, base `neosousse`, fuseau serveur `UTC` (conversions explicites vers `Africa/Tunis`).
- **Objets déployés** : **32 tables** (29 `smartcity`, 3 `ops`), **217 colonnes** (dont `source_kind`, `source_url`, `source_note` ajoutées sur `ops.etl_run` par `sql/07_data_provenance.sql`), **177 contraintes** (`32 PK`, `29 UNIQUE`, `37 FK` dont 26 `RESTRICT`, 9 `CASCADE`, 2 `SET NULL`, `74 CHECK` dont `chk_etl_run_source_kind`, `4 CONSTRAINT TRIGGER DEFERRABLE`, `1 EXCLUDE USING gist`), **10 triggers métiers** (+ 3 internes TimescaleDB), **93 index**, **20 vues** (18 vues `smartcity` + 1 agrégat continu temps réel `ca_air_quality_hourly` + 1 vue `ops.v_data_provenance_summary`), **11 fonctions** (3 analytiques + 8 fonctions triggers), **2 hypertables compressées** (`compress_after => 30 days`).
- **Back-End & ETL** : Python 3.13 (`uv`), connecteurs Tier 1 (`src/neosousse/connectors/`), `psycopg[binary,pool]`, `pydantic`, `APScheduler` *(note TimescaleDB : le rafraîchissement manuel de `ca_air_quality_hourly` exige le propriétaire `postgres` hors bloc transactionnel, `autocommit=True`)*.
- **Front-End** : Streamlit multi-pages (`Plotly`, `PyDeck`), connecté strictement via le rôle lecture seule `role_dashboard` (`ns_dashboard`).
- **Tests & Qualité** : `pytest`, `ruff`, `streamlit.testing.v1.AppTest`.

### A.2 Architecture en couches (Bronze → Silver → Gold)

```mermaid
flowchart LR
    T1["Sources Tier 1\nOSM Nominatim • Ember/ADEME\nOpen-Meteo CAMS & Solar"] --> RAW["Zone Bronze\ndata/raw/real/ & data/raw/"]
    SIM["Generateur prive\nseed=20262027 (~2% anomalies)"] --> RAW
    RAW --> ETL["Pipeline ETL Silver\nValidation Pydantic + Dedup"]
    ETL -->|Invalides| REJ["ops.etl_reject\n8 838 rejets (2 runs)"]
    ETL -->|COPY / ON CONFLICT| SC["Schema Gold : smartcity\n29 tables BCNF • 316 359 lignes"]
    ETL --> RUN["ops.etl_run\nProvenance + CHECK reconciliation"]
    SC --> CA["ca_air_quality_hourly (218 343)\n+ Vues Q1-Q5 / I1-I6"]
    CA --> RPT["Rapport quotidien qualite air\nops.periodic_report"]
    CA --> UI["Dashboard Streamlit\nrole_dashboard (PII masquee)"]
```

### A.3 Volumétrie déployée et réconciliation ETL (Tier 1, vérifiées live)

- **Total schéma métier `smartcity` (29 tables)** : **316 359 lignes** (= somme exacte des 5 pipelines cumulés dans `ops.v_data_provenance_summary`).
- **Total schéma technique `ops` (3 tables)** : **8 849 lignes** (`ops.etl_reject` : 8 838 sur 2 exécutions synthétiques, `ops.etl_run` : 10, `ops.periodic_report` : 1).
- **Total base relationnelle (32 tables)** : **325 208 lignes** (+ **218 343** lignes dans l'agrégat continu `smartcity.ca_air_quality_hourly`).

| Table | Lignes live | Table | Lignes live |
| --- | ---: | --- | ---: |
| `smartcity.sensor_reading` *(14 chunks)* | **245 571** | `smartcity.urban_station` | 18 |
| `smartcity.vehicle_position` *(91 chunks)* | **59 739** | `smartcity.metric_type` | 15 |
| `smartcity.vehicle_trip` | 4 000 | `smartcity.consultation` | 12 |
| `smartcity.citizen_eco_action` | 2 500 | `smartcity.emission_factor` | 10 |
| `smartcity.consultation_participation` | 1 400 | `smartcity.maintenance_cost_ref` | 10 |
| `smartcity.citizen_mobility_preference` | 1 210 | `smartcity.mobility_type` | 8 |
| `smartcity.sensor_status_history` | 523 | `smartcity.certification_body` | 6 |
| `smartcity.citizen` | 400 | `smartcity.district` | 6 |
| `smartcity.intervention_technician` | 377 | `smartcity.specialty` | 6 |
| `smartcity.intervention` | 180 | `smartcity.energy_type` | 5 |
| `smartcity.ai_validation` | 146 | `smartcity.owner` | 5 |
| `smartcity.sensor` | 120 | `smartcity.sensor_type` | 5 |
| `smartcity.technician_certification` | 37 | `smartcity.vehicle_type` | 5 |
| `smartcity.autonomous_vehicle` | 24 | `smartcity.ai_model` | 3 |
| `smartcity.technician` | 18 | `ops.etl_reject` *(2 runs × 4 419)* | 8 838 |
| `ops.etl_run` *(5 pipelines × 2 runs)* | 10 | `ops.periodic_report` | 1 |

### A.3bis Provenance des données Tier 1 (`ops.v_data_provenance_summary`)

Deux passes complètes ETL ont été exécutées pour les 5 pipelines (`Run #1` chargement initial, `Run #2` idempotence vérifiée : **`0` ligne chargée** sur les 5 pipelines, équation `rows_read = rows_loaded + rows_rejected + rows_duplicated` satisfaite sur les 10 exécutions).

| Pipeline | `source_kind` | Run #1 | Run #2 | Rejets/run | Source exacte / HTTP / Note |
| --- | --- | ---: | ---: | ---: | --- |
| `osm_territory_stations` | `real_open_data` | 24 | 0 | 0 | `https://nominatim.openstreetmap.org/search` (HTTP 200) — 6 polygones délégations + 18 stations de Sousse. *Note : la sonde Overpass (`overpass-api.de/api/interpreter`) a expiré.* |
| `cited_emission_factors` | `real_open_data` | 15 | 0 | 0 | `https://ember-energy.org/data/yearly-electricity-data/` (réseau TN : 548 gCO₂e/kWh en 2024, 545 en 2025 reconduit en 2026) et `https://base-empreinte.ademe.fr/` (référence thermique WTW : `178,0 gCO₂e/km`). |
| `open_meteo_cams_air_quality` | `modeled_cams` | 78 408 | 0 | 0 | `https://air-quality-api.open-meteo.com/v1/air-quality` (HTTP 200 × 6 ; `2026-09-23T00:00Z` → `2026-12-22T17:00Z` ; CO converti `µg/m³ → mg/m³`). *Modèle régional ~11–40 km, pas capteurs de rue.* |
| `open_meteo_solar_lighting_proxy` | `hybrid_proxy` | 26 136 | 0 | 0 | `https://api.open-meteo.com/v1/forecast` (HTTP 200 × 6). `data_quality = 'estimated'`. Formules : `lux = shortwave_radiation * 100` ; `W = 180*(1-is_day) + 6*is_day + 0.3*cloud*is_day`. |
| `neosousse_synthetic_private` | `synthetic_private` | 211 776 | 0 | 4 419 | Générateur local (`seed = 20262027`, ancre `2026-12-22T17:00Z`) : citoyens, maintenance, flotte, trafic/énergie/déchets + ~2 % d'anomalies injectées pour quarantaine ETL. |

**Facteurs d'émission cités déployés (`smartcity.emission_factor`, 2025–2026)** : `thermal_reference` = **`178,000 g/km`** (ADEME Base Empreinte WTW), `hybrid` = **`148,950 g/km`**, `electric` = **`119,900 g/km`** (545 g/kWh × 0,22 kWh/km), `hydrogen` = **`32,000 g/km`** (H₂ vert électrolytique WTW), `solar_electric` = **`12,100 g/km`** (ACV PV 55 g/kWh × 0,22 kWh/km).

**Limite de résolution spatiale CAMS** : sur les 6 centroïdes de Sousse, la grille Copernicus CAMS retourne **4 séries horaires distinctes** (`35.8,10.6`, `35.8,10.7`, `35.9,10.6`) : *Sousse Médina* et *Sousse Jawhara* partagent la même maille (EAQI `25,04`, PM2.5 `7,00 µg/m³`), de même que *Sousse Riadh* et *Hammam Sousse* (EAQI `24,83`, PM2.5 `6,97 µg/m³`), tandis que *Sousse Sidi Abdelhamid* (`23,75` / `6,22`) et *Akouda* (`21,58` / `4,86`) disposent de mailles propres. Cette limitation est affichée explicitement dans l'interface et les rapports.

### A.3ter Évaluation des sources locales tunisiennes et Wikipédia

| Source évaluée | Décision | Justification factuelle |
| --- | --- | --- |
| **ANPE / RNSQA** (*TunAir*, norme NT 106.04) | Non intégrée automatiquement | Absence d'API REST publique temps réel pour extraire les concentrations horaires brutes de Sousse ; l'accès réglementaire nécessite une demande administrative via le *Bureau d'accès à l'information*. |
| **Commune de Sousse** (`commune-sousse.gov.tn`) & **Gouvernorat** (`gsousse.tn`) | Contexte uniquement | Portails administratifs (décrets, urbanisme, démographie par délégation, accès à l'information) sans flux horaire JSON/REST de capteurs IoT ni télémétrie de flotte. |
| **Wikipédia / Wikidata** | Contexte statique uniquement | Utile pour des métadonnées encyclopédiques (toponymie, repères géographiques généraux), mais inadapté aux séries temporelles horaires (`sensor_reading`, `vehicle_position`). |
| **OpenStreetMap Overpass vs Nominatim** | **Nominatim retenu** | La requête Overpass (`overpass-api.de/api/interpreter`) a expiré ; Nominatim (HTTP 200) a retourné proprement les 6 polygones de délégations et 18 stations de Sousse. |
| **Open-Meteo (Copernicus CAMS & Forecast)** | **Retenu (Tier 1)** | Meilleure source ouverte gratuite de séries horaires reproductibles pour Sousse (sans clé API), moyennant transparence sur la maille atmosphérique ~11–40 km (`modeled_cams`). |

### A.4 Synthèse des benchmarks `EXPLAIN (ANALYZE, BUFFERS)` ([benchmarks.md](benchmarks.md))

> *Note méthodologique* : les mesures ci-dessous ont été capturées sur la volumétrie initiale de **277 707** `sensor_reading` / **59 989** `vehicle_position` (même ordre de grandeur que le corpus Tier 1 à **245 571** / **59 739** lignes).

| Requête | Description | Méthode | Baseline (ms) | Optimisé (ms) | Facteur |
| --- | --- | --- | ---: | ---: | ---: |
| **Q1** | Zones polluées (dernières 24 h) | `baseline_table` | 17,38 | **9,31** | **1,87×** |
| **Q2** | Disponibilité SLA capteurs (30 j) | `disable_indexes` | 0,55 | **0,45** | **1,22×** |
| **Q3** | Top citoyens éco-engagés (pseudonymisé) | `disable_indexes` | 2,43 | 2,55 | 0,95× |
| **Q4** | Interventions prédictives du mois (`Africa/Tunis`) | `disable_indexes` | 0,28 | **0,18** | **1,54×** |
| **Q5** | Top trajets CO₂ économisés | `disable_indexes` | 26,12 | **25,90** | **1,01×** |
| **I1** | Corrélation Trafic → Pollution (lag 0–3 h) | `baseline_table` | 60,66 | 153,32 | 0,40×* |
| **I2** | Maintenance MTBF, MTTR & ROI | `disable_indexes` | 0,92 | 1,34 | 0,69× |
| **I3** | Matrice de confusion & calibration IA | `disable_indexes` | 0,27 | 0,27 | 1,00× |
| **I4** | Anomalies capteurs & capteurs figés (7 j) | `baseline_table` | 2 213,75 | 2 705,09 | 0,82×* |
| **I5** | Priorisation corridors éco-mobilité | `disable_indexes` | > 15 000 (timeout) | **64,04** | **> 234,2×** |
| **I6** | Indice composite de durabilité | `disable_indexes` | > 15 000 (timeout) | **79,26** | **> 189,3×** |
| **TS-GPS** | Télémétrie GPS flotte (dernières 24 h) | `baseline_table` | 2,08 | **0,28** | **7,32×** |

*\*Interprétation honnête* : les gains majeurs apparaissent sur les requêtes multi-jointures (**I5 : > 234,2×**, **I6 : > 189,3×**), le découpage temporel GPS (**TS-GPS : 7,32×**, *ChunkAppend* + index `ts`) et les agrégats 24 h (**Q1 : 1,87×**). Sur **I1** (`0,40×`) et **I4** (`0,82×`), la lecture directe d'une table déjà horaire évite le surcoût d'union temps réel de `ca_air_quality_hourly` (`materialized_only = false`) ; cet agrégat deviendrait fortement gagnant à pas sub-horaire (1–5 min) ou multi-années.

### A.5 Résultats analytiques observés sur le corpus Tier 1 (`ns_dashboard`, données CAMS non trafiquées)
- **Q1 (24 h, EAQI réel CAMS)** : air côtier hivernal propre entre `21,58` (*Akouda*) et `25,04` (*Sousse Médina* / *Jawhara* ex æquo) ; `1` heure de dépassement d'avertissement chacune pour *Sousse Riadh* et *Hammam Sousse*.
- **Q4 (décembre 2026, `Africa/Tunis`)** : `20` interventions prédictives (`10` validées), **`25 367,88 TND` économisés (`57,54 %`)** et **`442,92 kg CO₂` évités**.
- **Q5** : meilleur trajet absolu = `ST-AKO-02 -> ST-SAB-02` (`solar_electric`, `12,1` vs `178,0 g/km`, **`4,7693 kg CO₂`** économisés).
- **I1 (CAMS réel vs trafic synthétique)** : aucune perturbation artificielle n'ayant été injectée dans CAMS, la corrélation **PM2.5** reste proche de zéro (lag 0 h : `-0,0375`, 1 h : `+0,0209`, 2 h : `+0,0491`, 3 h : `+0,0532` — la météorologie régionale domine le PM2.5 côtier), tandis que **NO₂** conserve un **pic positif au décalage de 1 h** (0 h : `+0,2010`, **1 h : `+0,2404`**, 2 h : `+0,2022`, 3 h : `+0,1311`, jusqu'à `+0,3190` à *Hammam Sousse*).
- **I4 (détection d'anomalies sur CAMS réel)** : **`frozen_sensor = 0`** (un modèle atmosphérique réel ne se fige pas à écart-type nul sur 7 j), **`high_spike = 1 535`** (10 capteurs, dont de vrais pics NO₂ `z = 3,15..4,02` le `2026-12-22T17:00Z`) et **`low_spike = 73`** (13 capteurs).
- **I6 (indice composite)** : *Akouda* #1 (`80,00`), *Sousse Sidi Abdelhamid* #2 (`60,00`), *Hammam Sousse* et *Sousse Médina* #3 (`48,00`), *Sousse Riadh* #4 (`36,00`), *Sousse Jawhara* #5 (`28,00`).

---

## 11. Annexe B — Glossaire Bilingue Français ↔ Anglais

| Terme métier (PDF / Rapport FR) | Identifiant SQL / Code (EN) | Contexte |
| --- | --- | --- |
| Arrondissement / délégation | `smartcity.district` | Géographie |
| Extension métropolitaine | `district.is_metro_extension` | Géographie |
| Station urbaine | `smartcity.urban_station` | Flotte / Géographie |
| Type de capteur | `smartcity.sensor_type` | IoT |
| Type de métrique (polluant, etc.) | `smartcity.metric_type` | IoT |
| Propriétaire (municipalité / privé) | `smartcity.owner` | IoT |
| Capteur intelligent | `smartcity.sensor` | IoT |
| Historique de statut capteur | `smartcity.sensor_status_history` | IoT / Q2 |
| Mesure / relevé capteur | `smartcity.sensor_reading` | IoT / Q1 |
| Spécialité technique | `smartcity.specialty` | Maintenance |
| Organisme d'accréditation | `smartcity.certification_body` | Maintenance / A.8 |
| Technicien certifié | `smartcity.technician` | Maintenance |
| Certification technicien | `smartcity.technician_certification` | Maintenance / A.8 |
| Référentiel de coût curatif | `smartcity.maintenance_cost_ref` | Maintenance / Q4 |
| Modèle d'IA | `smartcity.ai_model` | Maintenance / I3 |
| Intervention de maintenance | `smartcity.intervention` | Maintenance / Q4 |
| Affectation technicien (`intervenant`/`validateur`) | `smartcity.intervention_technician` (`performer`/`validator`) | Maintenance |
| Validation par IA | `smartcity.ai_validation` | Maintenance / I3 |
| Citoyen engagé | `smartcity.citizen` (PII isolée) | Citoyens / INPDP |
| Pseudonyme analytique | `citizen.analytic_pseudonym` | Citoyens / INPDP |
| Type de mobilité | `smartcity.mobility_type` | Citoyens |
| Préférence de mobilité | `smartcity.citizen_mobility_preference` | Citoyens |
| Consultation citoyenne | `smartcity.consultation` | Citoyens |
| Participation à une consultation | `smartcity.consultation_participation` | Citoyens |
| Action écologique citoyenne | `smartcity.citizen_eco_action` | Citoyens / Q3 |
| Type de véhicule autonome | `smartcity.vehicle_type` | Flotte |
| Type d'énergie | `smartcity.energy_type` | Flotte |
| Facteur d'émission CO₂ | `smartcity.emission_factor` | Flotte / Q5 |
| Véhicule autonome municipal | `smartcity.autonomous_vehicle` | Flotte |
| Position GPS temps réel | `smartcity.vehicle_position` | Flotte |
| Trajet de véhicule | `smartcity.vehicle_trip` | Flotte / Q5 |
| Exécution / lot ETL | `ops.etl_run` | Exploitation |
| Quarantaine des rejets ETL | `ops.etl_reject` | Exploitation |
| Rapport périodique généré | `ops.periodic_report` | Exploitation |
| Prédictive / Corrective / Curative | `'predictive'` / `'corrective'` / `'curative'` | EN 13306 |
| Actif / En maintenance / Hors service | `'active'` / `'maintenance'` / `'out_of_service'` | Statuts capteur |

---

## 12. Annexe C — Traçabilité des Questions Métiers (Q1–Q5) et Analyses Innovantes (I1–I6)

| Code | Objet analytique | Vue / Fonction SQL | Techniques clés | Page Dashboard |
| :---: | --- | --- | --- | --- |
| **Q1** | Zones les plus polluées (24 dernières heures) | `fn_q1_polluted_zones(p_ref_ts, p_hours)` | `time_bucket`, `ca_air_quality_hourly`, `DENSE_RANK()`, AQI multi-polluants | `1_Air_Quality_Map` |
| **Q2** | Taux de disponibilité capteurs par arrondissement | `fn_q2_sensor_availability(p_start, p_end)` | Intersection d'intervalles (`LEAST`/`GREATEST`), comparaison SLA vs snapshot | `2_Sensors_Availability` |
| **Q3** | Citoyens les plus engagés (réduction carbone) | `v_q3_top_eco_citizens` | Score pondéré dynamique, `analytic_pseudonym` (zéro PII) | `4_Citizens_Mobility` |
| **Q4** | Interventions prédictives ce mois-ci & économies | `fn_q4_predictive_interventions(p_ref_ts)` | Bornes `Africa/Tunis`, coût contrefactuel `maintenance_cost_ref`, ROI TND/CO₂ | `3_Maintenance_AI` |
| **Q5** | Trajets autonomes avec plus forte réduction CO₂ | `v_q5_top_co2_trips`, `v_q5_top_co2_corridors` | Différentiel `emission_factor` versionné (kg absolus, g/km, corridor) | `5_Autonomous_Vehicles` |
| **I1** | Corrélation Trafic ↔ Pollution (décalage 0–3 h) | `v_i1_traffic_pollution_lag` | `time_bucket`, `LAG()`, `CORR()` par arrondissement | `6_Sustainability_ETL_SQL` |
| **I2** | MTBF, MTTR et ROI prédictif vs curatif | `v_i2_maintenance_mtbf_roi` | `LAG()` par capteur, médiane `PERCENTILE_CONT(0.5)`, récidive | `3_Maintenance_AI` |
| **I3** | Audit & calibration du système de validation IA | `v_i3_ai_validation_audit` | Matrice de confusion verdict IA vs validateur humain, tranches de confiance | `3_Maintenance_AI` |
| **I4** | Détection d'anomalies & capteurs figés | `v_i4_sensor_anomalies` | Fenêtres glissantes 7 j (`RANGE`), `STDDEV_POP < 1e-9` (`frozen_sensor`) et `\|z\| > 3` | `6_Sustainability_ETL_SQL` |
| **I5** | Priorisation de corridors éco-mobilité autonome | `v_i5_corridor_prioritization` | Croisement pollution 7 j (`0.40`) × efficacité CO₂ (`0.35`) × demande citoyenne (`0.25`) | `5_Autonomous_Vehicles` |
| **I6** | Indice composite de durabilité *Neo-Sousse* (0–100) | `v_i6_district_sustainability_index` | `PERCENT_RANK()` sur 5 piliers équipondérés (20 % chacun) par arrondissement | `6_Sustainability_ETL_SQL` |
