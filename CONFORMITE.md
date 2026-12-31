# Guide conformité : le tableau de bord Grafana

Les preuves de chaque exécution sont archivées dans S3, mais ce sont des fichiers JSON, longs à lire. Ce tableau de bord répond vite à une question : **est-ce que tout est en règle ?**

## 1. Ce qui se passe

```mermaid
flowchart LR
    S3[(Bucket S3<br/>preuves)] -->|copie| A[Dossier audit/]
    A --> H[historique.py<br/>recalcule les empreintes]
    H --> C[Fichiers CSV]
    C --> P[(PostgreSQL)]
    P --> G[Grafana<br/>localhost:3000]
```

| Fichier | Son rôle |
|---|---|
| [`scripts/historique.py`](scripts/historique.py) | Vérifie les preuves et écrit 3 tableaux CSV |
| [`compose.grafana.yaml`](compose.grafana.yaml) | Lance PostgreSQL et Grafana |
| [`grafana/tables.sql`](grafana/tables.sql) | Crée les tables, charge les CSV, et relie chaque contrôle à ISO 27001 et DORA |
| [`grafana/conformite.json`](grafana/conformite.json) | Décrit le tableau de bord |

Le tableau de bord est dans le dépôt, comme le reste du code : il se recrée à l'identique avec une commande.

## 2. Le résultat

![Tableau de bord : tout est conforme](docs/images/grafana-conforme.png)

| Bloc | Ce qu'il montre |
|---|---|
| Dernière décision | `ACCEPTÉ` ou `BLOQUÉ` |
| Exécutions archivées | Le nombre d'exécutions que je peux prouver |
| Preuves intactes | 100 % : aucun fichier modifié depuis le pipeline |
| Critiques avec correctif | La règle bloquante. Affiche `?` si le rapport Trivy manque |
| Contrôles | Le résumé de la dernière exécution, avec l'exigence ISO 27001 et DORA de chaque contrôle |
| Vulnérabilités | Le nombre par sévérité, pour chaque exécution |
| Historique | Un lien vers chaque exécution dans GitHub |

## 3. Le test : modifier une preuve

J'ai ajouté **un seul espace** à la fin d'un rapport, dans la copie sur mon poste.

![Ajout d'un espace dans un rapport, puis relance](docs/images/grafana-modifier-une-preuve.png)

![Tableau de bord : 75 % des preuves intactes, une ligne MODIFIÉ](docs/images/grafana-preuve-modifiee.png)

(Capture faite avant l'ajout des colonnes ISO 27001 et DORA.)

Le tableau passe à 75 %, et montre quelle exécution est touchée. La décision reste `ACCEPTÉ` : le pipeline avait bien accepté l'image, c'est la preuve qui a changé après.

## 4. Questions fréquentes

**Le pipeline vérifie déjà les empreintes avant l'envoi. Pourquoi les recalculer ?**
Le pipeline prouve que les fichiers étaient bons au moment de l'envoi. Ici, on vérifie qu'ils n'ont pas changé depuis.

**À qui sert ce tableau de bord ?**
À un responsable ou à un auditeur. Il voit la décision, les contrôles et l'état des preuves, sans lire de JSON.

**Il y a environ 250 vulnérabilités, et l'image est acceptée ?**
Oui. Le pipeline bloque seulement les vulnérabilités critiques qui ont un correctif, car on peut agir tout de suite. Les autres restent visibles et suivies.

**Et si un rapport manque ?**
L'exécution reste dans l'historique, et le tableau affiche `?` au lieu de `0`. Un `0` ferait croire que tout va bien.

## 5. La sécurité du tableau de bord

| Choix | Pourquoi |
|---|---|
| Grafana écoute sur `127.0.0.1` | Accessible seulement depuis mon poste |
| Aucun port ouvert pour PostgreSQL | Seul Grafana peut joindre la base |
| Rôle `lecteur`, avec `GRANT SELECT` seulement | Grafana peut lire, pas modifier |
| Formulaire de connexion désactivé | Le compte admin par défaut n'est pas utilisable |
| `audit/` et `grafana/donnees/` dans `.gitignore` | Ce sont des copies. L'original protégé est dans S3 |

## 6. L'ouvrir

D'abord, copier les preuves depuis S3 (dans AWS CloudShell), puis télécharger `audit.zip` et l'ouvrir à la racine du projet :

```bash
aws s3 cp s3://<nom-du-bucket>/preuves/ audit/ --recursive --quiet
zip -qr audit.zip audit
```

Ensuite, sur le poste :

```bash
python3 scripts/historique.py
docker compose -f compose.grafana.yaml up -d --wait
```

Ouvrir <http://localhost:3000/d/conformite?kiosk>.

Pour relire de nouvelles preuves, il faut effacer la base puis relancer : `docker compose -f compose.grafana.yaml down -v`.

## 7. Limites

- Les références ISO 27001 et DORA sont mon interprétation. Les points discutables sont dans le [README](README.md#correspondance-iso-27001-et-dora).
- La copie depuis S3 est manuelle : le tableau montre l'état au moment de la copie.
- Il montre seulement la branche `main`, acceptée ou bloquée. Les tests faits sur d'autres branches restent visibles dans GitHub Actions.
- Quelqu'un qui remplace un rapport **et** `SHA256SUMS` ne serait pas vu par le script. C'est pour cela que l'empreinte de `SHA256SUMS` est aussi écrite dans le résumé de l'exécution GitHub.
- La base n'a pas de mot de passe. C'est acceptable sur un réseau Docker interne avec des données recréées à chaque fois, pas en production.
