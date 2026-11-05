from pathlib import Path
import duckdb

RACINE = Path(__file__).resolve().parent.parent
DB = RACINE / "data" / "processed" / "dvf.duckdb"
TMP = RACINE / "data" / "processed" / "tmp"
TMP.mkdir(parents=True, exist_ok=True)

# Règles (modifiables ici, en un seul endroit)
VALEUR_MIN = 10_000
SURFACE_MIN = 9
SURFACE_MAX = 300
PRIX_M2_MIN = 300
PRIX_M2_MAX = 30_000

con = duckdb.connect(str(DB))
con.execute("SET memory_limit='10GB'")
con.execute(f"SET temp_directory='{TMP.as_posix()}'")

# 1) Une ligne par vente, avec des compteurs par type de bien
con.execute("""
CREATE OR REPLACE TABLE mutations AS
SELECT
    id_mutation,
    any_value(date_mutation)    AS date_mutation,
    any_value(nature_mutation)  AS nature_mutation,
    any_value(valeur_fonciere)  AS valeur_fonciere,
    count(*)                                              AS nb_lignes,
    count(DISTINCT code_commune)                          AS nb_communes,
    count(*) FILTER (WHERE type_local = 'Appartement')    AS n_appart,
    count(*) FILTER (WHERE type_local = 'Maison')         AS n_maison,
    count(*) FILTER (WHERE type_local LIKE 'Local%')      AS n_local,
    count(*) FILTER (WHERE type_local = 'Dépendance')     AS n_dependance,
    count(*) FILTER (WHERE type_local IS NULL)            AS n_terrain,
    any_value(code_commune)        FILTER (WHERE type_local = 'Appartement') AS code_commune,
    any_value(nom_commune)         FILTER (WHERE type_local = 'Appartement') AS nom_commune,
    any_value(code_departement)    FILTER (WHERE type_local = 'Appartement') AS code_departement,
    any_value(code_postal)         FILTER (WHERE type_local = 'Appartement') AS code_postal,
    any_value(adresse_numero)      FILTER (WHERE type_local = 'Appartement') AS adresse_numero,
    any_value(adresse_suffixe)     FILTER (WHERE type_local = 'Appartement') AS adresse_suffixe,
    any_value(adresse_nom_voie)    FILTER (WHERE type_local = 'Appartement') AS adresse_nom_voie,
    any_value(id_parcelle)         FILTER (WHERE type_local = 'Appartement') AS id_parcelle,
    any_value(longitude)           FILTER (WHERE type_local = 'Appartement') AS longitude,
    any_value(latitude)            FILTER (WHERE type_local = 'Appartement') AS latitude,
    any_value(surface_reelle_bati) FILTER (WHERE type_local = 'Appartement') AS surface_m2,
    any_value(nombre_pieces_principales) FILTER (WHERE type_local = 'Appartement') AS nb_pieces,
    any_value(lot1_surface_carrez) FILTER (WHERE type_local = 'Appartement') AS surface_carrez_lot1
FROM dvf_brut
GROUP BY id_mutation
""")

# 2) Table finale : un seul appartement, vente simple, valeurs plausibles
con.execute(f"""
CREATE OR REPLACE TABLE ventes_appartements AS
SELECT
    id_mutation, date_mutation, year(date_mutation) AS annee, nature_mutation,
    valeur_fonciere, surface_m2, nb_pieces, surface_carrez_lot1,
    valeur_fonciere / surface_m2 AS prix_m2,
    (valeur_fonciere / surface_m2 BETWEEN {PRIX_M2_MIN} AND {PRIX_M2_MAX}) AS prix_m2_plausible,
    n_dependance,
    code_commune, nom_commune, code_departement, code_postal,
    adresse_numero, adresse_suffixe, adresse_nom_voie, id_parcelle, longitude, latitude
FROM mutations
WHERE n_appart = 1 AND n_maison = 0 AND n_local = 0 AND n_terrain = 0
  AND nature_mutation = 'Vente'
  AND nb_communes = 1
  AND valeur_fonciere >= {VALEUR_MIN}
  AND surface_m2 BETWEEN {SURFACE_MIN} AND {SURFACE_MAX}
""")

# 3) Entonnoir : combien de ventes restent après chaque règle
con.execute(f"""
CREATE OR REPLACE TABLE entonnoir AS
SELECT * FROM (
  SELECT 1 AS etape, 'Toutes les ventes' AS regle, count(*) AS nb_ventes FROM mutations
  UNION ALL SELECT 2, 'Au moins un appartement', count(*) FROM mutations WHERE n_appart >= 1
  UNION ALL SELECT 3, 'Un seul appartement', count(*) FROM mutations WHERE n_appart = 1
  UNION ALL SELECT 4, '+ ni maison ni local commercial', count(*) FROM mutations
      WHERE n_appart = 1 AND n_maison = 0 AND n_local = 0
  UNION ALL SELECT 5, '+ pas de terrain', count(*) FROM mutations
      WHERE n_appart = 1 AND n_maison = 0 AND n_local = 0 AND n_terrain = 0
  UNION ALL SELECT 6, '+ nature = Vente (sans neuf sur plan)', count(*) FROM mutations
      WHERE n_appart = 1 AND n_maison = 0 AND n_local = 0 AND n_terrain = 0 AND nature_mutation = 'Vente'
  UNION ALL SELECT 7, '+ une seule commune', count(*) FROM mutations
      WHERE n_appart = 1 AND n_maison = 0 AND n_local = 0 AND n_terrain = 0 AND nature_mutation = 'Vente'
        AND nb_communes = 1
  UNION ALL SELECT 8, '+ valeur >= {VALEUR_MIN}', count(*) FROM mutations
      WHERE n_appart = 1 AND n_maison = 0 AND n_local = 0 AND n_terrain = 0 AND nature_mutation = 'Vente'
        AND nb_communes = 1 AND valeur_fonciere >= {VALEUR_MIN}
  UNION ALL SELECT 9, '+ surface {SURFACE_MIN} a {SURFACE_MAX} m2', count(*) FROM ventes_appartements
  UNION ALL SELECT 10, '+ prix/m2 entre {PRIX_M2_MIN} et {PRIX_M2_MAX}', count(*)
      FROM ventes_appartements WHERE prix_m2_plausible
) ORDER BY etape
""")

print("ENTONNOIR")
for etape, regle, n in con.execute("SELECT * FROM entonnoir ORDER BY etape").fetchall():
    print(f"{etape:>2}  {n:>10,}  {regle}".replace(",", " "))

print("\nVENTES PAR ANNEE (prix plausible)")
for a, n in con.execute(
    "SELECT annee, count(*) FROM ventes_appartements WHERE prix_m2_plausible GROUP BY 1 ORDER BY 1"
).fetchall():
    print(a, f"{n:,}".replace(",", " "))

con.close()