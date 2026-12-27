"""API de devis d'assurance automobile (application de démonstration)."""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI(title="API Devis", version="0.1.0")

# Tarifs fictifs : prime annuelle = valeur du véhicule x taux de la formule.
TAUX = {"tiers": 0.02, "tiers_plus": 0.03, "tous_risques": 0.05}

# Un conducteur de moins de 25 ans paie 50 % de plus.
AGE_JEUNE_CONDUCTEUR = 25
MAJORATION_JEUNE = 1.5


class DemandeDevis(BaseModel):
    """Ce que le client envoie. Pydantic refuse toute valeur hors limites."""

    # Un champ inconnu est refusé au lieu d'être ignoré en silence.
    model_config = ConfigDict(extra="forbid")

    age_conducteur: int = Field(ge=18, le=99)
    valeur_vehicule: int = Field(gt=0, le=500_000)
    formule: Literal["tiers", "tiers_plus", "tous_risques"]


class Devis(BaseModel):
    """Ce que l'API répond."""

    formule: str
    prime_annuelle: float
    devise: str = "TND"


def calculer_prime(demande: DemandeDevis) -> float:
    """Calcul séparé de la route HTTP : plus facile à lire et à modifier."""
    prime = demande.valeur_vehicule * TAUX[demande.formule]
    if demande.age_conducteur < AGE_JEUNE_CONDUCTEUR:
        prime = prime * MAJORATION_JEUNE
    return round(prime, 2)


@app.get("/health")
def health() -> dict[str, str]:
    """Dit si l'application répond. Servira au HEALTHCHECK Docker."""
    return {"status": "ok"}


@app.post("/devis")
def creer_devis(demande: DemandeDevis) -> Devis:
    """Calcule un devis. Rien n'est enregistré."""
    return Devis(formule=demande.formule, prime_annuelle=calculer_prime(demande))
