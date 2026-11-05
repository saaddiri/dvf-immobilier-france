from pathlib import Path
import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"
EXPORT = RACINE / "data" / "processed" / "export"
EXPORT.mkdir(parents=True, exist_ok=True)

ANNEE_DEBUT = 2021
ANNEE_FIN = 2025
VARIATION_SURFACE_MAX = 0.25   # si la surface médiane change de plus de 25 %, on ne compare pas

con = duckdb.connect(str(DB))

# Évolution entre la première et la dernière année (communes fiables les deux années)
con.execute(f"""
CREATE OR REPLACE TABLE evolution_commune AS
SELECT d.code_commune, d.nom_commune, d.code_departement,
       d.nb_ventes AS nb_ventes_debut, f.nb_ventes AS nb_ventes_fin,
       d.prix_m2_median AS prix_m2_debut, f.prix_m2_median AS prix_m2_fin,
       f.prix_m2_median - d.prix_m2_median                              AS evolution_eur,
       100.0 * (f.prix_m2_median - d.prix_m2_median) / d.prix_m2_median AS evolution_pct,
       100.0 * (f.surface_m2_mediane - d.surface_m2_mediane) / d.surface_m2_mediane AS variation_surface_pct,
       (abs(f.surface_m2_mediane - d.surface_m2_mediane) / d.surface_m2_mediane
            <= {VARIATION_SURFACE_MAX})                                 AS comparable
FROM prix_commune_annee d
JOIN prix_commune_annee f ON d.code_commune = f.code_commune
WHERE d.annee = {ANNEE_DEBUT} AND f.annee = {ANNEE_FIN} AND d.fiable AND f.fiable
""")

# Position approximative de chaque commune : médiane des coordonnées de ses ventes
con.execute("""
CREATE OR REPLACE TABLE commune_centroide AS
SELECT code_commune,
       median(longitude) AS longitude,
       median(latitude)  AS latitude
FROM ventes_appartements
WHERE longitude IS NOT NULL AND latitude IS NOT NULL
GROUP BY code_commune
""")


def afficher(titre, sql):
    print(f"\n{titre}")
    for i, r in enumerate(con.execute(sql).fetchall(), 1):
        print(f"{i:>2}. " + " | ".join(str(x) for x in r))


nb_evo, nb_comp = con.execute(
    "SELECT count(*), count(*) FILTER (WHERE comparable) FROM evolution_commune"
).fetchone()
print(f"Communes avec evolution {ANNEE_DEBUT}->{ANNEE_FIN} : {nb_evo:,} dont comparables (surface stable) : {nb_comp:,}".replace(",", " "))

afficher(f"10 COMMUNES LES PLUS CHERES EN {ANNEE_FIN} (nom | dep | ventes | EUR/m2)", f"""
SELECT nom_commune, code_departement, nb_ventes, round(prix_m2_median)
FROM prix_commune_annee WHERE annee = {ANNEE_FIN} AND fiable
ORDER BY prix_m2_median DESC LIMIT 10""")

afficher(f"10 COMMUNES LES MOINS CHERES EN {ANNEE_FIN}", f"""
SELECT nom_commune, code_departement, nb_ventes, round(prix_m2_median)
FROM prix_commune_annee WHERE annee = {ANNEE_FIN} AND fiable
ORDER BY prix_m2_median ASC LIMIT 10""")

afficher("10 PLUS FORTES HAUSSES (nom | dep | ventes debut->fin | EUR/m2 debut->fin | %)", """
SELECT nom_commune, code_departement, nb_ventes_debut || '->' || nb_ventes_fin,
       round(prix_m2_debut) || '->' || round(prix_m2_fin), round(evolution_pct, 1)
FROM evolution_commune WHERE comparable ORDER BY evolution_pct DESC LIMIT 10""")

afficher("10 PLUS FORTES BAISSES", """
SELECT nom_commune, code_departement, nb_ventes_debut || '->' || nb_ventes_fin,
       round(prix_m2_debut) || '->' || round(prix_m2_fin), round(evolution_pct, 1)
FROM evolution_commune WHERE comparable ORDER BY evolution_pct ASC LIMIT 10""")

# Export Parquet pour Power BI (garde les types, pas de souci de virgule/point ni d'accents)
tables = ["prix_national_annee", "prix_commune_annee", "evolution_commune", "commune_centroide", "entonnoir"]
print("\nEXPORT")
for t in tables:
    chemin = (EXPORT / f"{t}.parquet").as_posix()
    con.execute(f"COPY (SELECT * FROM {t}) TO '{chemin}' (FORMAT PARQUET)")
    n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    print(f"{t}.parquet : {n:,} lignes".replace(",", " "))

con.close()