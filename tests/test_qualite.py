from pathlib import Path
import duckdb
import pytest

DB = Path(__file__).resolve().parent.parent / "data" / "processed" / "dvf.duckdb"


@pytest.fixture(scope="module")
def con():
    if not DB.exists():
        pytest.skip("Base DuckDB absente : lancer d'abord les scripts 01 et 02")
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def un(con, sql):
    return con.execute(sql).fetchone()[0]


def test_brut_intact_et_toutes_les_ventes_presentes(con):
    assert un(con, "SELECT count(*) FROM mutations") == un(con, "SELECT count(DISTINCT id_mutation) FROM dvf_brut")


def test_une_ligne_par_vente(con):
    assert un(con, "SELECT count(*) - count(DISTINCT id_mutation) FROM ventes_appartements") == 0


def test_pas_de_valeur_vide_sur_les_colonnes_cles(con):
    cols = ["id_mutation", "date_mutation", "valeur_fonciere", "surface_m2", "prix_m2", "code_commune", "code_departement"]
    for c in cols:
        assert un(con, f"SELECT count(*) FROM ventes_appartements WHERE {c} IS NULL") == 0, c


def test_prix_m2_est_bien_valeur_divisee_par_surface(con):
    ecart = un(con, "SELECT max(abs(prix_m2 - valeur_fonciere / surface_m2)) FROM ventes_appartements")
    assert ecart < 1e-6


def test_regles_de_filtre_respectees(con):
    assert un(con, "SELECT count(*) FROM ventes_appartements WHERE valeur_fonciere < 10000") == 0
    assert un(con, "SELECT count(*) FROM ventes_appartements WHERE surface_m2 < 9 OR surface_m2 > 300") == 0
    assert un(con, "SELECT count(*) FROM ventes_appartements WHERE nature_mutation <> 'Vente'") == 0


def test_annees_attendues(con):
    annees = {r[0] for r in con.execute("SELECT DISTINCT annee FROM ventes_appartements").fetchall()}
    assert annees == {2021, 2022, 2023, 2024, 2025}


def test_codes_commune_de_5_caracteres(con):
    assert un(con, "SELECT count(*) FROM ventes_appartements WHERE length(code_commune) <> 5") == 0


def test_alsace_moselle_absente(con):
    assert un(con, "SELECT count(*) FROM ventes_appartements WHERE code_departement IN ('57','67','68')") == 0


def test_entonnoir_toujours_decroissant(con):
    valeurs = [r[0] for r in con.execute("SELECT nb_ventes FROM entonnoir ORDER BY etape").fetchall()]
    assert valeurs == sorted(valeurs, reverse=True)


def test_mediane_nationale_plausible(con):
    for (med,) in con.execute("SELECT prix_m2_median FROM prix_national_annee").fetchall():
        assert 1500 < med < 6000

def test_communes_fiables_respectent_les_regles(con):
    mauvais = un(con, """SELECT count(*) FROM prix_commune_annee
                         WHERE fiable AND (nb_ventes < 20 OR part_top_parcelle > 0.30)""")
    assert mauvais == 0
    assert un(con, "SELECT count(*) FROM prix_commune_annee WHERE part_top_parcelle > 1") == 0


def test_prix_national_a_les_cinq_annees(con):
    annees = [r[0] for r in con.execute("SELECT annee FROM prix_national_annee ORDER BY annee").fetchall()]
    assert annees == [2021, 2022, 2023, 2024, 2025]


def test_evolution_une_ligne_par_commune_et_seulement_fiables(con):
    assert un(con, "SELECT count(*) - count(DISTINCT code_commune) FROM evolution_commune") == 0
    pas_fiables = un(con, """SELECT count(*) FROM evolution_commune e
                             JOIN prix_commune_annee p ON p.code_commune = e.code_commune AND p.annee IN (2021, 2025)
                             WHERE NOT p.fiable""")
    assert pas_fiables == 0


def test_tous_les_departements_ont_une_region(con):
    tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    if "dim_departement" not in tables:
        pytest.skip("Lancer d'abord src/05_referentiel_geo.py")
    manquants = un(con, """SELECT count(DISTINCT v.code_departement) FROM ventes_appartements v
                           LEFT JOIN dim_departement d USING (code_departement)
                           WHERE d.nom_region IS NULL""")
    assert manquants == 0


def test_modele_en_etoile_powerbi(con):
    tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    if "dim_commune" not in tables:
        pytest.skip("Lancer d'abord src/06_export_powerbi.py")
    # une ligne par commune dans la dimension
    assert un(con, "SELECT count(*) - count(DISTINCT code_commune) FROM dim_commune") == 0
    # toutes les communes des faits existent dans la dimension
    assert un(con, """SELECT count(DISTINCT f.code_commune) FROM fact_prix_commune_annee f
                      LEFT JOIN dim_commune d USING (code_commune) WHERE d.code_commune IS NULL""") == 0
    assert un(con, """SELECT count(*) FROM fact_evolution_commune f
                      LEFT JOIN dim_commune d USING (code_commune) WHERE d.code_commune IS NULL""") == 0
    # une seule ligne par commune et par année dans la table de faits
    assert un(con, """SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT code_commune, annee FROM fact_prix_commune_annee))
                      FROM fact_prix_commune_annee""") == 0
    # chaque commune a une région
    assert un(con, "SELECT count(*) FROM dim_commune WHERE nom_region IS NULL") == 0

def test_fact_vente_powerbi(con):
    tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
    if "fact_vente" not in tables:
        pytest.skip("Lancer d'abord src/07_export_fact_vente.py")
    # fact_vente = exactement les ventes à prix plausible
    assert un(con, "SELECT count(*) FROM fact_vente") == un(con, "SELECT count(*) FROM ventes_appartements WHERE prix_m2_plausible")
    assert un(con, "SELECT count(*) FROM fact_vente") == un(con, "SELECT sum(nb_ventes) FROM prix_commune_annee")
    assert un(con, """SELECT count(DISTINCT f.code_commune) FROM fact_vente f
                      LEFT JOIN dim_commune d USING (code_commune) WHERE d.code_commune IS NULL""") == 0
    # le drapeau commune_fiable est cohérent avec la table commune x année
    assert un(con, "SELECT count(*) FROM fact_vente WHERE commune_fiable") == un(
        con, "SELECT sum(nb_ventes) FROM prix_commune_annee WHERE fiable")