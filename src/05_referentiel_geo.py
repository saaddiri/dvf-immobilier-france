from pathlib import Path
import sys
import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"
REF = RACINE / "data" / "raw" / "ref"
EXPORT = RACINE / "data" / "processed" / "export"
EXPORT.mkdir(parents=True, exist_ok=True)

f_dep = REF / "v_departement_2026.csv"
f_reg = REF / "v_region_2026.csv"
for f in (f_dep, f_reg):
    if not f.exists():
        sys.exit(f"Fichier manquant : {f}\nTélécharge-le depuis la page INSEE (voir les instructions).")

con = duckdb.connect(str(DB))

# all_varchar : on garde les codes en texte ('01' ne doit pas devenir 1)
con.execute(f"""
CREATE OR REPLACE TABLE dim_departement AS
SELECT d.DEP     AS code_departement,
       d.LIBELLE AS nom_departement,
       d.REG     AS code_region,
       r.LIBELLE AS nom_region
FROM read_csv('{f_dep.as_posix()}', header=true, all_varchar=true) d
LEFT JOIN read_csv('{f_reg.as_posix()}', header=true, all_varchar=true) r ON d.REG = r.REG
""")

nb, nb_sans_region = con.execute(
    "SELECT count(*), count(*) FILTER (WHERE nom_region IS NULL) FROM dim_departement"
).fetchone()
print(f"dim_departement : {nb} departements, dont sans region : {nb_sans_region}")

# Contrôle : tous les départements présents dans nos ventes ont-ils une région ?
manquants = con.execute("""
    SELECT DISTINCT v.code_departement FROM ventes_appartements v
    LEFT JOIN dim_departement d USING (code_departement)
    WHERE d.nom_region IS NULL ORDER BY 1
""").fetchall()
print("Departements des ventes SANS region :", [m[0] for m in manquants] if manquants else "aucun")

print("\nVentes (prix plausible) par region, 2025 :")
for r in con.execute("""
    SELECT coalesce(d.nom_region, '(sans region)'), count(*) AS ventes, round(median(v.prix_m2)) AS mediane_eur_m2
    FROM ventes_appartements v JOIN dim_departement d USING (code_departement)
    WHERE v.prix_m2_plausible AND v.annee = 2025
    GROUP BY 1 ORDER BY 3 DESC
""").fetchall():
    print(f"  {r[0]:<40} ventes={r[1]:>7,}  mediane={r[2]:.0f}".replace(",", " "))

chemin = (EXPORT / "dim_departement.parquet").as_posix()
con.execute(f"COPY (SELECT * FROM dim_departement) TO '{chemin}' (FORMAT PARQUET)")
print("\nExport : dim_departement.parquet")
con.close()