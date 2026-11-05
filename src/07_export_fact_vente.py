from pathlib import Path
import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"
SORTIE = RACINE / "data" / "processed" / "powerbi"
SORTIE.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB))

con.execute("""
CREATE OR REPLACE TABLE fact_vente AS
SELECT v.code_commune,
       v.annee,
       v.valeur_fonciere,
       v.surface_m2,
       v.nb_pieces,
       v.prix_m2,
       p.fiable AS commune_fiable      -- la commune a-t-elle une médiane fiable cette année-là ?
FROM ventes_appartements v
JOIN prix_commune_annee p ON p.code_commune = v.code_commune AND p.annee = v.annee
WHERE v.prix_m2_plausible
""")

chemin = (SORTIE / "fact_vente.parquet").as_posix()
con.execute(f"COPY (SELECT * FROM fact_vente) TO '{chemin}' (FORMAT PARQUET)")

n = con.execute("SELECT count(*) FROM fact_vente").fetchone()[0]
print(f"fact_vente.parquet : {n:,} lignes".replace(",", " "))
print("Ventes par annee :", con.execute("SELECT annee, count(*) FROM fact_vente GROUP BY 1 ORDER BY 1").fetchall())
print("Communes de fact_vente absentes de dim_commune :", con.execute("""
    SELECT count(DISTINCT f.code_commune) FROM fact_vente f
    LEFT JOIN dim_commune d USING (code_commune) WHERE d.code_commune IS NULL""").fetchone()[0])
con.close()