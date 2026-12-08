# Observatoire des prix de l'immobilier en France (DVF, 2021-2025)

**Question :** combien coûte réellement un m² d'appartement dans une commune, et comment les prix ont-ils évolué entre 2021 et 2025 ?

Projet de portfolio : pipeline Python + DuckDB sur ~20 millions de lignes de données publiques, tests de qualité, rapport Power BI et interface web Streamlit.

## Aperçu du rapport

| Vue nationale | Carte et classement |
|---|---|
| ![Vue nationale](docs/img/page1_vue_nationale.png) | ![Carte](docs/img/page2_communes_carte.png) |
| **Comparer deux communes** | **Évolution 2021 → 2025** |
| ![Comparer](docs/img/page3_comparer.png) | ![Évolution](docs/img/page4_evolution.png) |

![Méthode et limites](docs/img/page5_methode.png)

## Source et licence

- **Jeu de données :** [Demandes de valeurs foncières géolocalisées](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/informations) (data.gouv.fr), dérivé de la base DVF de la DGFiP.
- **Licence :** Licence Ouverte 2.0.
- **Fichiers utilisés :** 5 fichiers annuels (2021 à 2025), téléchargés le 28 octobre 2026.
- **Référentiel géographique :** INSEE, Code officiel géographique 2026 (communes, départements et régions).
- Les données ne sont **pas** dans ce dépôt (trop volumineuses) : voir « Reproduire ».

## Définitions

- Une ligne DVF = un lot ou un local, **pas une vente**. Une vente = une *mutation* (`id_mutation`), dont le prix est répété sur chaque ligne.
- **Appartement retenu :** une seule vente avec exactement 1 appartement, sans maison, local commercial ni terrain, nature « Vente », une seule commune, valeur ≥ 10 000 €, surface 9 à 300 m², prix entre 300 et 30 000 €/m².
- **Prix au m² =** valeur foncière de la vente ÷ surface réelle bâtie de l'appartement. Indicateur : **médiane**, pas la moyenne.
- **Commune fiable :** au moins 20 ventes dans l'année **et** aucune parcelle (résidence) à plus de 30 % des ventes.
- **Évolution comparable :** commune fiable en 2021 et en 2025, avec une surface médiane qui varie de 25 % au plus.
- Les seuils (20 ventes, 30 %, 25 %, bornes de prix) sont **mes choix**, documentés et modifiables dans le code.

## Architecture

```
DVF (CSV.gz) ─► DuckDB (table brute) ─► ventes d'appartements ─► indicateurs
                                                                   │
                                  Parquet (modèle en étoile) ◄─────┘
                                           │
                               ┌───────────┴───────────┐
                           Power BI            Streamlit (web)
```

| Étape | Script |
|---|---|
| Chargement des 5 fichiers bruts | `src/01_charger_dvf.py` |
| Nettoyage, une ligne par vente, entonnoir | `src/02_nettoyer_dvf.py` |
| Médianes commune × année, fiabilité | `src/03_indicateurs.py` |
| Évolution 2021→2025, classements | `src/04_classements_export.py` |
| Référentiel département → région | `src/05_referentiel_geo.py` |
| Export Power BI (dimensions, faits) | `src/06_export_powerbi.py` |
| Table des ventes (1 ligne par vente) | `src/07_export_fact_vente.py` |
| Contrôle des codes commune avec le COG INSEE | `src/08_controle_cog.py` |
| Interface web | `app/app.py` |
| Tests de qualité des données | `tests/test_qualite.py` |
| Tests de l'interface web | `tests/test_app.py` |

## Choix techniques

- **DuckDB** (et non Pandas ou PostgreSQL) : ~20 millions de lignes sur un PC à 16 Go. DuckDB lit les CSV compressés, calcule les médianes en SQL et exporte en Parquet, sans serveur à installer.
- **Parquet** pour Power BI : fichiers compacts, types conservés (les codes commune restent en texte, donc `01` ne devient pas `1`).
- **Streamlit** pour l'interface web : une application en Python, sans HTML ni serveur à écrire, qui lit directement les Parquet avec DuckDB. Elle complète Power BI pour un utilisateur sans licence ni Windows.
- **Pas de Docker, d'Airflow ni de Spark :** les données sont statiques et tiennent sur un ordinateur personnel.
- **Power BI :** modèle en étoile (`dim_commune`, `dim_annee`, tables de faits). Les médianes ne s'additionnent pas, donc les mesures DAX recalculent la médiane sur les ventes de `fact_vente` :

```
Nb ventes = COUNTROWS(fact_vente)
Prix médian m² = MEDIAN(fact_vente[prix_m2])
Prix médian m² (communes fiables) = CALCULATE([Prix médian m²], fact_vente[commune_fiable] = TRUE())
```

## Résultats (calculés sur les données traitées)

**Entonnoir des filtres :**

| Règle | Ventes restantes |
|---|---|
| Toutes les ventes | 7 319 609 |
| Au moins un appartement | 2 205 777 |
| Un seul appartement | 2 015 905 |
| + ni maison ni local commercial | 1 984 219 |
| + pas de terrain | 1 956 992 |
| + nature = Vente (sans neuf sur plan) | 1 855 569 |
| + une seule commune | 1 855 377 |
| + valeur ≥ 10 000 € | 1 846 480 |
| + surface 9 à 300 m² | 1 844 585 |
| + prix entre 300 et 30 000 €/m² | **1 840 596** |

**Prix médian national (€/m²) :**

| Année | 2021 | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---|---|---|
| Médiane | 3 125 | 3 338 | 3 342 | 3 253 | 3 333 |

Soit +208 € (+6,7 %) entre 2021 et 2025 pour la médiane nationale. C'est une médiane de toutes les ventes de la France : le mélange des types de biens et des villes vendus peut varier d'une année à l'autre.

- 9 402 communes ont au moins une vente ; 8 156 couples commune × année sont fiables.
- 1 514 communes ont une évolution 2021→2025 calculable, dont 1 484 comparables.

## Limites connues

- **Alsace-Moselle (57, 67, 68)** absente de DVF : le Grand Est est partiel.
- Paris, Lyon et Marseille sont publiées **par arrondissement**.
- « **Ancien** » n'existe pas dans DVF : on exclut les ventes sur plan (VEFA), mais pas toutes les constructions récentes.
- Le prix peut inclure une cave ou un parking (dépendances non séparées).
- 48 communes n'ont pas de coordonnées : absentes de la carte.
- `id_mutation` n'est pas stable d'une livraison DVF à l'autre : les résultats peuvent légèrement changer avec une nouvelle version des fichiers.
- Deux communes, Saint-Martin (`97127`) et Saint-Barthélemy (`97123`), sont encore rattachées à la Guadeloupe (971) dans DVF, alors qu'elles en sont séparées depuis 2007 (contrôle `src/08_controle_cog.py`, avec le Code officiel géographique INSEE 2026). Saint-Martin est donc comptée dans la Guadeloupe ; non corrigé.
- 88 codes commune sont d'anciens codes de communes fusionnées (8 687 ventes), et 16 autres codes sont absents du COG 2026 : non traité (même contrôle).
- La carte et le classement ne montrent que les communes fiables ; les petites communes sont absentes.

## Reproduire

Python 3.11 ou plus récent (développé avec 3.12). Placer les 5 fichiers annuels dans `data/raw/` (`dvf_2021.csv.gz` … `dvf_2025.csv.gz`) et `v_commune_2026.csv`, `v_departement_2026.csv` et `v_region_2026.csv` (INSEE) dans `data/raw/ref/`.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src/01_charger_dvf.py
python src/02_nettoyer_dvf.py
python src/03_indicateurs.py
python src/04_classements_export.py
python src/05_referentiel_geo.py
python src/06_export_powerbi.py
python src/07_export_fact_vente.py
python src/08_controle_cog.py
pytest -v
streamlit run app/app.py
```

Le rapport est dans `powerbi/dvf_immobilier.pbix` (les fichiers Parquet de `data/processed/powerbi/` sont sa source).

## Interface web

![Interface web Streamlit](docs/img/app_streamlit.png)

Une application Streamlit (`app/app.py`) lit les fichiers Parquet produits par le pipeline (`data/processed/powerbi/`) :

- prix médian national, nombre de ventes et évolution 2021 → 2025 ;
- recherche d'une commune et courbe de son prix médian au m² par année ;
- comparaison de deux communes, avec le nombre de ventes, le département et la région ;
- avertissement quand une médiane est peu fiable (moins de 20 ventes ou résidence dominante).

```
streamlit run app/app.py
```

Elle s'ouvre sur `http://localhost:8501`. Le pipeline (scripts 01 à 07) doit avoir été lancé avant ; sinon, l'application indique les fichiers manquants.

## Tests

18 tests (`pytest -v`). 16 tests de qualité des données (`tests/test_qualite.py`) : données brutes intactes, une ligne par vente, aucune valeur vide sur les colonnes clés, `prix_m2 = valeur / surface`, règles de filtrage respectées, codes commune à 5 caractères, entonnoir décroissant, règles de fiabilité, intégrité du modèle en étoile, cohérence de `fact_vente`. 2 tests de l'interface (`tests/test_app.py`) : l'application démarre sans erreur et la comparaison de deux communes affiche les bonnes communes.

## Pistes d'amélioration

- Médianes par rue.
- Distinguer l'ancien du neuf avec une autre source.
- Corriger les fusions de communes.