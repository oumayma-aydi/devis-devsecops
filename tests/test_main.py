"""Tests de l'API. TestClient appelle l'application sans démarrer de serveur."""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

# Une demande correcte, que chaque test peut modifier.
DEMANDE_VALIDE = {
    "age_conducteur": 40,
    "valeur_vehicule": 50_000,
    "formule": "tiers",
}


def test_health():
    reponse = client.get("/health")
    assert reponse.status_code == 200
    assert reponse.json() == {"status": "ok"}


def test_devis_valide():
    reponse = client.post("/devis", json=DEMANDE_VALIDE)
    assert reponse.status_code == 200
    # 50 000 x 2 % = 1 000
    assert reponse.json() == {
        "formule": "tiers",
        "prime_annuelle": 1000.0,
        "devise": "TND",
    }


# On teste les deux côtés de la limite : 24 ans (majoré) et 25 ans (normal).
@pytest.mark.parametrize("age, prime_attendue", [(24, 1500.0), (25, 1000.0)])
def test_majoration_jeune_conducteur(age, prime_attendue):
    reponse = client.post("/devis", json=DEMANDE_VALIDE | {"age_conducteur": age})
    assert reponse.json()["prime_annuelle"] == prime_attendue


# Chaque entrée invalide doit être refusée avec le code HTTP 422.
@pytest.mark.parametrize(
    "champ, valeur",
    [
        ("age_conducteur", 17),
        ("valeur_vehicule", 0),
        ("formule", "gratuite"),
        ("champ_inconnu", "test"),
    ],
)
def test_entree_invalide_refusee(champ, valeur):
    reponse = client.post("/devis", json=DEMANDE_VALIDE | {champ: valeur})
    assert reponse.status_code == 422




def test_formule_tiers_plus():
    reponse = client.post("/devis", json=DEMANDE_VALIDE | {"formule": "tiers_plus"})
    assert reponse.status_code == 200
    # 50 000 x 3 % = 1 500
    assert reponse.json()["prime_annuelle"] == 1500.0