"""Transforme les preuves archivées en tableaux CSV pour Grafana.

Entrée : audit/<commit>/<exécution>/ (copie du bucket S3)
Sortie : grafana/donnees/*.csv
"""

import csv
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ENTREE = Path("audit")
SORTIE = Path("grafana/donnees")


def est_intact(dossier):
    """Recalcule les empreintes SHA-256 et les compare à SHA256SUMS."""
    try:
        for ligne in (dossier / "SHA256SUMS").read_text().splitlines():
            attendue, nom = ligne.split(maxsplit=1)
            if hashlib.sha256((dossier / nom).read_bytes()).hexdigest() != attendue:
                return False
        return True
    except (OSError, ValueError):
        return False


def lire_controles(resume):
    """Lit les lignes du premier tableau de resume.md : contrôle, règle, résultat, détail."""
    controles = []
    for ligne in resume.split("## ")[0].splitlines():
        cellules = [c.strip(" *") for c in ligne.strip("|").split("|")]
        if len(cellules) == 4 and cellules[0] != "Contrôle" and "---" not in cellules[0]:
            controles.append(cellules)
    return controles


def compter_vulnerabilites(trivy):
    """Compte par sévérité, avec ou sans correctif."""
    compte = Counter()
    for cible in trivy.get("Results") or []:
        for v in cible.get("Vulnerabilities") or []:
            correctif = "oui" if v.get("FixedVersion") else "non"
            compte[v["Severity"], correctif] += 1
    return compte


def ecrire(nom, colonnes, lignes):
    with open(SORTIE / nom, "w", newline="") as fichier:
        tableau = csv.writer(fichier)
        tableau.writerow(colonnes)
        tableau.writerows(lignes)


def main():
    executions, controles, vulnerabilites = [], [], []

    for resume in sorted(ENTREE.glob("*/*/resume.md")):
        dossier = resume.parent
        commit, execution = dossier.parent.name[:7], dossier.name
        lignes = lire_controles(resume.read_text())
        bloque = any(resultat in ("BLOQUÉ", "PANNE") for _, _, resultat, _ in lignes)
        try:
            trivy = json.loads((dossier / "trivy.json").read_text())
            date = trivy["CreatedAt"]
        except (OSError, ValueError, KeyError):
            # Trivy en panne : on garde l'exécution, avec la date du fichier résumé.
            trivy = {}
            date = datetime.fromtimestamp(resume.stat().st_mtime, timezone.utc).isoformat()

        executions.append([
            date, commit, execution,
            "BLOQUÉ" if bloque else "ACCEPTÉ",
            "OK" if est_intact(dossier) else "MODIFIÉ",
        ])
        controles += [[execution, *ligne] for ligne in lignes]
        vulnerabilites += [
            [execution, severite, correctif, nombre]
            for (severite, correctif), nombre in compter_vulnerabilites(trivy).items()
        ]

    SORTIE.mkdir(parents=True, exist_ok=True)
    ecrire("executions.csv", ["date", "commit", "execution", "decision", "integrite"], executions)
    ecrire("controles.csv", ["execution", "controle", "regle", "resultat", "detail"], controles)
    ecrire("vulnerabilites.csv", ["execution", "severite", "correctif", "nombre"], vulnerabilites)
    print(f"{len(executions)} exécution(s) prête(s) pour Grafana.")


if __name__ == "__main__":
    main()
