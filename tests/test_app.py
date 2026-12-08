"""Tests de l'interface web (Streamlit AppTest) sur les fichiers Parquet du pipeline."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parent.parent / "app" / "app.py"
DONNEES = APP.parent.parent / "data" / "processed" / "powerbi"
pytestmark = pytest.mark.skipif(not (DONNEES / "dim_commune.parquet").exists(),
                                reason="pipeline non lancé (Parquet absents)")


def lancer():
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    return at


def test_app_demarre_et_affiche_le_national():
    at = lancer()
    assert len(at.metric) == 3
    assert at.metric[0].value.endswith("€/m²")


def test_app_comparaison_de_deux_communes():
    at = lancer()
    options = at.multiselect[0].options
    at.multiselect[0].select(options[0]).select(options[1]).run()
    assert not at.exception
    tableau = at.dataframe[0].value
    assert set(tableau["Commune"]) == {options[0], options[1]}
    assert tableau["€/m² médian"].min() > 0
