"""Porte de sécurité : lit les rapports, écrit le résumé, puis décide.

Deux règles bloquantes seulement :
  1. un secret détecté (Gitleaks) ;
  2. une vulnérabilité CRITICAL qui a un correctif (Trivy).
Un rapport absent ou incomplet bloque aussi : pas de preuve = pas de passage.

Une exception écrite dans exceptions.json peut lever la règle 2, jamais la règle 1.
"""

import json
import os
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

DOSSIER = Path("reports")
SEVERITES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "NEGLIGIBLE", "UNKNOWN"]

# La règle n°2 tient dans cette ligne. Pour bloquer aussi les HIGH, ajouter "HIGH".
SEVERITES_BLOQUANTES = ["CRITICAL"]

FICHIER_EXCEPTIONS = Path("exceptions.json")
CHAMPS_EXCEPTION = ["cve", "paquet", "justification", "responsable", "expiration"]
DUREE_MAX = timedelta(days=90)


def lire(nom):
    """Renvoie le contenu du rapport, ou None s'il est absent ou illisible."""
    try:
        return json.loads((DOSSIER / nom).read_text())
    except (OSError, ValueError):
        return None


def controler_secrets(rapport):
    """Règle 1. Gitleaks écrit une liste : vide = aucun secret."""
    if not isinstance(rapport, list):
        return "PANNE", "rapport absent ou illisible"
    if rapport:
        return "BLOQUÉ", f"{len(rapport)} secret(s) détecté(s)"
    return "OK", "aucun secret"


def lister_vulnerabilites(rapport):
    """Met toutes les vulnérabilités de Trivy dans une seule liste."""
    vulnerabilites = []
    for cible in rapport["Results"]:
        vulnerabilites += cible.get("Vulnerabilities") or []
    return vulnerabilites


def analyse_complete(rapport):
    """Trivy doit avoir vu les paquets Debian ET les paquets Python."""
    if not isinstance(rapport, dict):
        return False
    classes = {cible.get("Class") for cible in rapport.get("Results") or []}
    return {"os-pkgs", "lang-pkgs"} <= classes


def est_bloquante(vuln):
    """Règle 2 : sévérité bloquante ET correctif disponible."""
    return vuln["Severity"] in SEVERITES_BLOQUANTES and bool(vuln.get("FixedVersion"))


def probleme_exception(exception, aujourdhui):
    """Renvoie la raison du refus, ou None si l'exception est valable."""
    for champ in CHAMPS_EXCEPTION:
        if not exception.get(champ):
            return f"champ manquant : {champ}"
    try:
        fin = date.fromisoformat(exception["expiration"])
    except (TypeError, ValueError):
        return "date illisible (format attendu : AAAA-MM-JJ)"
    if fin < aujourdhui:
        return "expirée"
    if fin > aujourdhui + DUREE_MAX:
        return f"trop longue (maximum {DUREE_MAX.days} jours)"
    return None


def est_acceptee(vuln, exceptions, aujourdhui):
    """Vrai si une exception valable vise cette CVE dans ce paquet."""
    return any(
        e.get("cve") == vuln["VulnerabilityID"]
        and e.get("paquet") == vuln["PkgName"]
        and probleme_exception(e, aujourdhui) is None
        for e in exceptions
    )


def lire_exceptions():
    """Renvoie la liste des exceptions, ou None si le fichier est absent ou illisible."""
    try:
        contenu = json.loads(FICHIER_EXCEPTIONS.read_text())
    except (OSError, ValueError):
        return None
    if isinstance(contenu, list) and all(isinstance(e, dict) for e in contenu):
        return contenu
    return None


def controler_exceptions(exceptions, aujourdhui):
    if exceptions is None:
        return "PANNE", "exceptions.json absent ou illisible"
    refusees = [e for e in exceptions if probleme_exception(e, aujourdhui)]
    return "INFO", f"{len(exceptions) - len(refusees)} valable(s), {len(refusees)} refusée(s)"


def controler_image(rapport, exceptions, aujourdhui):
    if not analyse_complete(rapport):
        return "PANNE", "rapport absent ou analyse incomplète"
    bloquantes = [
        v
        for v in lister_vulnerabilites(rapport)
        if est_bloquante(v) and not est_acceptee(v, exceptions, aujourdhui)
    ]
    if bloquantes:
        return "BLOQUÉ", f"{len(bloquantes)} vulnérabilité(s) bloquante(s) avec correctif"
    return "OK", "aucune vulnérabilité bloquante"


def controler_sbom(rapport):
    composants = rapport.get("components") if isinstance(rapport, dict) else None
    if not composants:
        return "PANNE", "SBOM absent ou vide"
    return "OK", "SBOM CycloneDX généré"


def controler_grype(rapport):
    """Informatif : ne bloque jamais, même en panne."""
    if not isinstance(rapport, dict):
        return "INFO", "rapport absent (Grype en panne)"
    return "INFO", f"{len(rapport['matches'])} résultat(s)"


def decrire_exceptions(exceptions, aujourdhui):
    """Une ligne par exception : elles restent visibles, même refusées."""
    lignes = []
    for e in exceptions:
        probleme = probleme_exception(e, aujourdhui)
        etat = f"REFUSÉE, {probleme}" if probleme else f"valable jusqu'au {e['expiration']}"
        lignes.append(
            f"- {e.get('cve', '?')} (`{e.get('paquet', '?')}`) : **{etat}**. "
            f"Responsable : {e.get('responsable', '?')}. "
            f"Raison : {e.get('justification', '?')}"
        )
    return lignes


def lister_conseils(semgrep, hadolint, checkov):
    """Une ligne par conseil : le fichier, la ligne, puis la règle."""
    conseils = []
    if isinstance(semgrep, dict):
        for r in semgrep["results"]:
            regle = r["check_id"].split(".")[-1]
            conseils.append(f"- `{r['path']}` ligne {r['start']['line']} : {regle}")
    if isinstance(hadolint, list):
        for r in hadolint:
            conseils.append(f"- `Dockerfile` ligne {r['line']} : {r['code']}, {r['message']}")
    if isinstance(checkov, dict) and "results" in checkov:
        for r in checkov["results"]["failed_checks"]:
            conseils.append(f"- `infra{r['file_path']}` : {r['check_id']}, {r['check_name']}")
    return conseils


def controler_semgrep(rapport):
    """Informatif : ne bloque jamais, même en panne."""
    if not isinstance(rapport, dict):
        return "INFO", "rapport absent (Semgrep en panne)"
    return "INFO", f"{len(rapport['results'])} conseil(s)"


def controler_hadolint(rapport):
    """Informatif : ne bloque jamais, même en panne."""
    if not isinstance(rapport, list):
        return "INFO", "rapport absent (Hadolint en panne)"
    return "INFO", f"{len(rapport)} conseil(s)"


def controler_checkov(rapport):
    """Informatif : ne bloque jamais, même en panne."""
    if not isinstance(rapport, dict) or "results" not in rapport:
        return "INFO", "rapport absent (Checkov en panne)"
    return "INFO", f"{len(rapport['results']['failed_checks'])} conseil(s)"


def ecrire_resume(controles, trivy, grype, conseils, exceptions):
    """Fabrique le résumé en Markdown."""
    lignes = [
        "# Résumé de sécurité",
        "",
        f"Commit : `{os.getenv('GITHUB_SHA', 'local')}` | "
        f"Exécution : `{os.getenv('GITHUB_RUN_ID', 'local')}`",
        "",
        "| Contrôle | Règle | Résultat | Détail |",
        "|---|---|---|---|",
    ]
    for nom, regle, (etat, detail) in controles:
        lignes.append(f"| {nom} | {regle} | **{etat}** | {detail} |")

    vulns = lister_vulnerabilites(trivy) if analyse_complete(trivy) else []
    avec = Counter(v["Severity"] for v in vulns if v.get("FixedVersion"))
    sans = Counter(v["Severity"] for v in vulns if not v.get("FixedVersion"))
    matches = grype["matches"] if isinstance(grype, dict) else []
    avis = Counter(m["vulnerability"]["severity"].upper() for m in matches)

    lignes += [
        "",
        "## Vulnérabilités par sévérité",
        "",
        "| Sévérité | Trivy, avec correctif | Trivy, sans correctif | Grype |",
        "|---|---|---|---|",
    ]
    # "?" si le rapport manque : zéro voudrait dire "rien trouvé", ce serait faux.
    trivy_ok = analyse_complete(trivy)
    grype_ok = isinstance(grype, dict)
    for s in SEVERITES:
        t_avec = avec[s] if trivy_ok else "?"
        t_sans = sans[s] if trivy_ok else "?"
        g = avis[s] if grype_ok else "?"
        lignes.append(f"| {s} | {t_avec} | {t_sans} | {g} |")

    lignes += ["", "## Vulnérabilités critiques (Trivy)", ""]
    critiques = [v for v in vulns if v["Severity"] == "CRITICAL"]
    if not trivy_ok:
        lignes.append("Inconnu : le rapport Trivy est absent ou incomplet.")
    elif not critiques:
        lignes.append("Aucune.")
    for v in critiques:
        correctif = v.get("FixedVersion") or "aucun correctif, à surveiller"
        lignes.append(
            f"- {v['VulnerabilityID']} : `{v['PkgName']}` "
            f"{v['InstalledVersion']} (correctif : {correctif})"
        )

    if exceptions:
        lignes += ["", "## Exceptions", ""] + exceptions
    if conseils:
        lignes += ["", "## Conseils sur le code", ""] + conseils
    return "\n".join(lignes) + "\n"


def main():
    gitleaks = lire("gitleaks.json")
    trivy = lire("trivy.json")
    sbom = lire("sbom.cdx.json")
    grype = lire("grype.json")
    semgrep = lire("semgrep.json")
    hadolint = lire("hadolint.json")
    checkov = lire("checkov.json")
    exceptions = lire_exceptions()
    aujourdhui = date.today()

    controles = [
        ("Secrets (Gitleaks)", "Bloquant", controler_secrets(gitleaks)),
        ("Vulnérabilités de l'image (Trivy)", "Bloquant",
         controler_image(trivy, exceptions or [], aujourdhui)),
        ("Exceptions", "Encadré", controler_exceptions(exceptions, aujourdhui)),
        ("Inventaire (Syft)", "Obligatoire", controler_sbom(sbom)),
        ("Second avis (Grype)", "Informatif", controler_grype(grype)),
        ("Code (Semgrep)", "Informatif", controler_semgrep(semgrep)),
        ("Dockerfile (Hadolint)", "Informatif", controler_hadolint(hadolint)),
        ("Infrastructure (Checkov)", "Informatif", controler_checkov(checkov)),
    ]

    resume = ecrire_resume(
        controles,
        trivy,
        grype,
        lister_conseils(semgrep, hadolint, checkov),
        decrire_exceptions(exceptions or [], aujourdhui),
    )
    print(resume)
    DOSSIER.mkdir(exist_ok=True)
    (DOSSIER / "resume.md").write_text(resume)

    # Code de sortie : 1 = le pipeline échoue, 0 = il passe.
    etats = [etat for _, _, (etat, _) in controles]
    if "BLOQUÉ" in etats or "PANNE" in etats:
        print("DÉCISION : le pipeline est bloqué.")
        return 1
    print("DÉCISION : le pipeline peut continuer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
