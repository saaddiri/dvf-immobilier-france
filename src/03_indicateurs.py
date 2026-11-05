from pathlib import Path
import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"

MIN_VENTES = 20          # en dessous, la médiane d'une commune est trop instable
MAX_PART_PARCELLE = 0.30 # si une seule parcelle (une résidence) fait plus de 30 % des ventes : non fiable

con = duckdb.connect(str(DB))

# Médiane nationale par année (point de repère)
con.execute("""
CREATE OR REPLACE TABLE prix_national_annee AS
SELECT annee,
       count(*)                           AS nb_ventes,
       median(prix_m2)                    AS prix_m2_median,
       quantile_cont(prix_m2, 0.25)       AS prix_m2_q1,
       quantile_cont(prix_m2, 0.75)       AS prix_m2_q3
FROM ventes_appartements
WHERE prix_m2_plausible
GROUP BY annee
""")

# Médiane par commune et par année, avec contrôle de concentration par parcelle
con.execute(f"""
CREATE OR REPLACE TABLE prix_commune_annee AS
WITH base AS (
    SELECT code_commune,
           any_value(nom_commune)             AS nom_commune,
           any_value(code_departement)        AS code_departement,
           annee,
           count(*)                           AS nb_ventes,
           median(prix_m2)                    AS prix_m2_median,
           quantile_cont(prix_m2, 0.25)       AS prix_m2_q1,
           quantile_cont(prix_m2, 0.75)       AS prix_m2_q3,
           median(surface_m2)                 AS surface_m2_mediane
    FROM ventes_appartements
    WHERE prix_m2_plausible
    GROUP BY code_commune, annee
),
par_parcelle AS (
    SELECT code_commune, annee, id_parcelle, count(*) AS n
    FROM ventes_appartements
    WHERE prix_m2_plausible
    GROUP BY code_commune, annee, id_parcelle
),
plus_grosse AS (
    SELECT code_commune, annee, max(n) AS nb_ventes_top_parcelle
    FROM par_parcelle
    GROUP BY code_commune, annee
)
SELECT b.*,
       g.nb_ventes_top_parcelle,
       g.nb_ventes_top_parcelle * 1.0 / b.nb_ventes AS part_top_parcelle,
       (b.nb_ventes >= {MIN_VENTES}
        AND g.nb_ventes_top_parcelle * 1.0 / b.nb_ventes <= {MAX_PART_PARCELLE}) AS fiable
FROM base b
JOIN plus_grosse g USING (code_commune, annee)
""")

print("MEDIANE NATIONALE PAR ANNEE (EUR/m2)")
for a, n, med, q1, q3 in con.execute(
    "SELECT annee, nb_ventes, round(prix_m2_median), round(prix_m2_q1), round(prix_m2_q3) "
    "FROM prix_national_annee ORDER BY annee"
).fetchall():
    print(a, f"ventes={n:,}".replace(",", " "), f"mediane={med:.0f}", f"Q1={q1:.0f}", f"Q3={q3:.0f}")

nb_cy, nb_f = con.execute(
    "SELECT count(*), count(*) FILTER (WHERE fiable) FROM prix_commune_annee"
).fetchone()
nb_c = con.execute("SELECT count(DISTINCT code_commune) FROM prix_commune_annee").fetchone()[0]
print(f"\nCommunes avec au moins une vente : {nb_c:,}".replace(",", " "))
print(f"Lignes commune x annee : {nb_cy:,} dont fiables : {nb_f:,}".replace(",", " "))
print(f"  (fiable = au moins {MIN_VENTES} ventes ET une parcelle <= {int(MAX_PART_PARCELLE*100)} % des ventes)")

con.close()