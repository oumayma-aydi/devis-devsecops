"""Tests du script qui prépare les données de Grafana."""

import csv
import hashlib
import json

import pytest

from scripts import historique

RESUME = """# Résumé de sécurité

| Contrôle | Règle | Résultat | Détail |
|---|---|---|---|
| Secrets (Gitleaks) | Bloquant | **{etat}** | détail |

## Vulnérabilités par sévérité
"""
TRIVY = json.dumps({"CreatedAt": "2026-12-31T08:00:00Z", "Results": []})


@pytest.fixture
def lancer(tmp_path, monkeypatch):
    """Fabrique une fausse archive, lance le script et renvoie la ligne obtenue."""

    def _lancer(etat="OK", trivy=TRIVY, modifier=False):
        dossier = tmp_path / "audit" / "abcdef123" / "42-1"
        dossier.mkdir(parents=True)
        (dossier / "resume.md").write_text(RESUME.format(etat=etat))
        if trivy:
            (dossier / "trivy.json").write_text(trivy)
        empreintes = [
            f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}" for f in dossier.iterdir()
        ]
        (dossier / "SHA256SUMS").write_text("\n".join(empreintes))
        if modifier:
            (dossier / "resume.md").write_text(RESUME.format(etat=etat) + "ajout")

        monkeypatch.setattr(historique, "ENTREE", tmp_path / "audit")
        monkeypatch.setattr(historique, "SORTIE", tmp_path / "sortie")
        historique.main()
        with open(tmp_path / "sortie" / "executions.csv") as fichier:
            return next(csv.DictReader(fichier))

    return _lancer


def test_execution_acceptee(lancer):
    ligne = lancer()
    assert (ligne["commit"], ligne["decision"], ligne["integrite"]) == ("abcdef1", "ACCEPTÉ", "OK")


@pytest.mark.parametrize("etat", ["BLOQUÉ", "PANNE"])
def test_execution_bloquee(lancer, etat):
    assert lancer(etat=etat)["decision"] == "BLOQUÉ"


def test_preuve_modifiee_est_signalee(lancer):
    assert lancer(modifier=True)["integrite"] == "MODIFIÉ"


def test_rapport_trivy_absent_ne_cache_pas_l_execution(lancer):
    assert lancer(etat="PANNE", trivy=None)["decision"] == "BLOQUÉ"
