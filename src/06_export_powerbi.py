from pathlib import Path
import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"
SORTIE = RACINE / "data" / "processed" / "powerbi"
SORTIE.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB))

# Dimension commune : une ligne par commune (géographie complète dans une seule table)
con.execute("""
CREATE OR REPLACE TABLE dim_commune AS
WITH communes AS (
    SELECT code_commune,
           arg_max(nom_commune, date_mutation)      AS nom_commune,
           arg_max(code_departement, date_mutation) AS code_departement,
           median(longitude)                        AS longitude,
           median(latitude)                         AS latitude
    FROM ventes_appartements
    GROUP BY code_commune
)
SELECT c.code_commune, c.nom_commune, c.code_departement,
       d.nom_departement, d.code_region, d.nom_region,
       c.longitude, c.latitude
FROM communes c
LEFT JOIN dim_departement d USING (code_departement)
""")

# Tables de faits : sans le nom ni le département (ils sont dans dim_commune)
con.execute("""
CREATE OR REPLACE TABLE fact_prix_commune_annee AS
SELECT code_commune, annee, nb_ventes, prix_m2_median, prix_m2_q1, prix_m2_q3,
       surface_m2_mediane, nb_ventes_top_parcelle, part_top_parcelle, fiable
FROM prix_commune_annee
""")

con.execute("""
CREATE OR REPLACE TABLE fact_evolution_commune AS
SELECT code_commune, nb_ventes_debut, nb_ventes_fin, prix_m2_debut, prix_m2_fin,
       evolution_eur, evolution_pct, variation_surface_pct, comparable
FROM evolution_commune
""")

exports = {
    "dim_commune": "dim_commune",
    "fact_prix_commune_annee": "fact_prix_commune_annee",
    "fact_evolution_commune": "fact_evolution_commune",
    "fact_prix_national_annee": "prix_national_annee",
    "entonnoir": "entonnoir",
}
print("EXPORT POWER BI")
for fichier, table in exports.items():
    chemin = (SORTIE / f"{fichier}.parquet").as_posix()
    con.execute(f"COPY (SELECT * FROM {table}) TO '{chemin}' (FORMAT PARQUET)")
    n = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    print(f"{fichier}.parquet : {n:,} lignes".replace(",", " "))

print("\nCONTROLES")
print("Communes des faits absentes de dim_commune :", con.execute("""
    SELECT count(DISTINCT f.code_commune) FROM fact_prix_commune_annee f
    LEFT JOIN dim_commune d USING (code_commune) WHERE d.code_commune IS NULL""").fetchone()[0])
print("Communes de dim_commune sans region        :", con.execute(
    "SELECT count(*) FROM dim_commune WHERE nom_region IS NULL").fetchone()[0])
print("Communes sans coordonnees                  :", con.execute(
    "SELECT count(*) FROM dim_commune WHERE longitude IS NULL OR latitude IS NULL").fetchone()[0])
con.close()