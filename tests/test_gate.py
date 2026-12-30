"""Tests de la porte de sécurité : on teste aussi le code qui décide."""

from datetime import date

import pytest

from scripts import gate

AUJOURDHUI = date(2026, 12, 30)

VULN = {
    "VulnerabilityID": "CVE-2099-0001",
    "PkgName": "exemple",
    "Severity": "CRITICAL",
    "FixedVersion": "2.0",
}

EXCEPTION = {
    "cve": "CVE-2099-0001",
    "paquet": "exemple",
    "justification": "Fonction vulnérable non utilisée",
    "responsable": "Équipe sécurité",
    "expiration": "2027-01-15",
}


def rapport(vuln):
    """Un petit rapport Trivy avec une seule vulnérabilité."""
    return {
        "Results": [
            {"Class": "os-pkgs"},
            {"Class": "lang-pkgs", "Vulnerabilities": [vuln]},
        ]
    }


@pytest.mark.parametrize(
    "changement, attendu",
    [
        ({}, "BLOQUÉ"),  # critique avec correctif
        ({"FixedVersion": ""}, "OK"),  # critique sans correctif
        ({"Severity": "HIGH"}, "OK"),  # pas critique
    ],
)
def test_regle_critique_avec_correctif(changement, attendu):
    etat, _ = gate.controler_image(rapport(VULN | changement), [], AUJOURDHUI)
    assert etat == attendu


def test_rapport_absent_est_une_panne():
    assert gate.controler_image(None, [], AUJOURDHUI)[0] == "PANNE"


def test_exception_valable_leve_le_blocage():
    assert gate.controler_image(rapport(VULN), [EXCEPTION], AUJOURDHUI)[0] == "OK"


@pytest.mark.parametrize(
    "changement",
    [
        {"expiration": "2026-12-29"},  # expirée hier
        {"expiration": "2028-01-01"},  # plus de 90 jours
        {"expiration": "bientôt"},  # date illisible
        {"justification": ""},  # sans raison
        {"responsable": ""},  # sans responsable
        {"paquet": "autre"},  # vise un autre paquet
    ],
)
def test_mauvaise_exception_ne_leve_rien(changement):
    exceptions = [EXCEPTION | changement]
    assert gate.controler_image(rapport(VULN), exceptions, AUJOURDHUI)[0] == "BLOQUÉ"


def test_un_secret_bloque_toujours():
    assert gate.controler_secrets([{"RuleID": "exemple"}])[0] == "BLOQUÉ"
