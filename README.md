# Devis en ligne : pipeline DevSecOps

Une petite API de devis d'assurance automobile, avec une chaîne de livraison sécurisée de bout en bout. À chaque push et à chaque pull request, le pipeline cherche des secrets, analyse l'image Docker, produit un inventaire des composants (SBOM) et conserve des preuves d'audit. Sur `main`, il signe aussi l'image et archive les preuves hors de GitHub.

🎥 **Vidéo de démonstration (moins de 5 minutes)** : https://drive.google.com/drive/folders/1cjs5GsR9cvRVo6WBy6giUKDlpoEykG_G?usp=sharing

## Le résultat en un coup d'œil

Ce tableau de bord Grafana rassemble les preuves de toutes les exécutions archivées. Il montre la dernière décision, l'état de chaque contrôle, les vulnérabilités par sévérité et les exigences ISO 27001 et DORA. Les détails sont dans [CONFORMITE.md](CONFORMITE.md).

![Tableau de bord Grafana avec les preuves de mes exécutions](docs/images/grafana-conforme.png)

| Envie de voir… | C'est ici |
|---|---|
| Un pipeline bloqué, puis corrigé | [Démonstration](#démonstration--du-rouge-au-vert) |
| Les règles et leur justification | [Règles de blocage](#règles-de-blocage) |
| Le lien avec les référentiels | [ISO 27001 et DORA](#correspondance-iso-27001-et-dora) |
| Les réponses aux trois questions | [Réponses](#réponses-aux-trois-questions) |
| Ce que j'ai appris, et comment je me suis organisée | [Mon apprentissage](#mon-apprentissage) et [Organisation](#organisation-et-planning) |

## Le pipeline

```mermaid
flowchart LR
    A[Push ou<br/>pull request] --> T[Tests Python]
    A --> G[Gitleaks<br/>secrets]
    A --> B[Image Docker<br/>construite une seule fois]
    A --> C[Semgrep, Hadolint, Checkov<br/>informatif]
    B --> TR[Trivy<br/>vulnérabilités]
    B --> S[Syft<br/>SBOM]
    S --> GR[Grype<br/>informatif]
    T --> P{Porte de sécurité<br/>gate.py}
    G --> P
    TR --> P
    S --> P
    GR -.-> P
    C -.-> P
    P -->|preuves, sur main| S3[(Archive S3)]
    P -->|accepté, sur main| COS[Publication GHCR<br/>et signature Cosign]
    P -->|bloqué, sur main| I[Issue GitHub]
    COS --> K[Kyverno<br/>vérifie la signature]
    S3 --> D[Tableau de bord<br/>Grafana]
    K --> F[Falco<br/>surveille l'exécution]
```

Kyverno, Falco et Grafana tournent sur mon poste. Kyverno protège le cluster Kubernetes, et Falco est testé avec Docker Compose. Tout le reste est lancé par GitHub Actions.

| Job | Rôle | Quand |
|---|---|---|
| `tests` | Vérifie que l'API et les scripts fonctionnent | Toujours |
| `secrets` | Gitleaks sur tout l'historique Git | Toujours |
| `image` | Build unique, health check, puis Trivy, Syft et Grype sur cette image | Toujours |
| `code` | Semgrep (code), Hadolint (Dockerfile), Checkov (Terraform) | Toujours |
| `porte` | Applique les règles, écrit le résumé et conserve les preuves | Toujours |
| `publier` | Publie et signe l'image **qui a été analysée** | Push sur `main`, si tout est vert |
| `archiver` | Copie les preuves dans S3, même après un blocage | `main` |
| `alerte` | Crée ou commente une issue | `main`, si un job échoue |

Voici une exécution réelle sur `main`, dans GitHub Actions. Tous les contrôles sont verts, donc l'image est publiée et les preuves sont archivées. Le job `alerte` est ignoré, car rien n'a échoué.

![Exécution n° 19 : les jobs du pipeline dans GitHub Actions](docs/images/archive-8-run.png)

## Les guides

Chaque partie a son guide, avec les explications, les captures et les tests.

| Guide | Contenu |
|---|---|
| [REMEDIATION.md](REMEDIATION.md) | Corriger une vulnérabilité : comparer les versions, tester, prouver |
| [EXCEPTIONS.md](EXCEPTIONS.md) | Accepter un risque pour une durée limitée, et être alerté |
| [SIGNATURE.md](SIGNATURE.md) | Signer l'image sans clé, avec Cosign |
| [ARCHIVE.md](ARCHIVE.md) | Archiver les preuves dans S3, sans mot de passe AWS |
| [KUBERNETES.md](KUBERNETES.md) | Refuser les images non signées, avec Kyverno |
| [FALCO.md](FALCO.md) | Détecter un programme anormal pendant l'exécution |
| [CONFORMITE.md](CONFORMITE.md) | Le tableau de bord Grafana |

## Lancer l'application

Prérequis : Docker avec Docker Compose.

```bash
docker compose up --build -d --wait
curl http://localhost:8000/health
curl -X POST http://localhost:8000/devis \
  -H "Content-Type: application/json" \
  -d '{"age_conducteur": 22, "valeur_vehicule": 50000, "formule": "tous_risques"}'
docker compose down
```

La documentation interactive est sur <http://localhost:8000/docs>.

## Lancer les contrôles

**Sur GitHub** : ils démarrent seuls à chaque push et à chaque pull request. Une analyse repart aussi chaque lundi, car une nouvelle faille peut sortir sans changement de code. Le résumé et les artefacts sont dans l'onglet **Actions**.

**Sur son poste**, avec les mêmes scripts (Docker, Bash et Python 3) :

```bash
docker compose build
./scripts/gitleaks.sh
./scripts/scan-image.sh
./scripts/analyse-code.sh
python3 scripts/gate.py
```

## Règles de blocage

| Contrôle | Règle | Pourquoi |
|---|---|---|
| Gitleaks | **Bloquant** : un secret détecté | Un secret poussé est considéré comme volé |
| Trivy | **Bloquant** : une vulnérabilité critique avec un correctif | L'équipe a une action claire : mettre à jour |
| Syft | Obligatoire : un SBOM à chaque build | Sans inventaire, impossible de savoir si une nouvelle faille nous concerne |
| Grype | Informatif | Second avis. Un seul outil décide, pour garder une règle claire |
| Semgrep, Hadolint, Checkov | Informatif | Des conseils sur le code, le Dockerfile et le Terraform |

- **Fail-closed** : si Gitleaks, Trivy ou Syft tombe en panne, le pipeline échoue. Pas de preuve, pas de passage. Ce n'est pas une troisième règle de sécurité : c'est ce qui rend les deux premières fiables.
- Les critiques **sans correctif** ne bloquent pas, mais restent visibles dans le résumé et dans le rapport complet.
- Une critique corrigeable peut être acceptée temporairement dans `exceptions.json`, avec une justification, un responsable et une date de fin (90 jours au maximum). Une exception expirée ou incomplète ne compte pas. Voir [EXCEPTIONS.md](EXCEPTIONS.md).
- Un échec des tests ou du build rend aussi le pipeline rouge, car il n'y a alors rien de valable à livrer.

## Preuves d'audit

L'artefact `preuves-audit` est conservé même quand le pipeline échoue. Il contient tous les rapports, le SBOM, le résumé et `SHA256SUMS`.

Pour vérifier que rien n'a changé depuis l'exécution :

```bash
sha256sum -c SHA256SUMS
```

**Limite** : celui qui peut modifier les rapports et `SHA256SUMS` peut tricher. C'est pourquoi une copie part dans S3, avec un rôle qui peut seulement **déposer** : ni lire, ni supprimer. L'empreinte de `SHA256SUMS` est aussi affichée dans le résumé de l'exécution.

## Correspondance ISO 27001 et DORA

« RTS » désigne le règlement délégué (UE) 2024/1774, qui complète DORA.

| Contrôle | ISO/IEC 27001:2022 (annexe A) | DORA | Preuve |
|---|---|---|---|
| Vulnérabilités de l'image (Trivy) | A.8.8 Gestion des vulnérabilités techniques | Art. 25(1) ; RTS art. 10 | `trivy.json` de chaque exécution |
| Secrets (Gitleaks) | A.5.17 Informations d'authentification | Art. 9(4)(d) | `gitleaks.json`, secrets masqués |
| Inventaire (Syft) | A.5.9 Inventaire des actifs ; A.5.21 Chaîne d'approvisionnement TIC | Art. 8 ; RTS art. 10 | `sbom.cdx.json` |
| Second avis (Grype) | A.8.8 | Art. 25(1) ; RTS art. 10 | `grype.json` |
| Porte de sécurité | A.8.29 Tests de sécurité ; A.8.32 Gestion des changements | Art. 9(4)(e) et (f) | Statut du pipeline, `resume.md` |
| Conteneur non root, permissions minimales | A.8.2 Droits d'accès privilégiés ; A.8.9 Gestion des configurations | Art. 9(4)(c) | `Dockerfile`, `compose.yaml`, `security.yml` |
| Exceptions datées | A.8.8 | RTS art. 3 : risques résiduels acceptés | `exceptions.json`, `resume.md` |
| Analyse du code (Semgrep) | A.8.28 Codage sécurisé | RTS art. 16(3) : revue du code source | `semgrep.json` |
| Dockerfile et Terraform (Hadolint, Checkov) | A.8.9 Gestion des configurations | RTS art. 11(2)(b) : configuration sécurisée de référence | `hadolint.json`, `checkov.json` |
| Signature (Cosign) et vérification (Kyverno) | A.8.19 Installation de logiciels ; A.5.21 | RTS art. 11(2)(c) : logiciels autorisés seulement | Signature publique, `k8s/regles.yaml` |
| Détection à l'exécution (Falco) | A.8.16 Activités de surveillance | Art. 10(1) : détecter les activités anormales | `falco/regles.yaml`, logs de Falco |
| Alerte automatique | A.8.16 Activités de surveillance | Art. 10(2) : alertes automatiques | Issue GitHub |
| Archivage S3 et empreintes | A.5.33 Protection des enregistrements | RTS art. 12(2)(d) : protection contre la modification et la suppression | Bucket S3, `SHA256SUMS` |

**Correspondances discutables**

- Aucun de ces textes ne cite un outil. Le lien entre un contrôle et une exigence est donc une interprétation.
- Le pipeline **contribue** à ces exigences, il ne rend pas conforme. Par exemple, Trivy couvre la détection, alors qu'A.8.8 demande aussi d'évaluer et de traiter.
- L'article 8 de DORA demande un inventaire des actifs TIC, mais ne cite pas le SBOM.
- A.5.28 (collecte de preuves) semble correspondre aux rapports, mais elle vise surtout les incidents de sécurité. A.5.33 paraît plus juste.
- L'article 12 du RTS parle des journaux (*logs*). Je l'applique aux rapports du pipeline, par analogie.
- L'article 10(2) vise les alertes d'incident. Un pipeline bloqué est plutôt un signal préventif.
- DORA contient aussi un article 25(2), plus strict : évaluer les vulnérabilités avant **chaque** déploiement. Il vise seulement deux acteurs des marchés financiers, les dépositaires centraux de titres et les contreparties centrales. Une compagnie d'assurance n'en fait pas partie, donc je cite l'article 25(1), qui la concerne.

## Mesures de sécurité

- **Image** : base `slim` fixée par digest, build en deux étapes, utilisateur 10001, aucun secret, `.dockerignore` en liste blanche.
- **Exécution** : système de fichiers en lecture seule, aucune capability Linux, `no-new-privileges`.
- **Pipeline** : aucune permission par défaut, puis le strict nécessaire pour chaque job. Actions épinglées par SHA de commit, outils épinglés par digest.
- **Aucun mot de passe durable** : l'accès à AWS et la signature utilisent une identité temporaire (OIDC), limitée à ce dépôt et à `main`.
- **Défense en profondeur** : le pipeline bloque, la signature prouve l'origine, Kyverno vérifie encore avant de lancer, et Falco surveille pendant l'exécution.
- **Outils d'analyse** : ils n'ont pas accès au socket Docker. Gitleaks et Syft n'ont pas de réseau. C'est une leçon de la compromission de Trivy en mars 2026.

## Démonstration : du rouge au vert

| Dépendance | Critique avec correctif | Critique sans correctif | Pipeline |
|---|---|---|---|
| `python-jose` 3.3.0 | 1 (CVE-2024-33663) | 1 (CVE-2026-85394) | Rouge |
| `python-jose` 3.5.0 | 0 | 1, toujours visible | Vert |

`python-jose` n'est pas utilisée par l'application. Elle existe seulement sur la branche `demo/vulnerabilite`, jamais fusionnée.

- [Exécution n° 8, bloquée](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52596330903)
- [Exécution n° 9, réussie](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52797083831)
- Vidéo : https://drive.google.com/drive/folders/1cjs5GsR9cvRVo6WBy6giUKDlpoEykG_G?usp=sharing

### Pourquoi `python-jose` 3.5.0 et pas 3.4.0 ?

La version 3.4.0 suffit pour corriger la faille, mais elle impose une ancienne version de `pyasn1`, qui a 8 failles connues. J'ai comparé les trois versions avec un test qui reproduit la faille :

| | 3.3.0 | 3.4.0 | 3.5.0 |
|---|---|---|---|
| Test de sécurité (CVE-2024-33663) | Échoue | Passe | Passe |
| Version de `pyasn1` installée | 0.6.5 | **0.4.8 (2019)** | 0.6.5 |
| Failles connues de `pyasn1` ([PyPI](https://pypi.org/project/pyasn1/), 29/12/2026) | 0 | **8** | 0 |
| Python annoncé par la bibliothèque | 3.9 au maximum | 3.11 au maximum | 3.13 au maximum |
| CVE-2026-85394, sans correctif | Touchée | Touchée | Touchée |

La version 3.5.0 corrige la faille sans en ajouter d'autres. Il reste CVE-2026-85394, sans correctif : je penserais à remplacer cette bibliothèque.

👉 **La méthode complète, avec les captures et les tests, est dans [REMEDIATION.md](REMEDIATION.md).**

## Réponses aux trois questions

### 1. Pourquoi bloquer uniquement les critiques avec correctif ? Que faire sans correctif ?

**Pourquoi seulement celles-là ?** Parce qu'un blocage doit mener à une action. Si un correctif existe, l'équipe peut mettre à jour et débloquer le pipeline. S'il n'existe pas, bloquer arrête toutes les livraisons sans rendre l'application plus sûre, et l'équipe finit par contourner le contrôle.

**Que faire d'une critique sans correctif ?** Elle ne bloque pas, mais elle n'est jamais cachée : elle reste dans le rapport complet et dans le résumé. Ensuite :

1. je vérifie si l'application utilise vraiment le composant et si la faille est exploitable ;
2. je réduis le risque : retirer le composant, changer d'image de base, ou m'appuyer sur les protections en place (utilisateur non root, lecture seule, aucune capacité Linux). Je teste ce changement avant, pour ne pas casser le code de l'équipe ni interrompre son travail ;
3. je note la décision, avec un responsable et une date de révision ;
4. je relance l'analyse régulièrement : dès qu'un correctif sort, la règle bloque et il faut mettre à jour.

**Exemple dans ce projet** : Grype classe deux failles de `perl-base` en Critical, sans correctif. Elles sont visibles dans le résumé, mais elles ne bloquent pas.

### 2. À quoi servent Trivy, Syft et Grype, et en quoi se recoupent-ils ?

- **Syft** fait l'inventaire de l'image (le SBOM). Il ne cherche pas de vulnérabilité.
- **Trivy** cherche les vulnérabilités de l'image. C'est son rapport qui sert à bloquer.
- **Grype** cherche les vulnérabilités à partir du SBOM de Syft. Il donne un second avis, sans bloquer.

Ils se recoupent sur deux points : Trivy sait aussi faire un inventaire, et Trivy et Grype cherchent tous les deux des vulnérabilités. Mais leurs résultats diffèrent, et ce projet le montre (analyse du 29 décembre 2026) :

| Observation | Trivy | Grype |
|---|---|---|
| CVE-2026-151128 et CVE-2026-151129 (`perl-base`, sans correctif) | MEDIUM | Critical |
| `setuptools` 70.3.0, caché dans `pip` | Signalé | Non signalé |
| 9 vulnérabilités corrigeables de Python 3.14.11 | Non signalées | Signalées |

Aucun outil ne voit tout. Je garde donc les deux avis, mais un seul décide, pour que la règle reste claire.

### 3. Comment le SBOM aide-t-il face à une faille comme Log4Shell ?

Avec Log4Shell, la faille était très grave, mais il y avait un autre problème : beaucoup d'entreprises **ne savaient pas** si elles utilisaient Log4j. Et si oui, elles ne savaient pas où, ni dans quelle version. Log4j était souvent caché dans une autre bibliothèque ou dans un logiciel acheté. Avant de corriger, il fallait donc chercher partout, pendant que les attaques avaient déjà commencé.

C'est là que le SBOM est important : l'inventaire existe **avant** la faille. Il permet de répondre vite à la question « est-ce que ce composant est dans notre application, et dans quelle version ? », même s'il est arrivé indirectement. Deux exemples dans ce projet :

- `starlette` 1.11.1 : je ne l'ai pas demandée, c'est FastAPI qui l'installe.
- `openssl` 3.5.10 : il est absent de `requirements.txt`, car il vient de l'image Debian. Seul le SBOM le montre.

```bash
grep -o 'pkg:deb/debian/openssl@[^?"]*' sbom.cdx.json | sort -u
```

Si une faille critique sort demain :

1. je cherche le composant et sa version dans les SBOM conservés ;
2. je relance Grype sur ces SBOM avec une base à jour, sans avoir besoin des anciennes images ;
3. si une version est touchée, je mets à jour `requirements.txt` ou l'image de base, puis je relance le pipeline.

**Limite** : le SBOM dit qu'un composant est présent, pas que la faille est exploitable. Il faut encore vérifier si l'application l'utilise.

## Problèmes rencontrés et corrigés

### Pipeline et outils

| Problème | Cause | Solution |
|---|---|---|
| Après un changement de port, l'API répondait mais Docker l'affichait `unhealthy` | Le `HEALTHCHECK` du `Dockerfile` vérifiait encore l'ancien port | Changer aussi le contrôle. `unhealthy` ne veut pas toujours dire que l'application est en panne |
| Un faux secret supprimé bloquait toujours le pipeline (test, sur une branche jamais fusionnée) | Gitleaks lit tout l'historique : le secret reste dans l'ancien commit | Comportement voulu. Un vrai secret doit d'abord être **révoqué**, car le supprimer du fichier ne suffit pas |
| Gitleaks peut annoncer « no leaks found » alors que Git a échoué | Il renvoie 0 même s'il n'a lu aucun commit | `scripts/gitleaks.sh` vérifie aussi les logs et refuse un historique incomplet |
| Grype échouait sur mon poste : `database or disk is full` | `/tmp` est en mémoire vive (5,8 Go), trop petit pour sa base de vulnérabilités | Le dossier temporaire est créé dans `/var/tmp`, sur le disque |
| Sans rapport Trivy, le résumé affichait « 0 » critique. La porte bloquait bien, mais le résumé était trompeur | Un rapport absent était compté comme une liste vide | Le résumé affiche maintenant « ? » : **zéro et inconnu sont deux choses différentes** |
| La première version corrigée de `python-jose` (3.4.0) apportait 8 nouvelles failles | Elle impose une ancienne version de `pyasn1` | Comparer et tester les versions, puis choisir 3.5.0 (voir [REMEDIATION.md](REMEDIATION.md)) |

### Cloud et Kubernetes

| Problème | Cause | Solution |
|---|---|---|
| Ma simulation des droits AWS refusait tout, alors que le pipeline venait de déposer 11 fichiers | La simulation n'indiquait pas de région, et AWS refuse les autres régions sur ce compte | Ajouter la région : c'était le test qui était faux (voir [ARCHIVE.md](ARCHIVE.md#un-problème-rencontré)) |
| La création du cluster a échoué : `etcdserver: request timed out` | Cause probable : le disque, occupé par un gros téléchargement. Mémoire et processeur étaient suffisants | La même commande a réussi au deuxième essai (voir [KUBERNETES.md](KUBERNETES.md#7-un-problème-rencontré)) |
| L'image de Falco ne se téléchargeait pas : `TLS handshake timeout` | Connexion lente vers Docker Hub, pas une erreur dans le code | Lire le message avant de modifier quoi que ce soit, puis réessayer |

## Mon apprentissage

### Ce que je savais déjà

J'avais déjà les bases du DevOps et du DevSecOps grâce à **CloudShield**, mon projet de fin d'année (novembre 2025 à avril 2026) :

- un pipeline GitHub Actions avec Semgrep, Snyk, Checkov, Trivy et OWASP ZAP sur OWASP Juice Shop, avec des portes bloquantes ;
- le durcissement de Kubernetes (non root, capabilities supprimées), avec des exceptions de risque documentées et datées ;
- des Actions épinglées par SHA, un SBOM avec Syft, et des rapports conservés comme preuves ;
- la signature avec Cosign et le contrôle avec Kyverno, dans la deuxième version.

Ce projet était surtout orienté vers la **détection** : quelles sont les couches d'attaque, quels outils choisir, comment les comparer et les installer. J'avais moins travaillé l'analyse et la remédiation.

### Ce que j'ai appris

Je voulais donc apprendre à **penser comme une ingénieure DevSecOps**. J'ai fait ce projet comme si de vraies équipes travaillaient sur l'application, et comme si je devais décider pour elles.

- **Tout sécuriser, pas seulement le code** : l'image, les dépendances, le pipeline lui-même, l'infrastructure et l'exécution.
- **Ne pas gêner l'équipe DevOps** : elle livre en continu. Un blocage doit donc être rare, justifié et suivi d'une action claire.
- **Corriger sans casser** : ne pas changer une version trop vite, comparer, tester, puis choisir. Avec `python-jose`, la première version corrigée n'était pas la meilleure.
- **Vérifier les contrôles eux-mêmes** : un pipeline vert ne prouve rien si l'outil n'a rien analysé. J'ai donc testé chaque contrôle avec un cas qui doit échouer.
- **Garder des preuves** : une décision doit pouvoir être expliquée et vérifiée plus tard.

### Les difficultés

- **Décider, plus que détecter.** Un outil donne une longue liste. Il faut ensuite choisir quoi corriger, quoi accepter, et pourquoi.
- **Trouver la vraie cause d'une panne.** Grype manquait de place dans `/tmp`, et ma simulation AWS était fausse alors que les droits étaient bons. J'ai appris à lire l'erreur et à chercher la cause, au lieu de désactiver le contrôle.
- **L'accès à AWS sans mot de passe (OIDC)** : comprendre qui donne l'identité, qui la vérifie, et ce que le rôle a le droit de faire.
- **Relier un contrôle à ISO 27001 ou à DORA.** Les textes ne citent aucun outil, donc il faut interpréter, et savoir dire quand le lien est discutable.

### Ce que je veux approfondir pendant le stage

- **La conformité en pratique.** J'ai fait des recherches sur ISO 27001 et DORA. Mais les respecter pendant qu'on travaille est beaucoup plus difficile que connaître leurs exigences.
- **Le raisonnement d'une ingénieure DevSecOps.** Apprendre un outil et l'installer n'est pas le plus difficile. Le plus difficile est le savoir tacite : les réflexes et le jugement qui viennent avec l'expérience, au contact d'une équipe.

## Organisation et planning

J'ai reçu l'énoncé le 22 décembre. J'ai suivi trois règles : **le socle obligatoire avant les bonus**, une seule étape à la fois, et pas de nouvelle étape avant d'avoir testé et compris la précédente.

| Quand | Travail | Type |
|---|---|---|
| Avant le 26 décembre | Comprendre le sujet et les notions, préparer l'architecture | Préparation |
| 26 et 27 décembre | API, tests, `Dockerfile`, Docker Compose | Socle |
| 28 décembre | Pipeline GitHub Actions et Gitleaks, test avec un faux secret | Socle |
| 29 décembre | Trivy, Syft, Grype, porte de sécurité, preuves, pipeline rouge | Socle |
| 30 décembre | Remédiation et pipeline vert, Semgrep, Hadolint, exceptions, alerte, signature | Socle, puis bonus |
| Nuit du 30 au 31 | Archivage S3 avec Terraform, Kubernetes et Kyverno, Grafana | Bonus |
| 31 décembre | Falco, README, vidéo et envoi | Bonus et livraison |

Chaque étape suivait le même cycle : comprendre l'objectif, écrire le code, tester un cas qui passe **et** un cas qui échoue, commiter, puis écrire le guide. J'avais aussi décidé à l'avance quels bonus abandonner si le temps manquait, pour protéger le socle.

## Perspectives futures

Les limites de chaque partie sont dans les guides. Voici ce que j'ajouterais ensuite :

| Idée | Pourquoi |
|---|---|
| **Un inventaire central des SBOM**, avec OWASP Dependency-Track | Avec plusieurs applications, savoir en quelques minutes laquelle contient un composant comme Log4j |
| **Un mode observation** pour chaque nouvelle règle | L'équipe voit les résultats pendant quelques semaines avant que la règle bloque. Pas de surprise, pas d'interruption |
| **Des mises à jour automatiques en petites pull requests**, avec Renovate ou Dependabot, et un délai de quelques jours | Rester à jour sans gros changement, et éviter une version piratée qui vient de sortir |
| **Prioriser selon le risque réel**, avec EPSS et la liste KEV de la CISA | La sévérité seule ne dit pas si une faille est vraiment utilisée par des attaquants |
| **Un test dynamique (DAST)** avec OWASP ZAP | Attaquer l'API en marche, pour trouver ce que l'analyse du code ne voit pas |
| **Une provenance signée (SLSA)** | Prouver aussi à partir de quel commit et comment l'image a été construite |
| **Un déploiement GitOps**, avec Argo CD | Chaque changement passe par Git, avec un retour en arrière simple |
| **Un workflow réutilisable** | Donner le même pipeline à plusieurs équipes, sans copier le code |

## Utilisation de l'IA

J'ai utilisé **Claude (Anthropic)** de trois façons. **Il n'avait aucun accès à mon travail** : ni à mon dépôt, ni à mon poste, ni à mon compte AWS. C'est moi qui ai ajouté chaque fichier, lancé chaque commande et vérifié chaque résultat.

### 1. Comme source de recherche

J'ai voulu comprendre les notions avant de penser au code. J'ai aussi étudié ce qui peut me préparer au métier d'ingénieure DevSecOps, que je souhaite exercer, et au PFE de pré-embauche pour lequel je postule chez Tendanz :

| Thème | Ce que j'ai étudié |
|---|---|
| Le vocabulaire des vulnérabilités | La différence entre CVE (une faille précise), CWE (une catégorie de faiblesse), CVSS (la gravité), EPSS (la probabilité d'exploitation) et KEV (les failles vraiment exploitées) |
| L'analyse des résultats | Zero-day, faux positif, VEX, et la différence entre gravité et risque |
| Les couches à protéger | Code, dépendances, image, pipeline, registre, cluster, exécution et cloud |
| Les grandes attaques connues | Log4Shell, SolarWinds, xz Utils et la compromission de Trivy en mars 2026, avec la leçon de chacune |
| Les outils | Le rôle de chaque outil et ses concurrents |
| La conformité | ISO 27001 et DORA : leur logique, leurs exigences, et leur lien avec un pipeline |

### 2. Comme assistant de code

Une fois l'architecture préparée, Claude était mon assistant de codage. Il m'a accompagné dans le développement en m'aidant à rédiger le code, tout en m'expliquant son fonctionnement, ligne par ligne, ainsi que les possibilités de modification. Je ne passais à l'étape suivante qu'après avoir bien assimilé le code et être capable de l'adapter de manière autonome si les exigences de l'énoncé venaient à changer.

### 3. Comme mentor

Après chaque étape, je devais répondre à des questions de raisonnement et modifier le code moi-même, avant de passer à la suite.

### Les décisions sont les miennes

Je n'accepte pas une proposition sans comprendre le contexte : ce que je dois savoir, où trouver l'information, et comment la vérifier. Le meilleur exemple est le choix de la version de `python-jose`. J'ai demandé des arguments et des tests avant de corriger, et la démarche est dans [REMEDIATION.md](REMEDIATION.md).

Mon but était d'utiliser l'IA pour acquérir les compétences et les réflexes du métier, pas pour les remplacer.
