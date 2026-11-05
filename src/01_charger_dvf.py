from pathlib import Path
import duckdb

RACINE = Path(__file__).resolve().parent.parent
RAW = RACINE / "data" / "raw"
DB = RACINE / "data" / "processed" / "dvf.duckdb"

con = duckdb.connect(str(DB))
con.execute(f"""
CREATE OR REPLACE TABLE dvf_brut AS
SELECT * EXCLUDE (filename),
       CAST(regexp_extract(filename, 'dvf_(\\d{{4}})', 1) AS INTEGER) AS annee_fichier
FROM read_csv('{(RAW / "dvf_*.csv.gz").as_posix()}',
              filename=true, union_by_name=true, sample_size=-1,
              types={{'code_commune':'VARCHAR','code_departement':'VARCHAR','code_postal':'VARCHAR'}})
""")

print(con.execute("SELECT annee_fichier, count(*) FROM dvf_brut GROUP BY 1 ORDER BY 1").fetchall())
print(con.execute("SELECT count(*) FROM dvf_brut").fetchone())
con.close()