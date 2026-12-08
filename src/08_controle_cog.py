"""Contrôle des codes commune DVF avec le Code officiel géographique (COG) de l'INSEE.

Chaque couple (code_commune, code_departement) de la table brute reçoit un statut :
  OK                : commune actuelle (ou arrondissement), dans le même département
  AUTRE_DEPARTEMENT : commune actuelle, mais rattachée à un autre département par l'INSEE
  ANCIEN_CODE       : commune déléguée ou associée (code d'avant une fusion)
  INCONNU           : code absent du COG (ex. Saint-Martin et Saint-Barthélemy, sorties de la Guadeloupe en 2007)
Résultat : table controle_cog dans la base, et export data/processed/export/controle_cog.parquet.
Rien n'est corrigé dans les données : ce script mesure et documente.
"""
from pathlib import Path
import sys

import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"
COG = RACINE / "data" / "raw" / "ref" / "v_commune_2026.csv"
EXPORT = RACINE / "data" / "processed" / "export"
EXPORT.mkdir(parents=True, exist_ok=True)

if not COG.exists():
    sys.exit(f"Fichier manquant : {COG}\nTélécharge v_commune_2026.csv sur la page INSEE du COG 2026.")

con = duckdb.connect(str(DB))
con.execute(f"""
CREATE OR REPLACE TABLE controle_cog AS
WITH dvf AS (
    SELECT code_commune, code_departement, any_value(nom_commune) AS nom_commune,
           count(*) AS nb_lignes, count(DISTINCT id_mutation) AS nb_ventes
    FROM dvf_brut
    GROUP BY code_commune, code_departement
),
cog AS (SELECT * FROM read_csv('{COG.as_posix()}', header=true, all_varchar=true)),
actuelles AS (SELECT COM, DEP FROM cog WHERE TYPECOM IN ('COM', 'ARM')),
anciennes AS (SELECT COM, any_value(COMPARENT) AS commune_parente FROM cog
              WHERE TYPECOM IN ('COMD', 'COMA') GROUP BY COM)
SELECT d.*, a.DEP AS departement_insee, x.commune_parente,
       CASE WHEN a.COM IS NOT NULL AND a.DEP = d.code_departement THEN 'OK'
            WHEN a.COM IS NOT NULL THEN 'AUTRE_DEPARTEMENT'
            WHEN x.COM IS NOT NULL THEN 'ANCIEN_CODE'
            ELSE 'INCONNU' END AS statut
FROM dvf d
LEFT JOIN actuelles a ON a.COM = d.code_commune
LEFT JOIN anciennes x ON x.COM = d.code_commune
""")

print("CONTROLE DES CODES COMMUNE AVEC LE COG INSEE 2026")
print(f"{'statut':<18}{'codes':>8}{'lignes':>12}{'ventes':>12}")
for statut, codes, lignes, ventes in con.execute("""
    SELECT statut, count(*), sum(nb_lignes), sum(nb_ventes) FROM controle_cog GROUP BY 1 ORDER BY 1
""").fetchall():
    print(f"{statut:<18}{codes:>8,}{lignes:>12,}{ventes:>12,}".replace(",", " "))

print("\nCodes INCONNU (les plus vendus) :")
for code, nom, ventes in con.execute("""
    SELECT code_commune, nom_commune, nb_ventes FROM controle_cog
    WHERE statut = 'INCONNU' ORDER BY nb_ventes DESC LIMIT 5
""").fetchall():
    print(f"  {code} {nom:<30} {ventes:>6,} ventes".replace(",", " "))

chemin = (EXPORT / "controle_cog.parquet").as_posix()
con.execute(f"COPY (SELECT * FROM controle_cog ORDER BY statut, nb_ventes DESC) TO '{chemin}' (FORMAT PARQUET)")
print("\nExport : controle_cog.parquet")
con.close()
