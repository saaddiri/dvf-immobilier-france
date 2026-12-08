"""Interface web du projet : prix médian au m² des appartements par commune (DVF 2021-2025).

Lancement : streamlit run app/app.py
Source : fichiers Parquet produits par le pipeline (data/processed/powerbi/).
"""
from pathlib import Path

import duckdb
import streamlit as st

DONNEES = Path(__file__).resolve().parent.parent / "data" / "processed" / "powerbi"
FICHIERS = ["fact_prix_national_annee", "fact_prix_commune_annee", "dim_commune"]

st.set_page_config(page_title="Prix immobilier DVF", page_icon="🏠", layout="wide")


def fmt(n: float) -> str:
    """3333.4 -> '3 333' (séparateur de milliers français)."""
    return f"{n:,.0f}".replace(",", " ")


@st.cache_data
def lire(sql: str):
    return duckdb.sql(sql).df()


manquants = [f for f in FICHIERS if not (DONNEES / f"{f}.parquet").exists()]
if manquants:
    st.error(f"Fichiers introuvables dans {DONNEES} : {', '.join(manquants)}. "
             "Lance d'abord le pipeline (scripts src/01 à src/07).")
    st.stop()

D = DONNEES.as_posix()
national = lire(f"SELECT annee, nb_ventes, prix_m2_median FROM '{D}/fact_prix_national_annee.parquet' ORDER BY annee")
prix = lire(f"""
    SELECT c.nom_commune || ' (' || c.code_departement || ')' AS commune,
           c.nom_departement AS departement, c.nom_region AS region,
           p.annee, p.nb_ventes, p.prix_m2_median, p.fiable
    FROM '{D}/fact_prix_commune_annee.parquet' p
    JOIN '{D}/dim_commune.parquet' c USING (code_commune)
    ORDER BY commune, annee
""")

st.title("Combien coûte un m² d'appartement en France ?")
st.caption("Ventes d'appartements DVF 2021-2025 (data.gouv.fr, Licence Ouverte 2.0). "
           "Indicateur : prix médian au m², calculé sur des ventes comparables (voir le README).")

premier, dernier = national.iloc[0], national.iloc[-1]
ecart = dernier.prix_m2_median - premier.prix_m2_median
evolution = (dernier.prix_m2_median / premier.prix_m2_median - 1) * 100
k1, k2, k3 = st.columns(3)
k1.metric(f"Prix médian France {int(dernier.annee)}", f"{fmt(dernier.prix_m2_median)} €/m²")
k2.metric(f"Ventes retenues {int(dernier.annee)}", fmt(dernier.nb_ventes))
k3.metric(f"Évolution {int(premier.annee)} → {int(dernier.annee)}",
          f"{ecart:+,.0f} €/m²".replace(",", " "), f"{evolution:+.1f} %".replace(".", ","))

choix = st.multiselect("Commune (2 maximum pour comparer)", sorted(prix.commune.unique()),
                       max_selections=2, placeholder="Tape le nom d'une commune")

if not choix:
    st.info("Choisis une commune pour voir l'évolution de son prix.")
    st.stop()

sel = prix[prix.commune.isin(choix)].copy()
sel["prix_m2_median"] = sel["prix_m2_median"].round(0).astype(int)

courbe = sel.pivot(index="annee", columns="commune", values="prix_m2_median")
courbe.index = courbe.index.astype(str)
st.line_chart(courbe, x_label="Année", y_label="€/m² (médiane)")

if not sel.fiable.all():
    st.warning("Certaines années sont peu fiables (moins de 20 ventes, ou une seule résidence "
               "représente plus de 30 % des ventes) : à interpréter avec prudence.")

st.dataframe(
    sel.rename(columns={"commune": "Commune", "departement": "Département", "region": "Région",
                        "annee": "Année", "nb_ventes": "Ventes", "prix_m2_median": "€/m² médian",
                        "fiable": "Fiable"}),
    hide_index=True,
)
