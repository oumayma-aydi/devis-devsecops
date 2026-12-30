# Guide de remédiation

Que faire quand le pipeline signale un problème ? Ce guide donne la méthode, puis un cas réel traité dans ce projet.

## 1. Lire l'alerte

Le résumé de l'exécution GitHub donne quatre informations. Exemple :

```text
CVE-2024-33663 : python-jose 3.3.0 (correctif : 3.4.0)
```

| Question | Réponse dans l'exemple |
|---|---|
| Quelle faille ? | CVE-2024-33663 |
| Où ? | `python-jose`, un paquet Python |
| Quelle version avons-nous ? | 3.3.0 |
| Un correctif existe-t-il ? | Oui, à partir de 3.4.0 |

Trivy ne devine pas le correctif. Il compare les paquets de l'image avec des fiches publiques, comme [GitHub Advisories](https://github.com/advisories). Il ne connaît donc pas les failles qui ne sont pas encore publiées.

## 2. Quelle action pour quel problème ?

| Problème | Le pipeline | Action |
|---|---|---|
| Secret détecté | Bloque | 1. **Révoquer** le secret tout de suite. 2. Vérifier s'il a été utilisé. 3. Le retirer du code. Le supprimer dans un nouveau commit ne suffit pas : il reste dans l'historique Git |
| Critique avec correctif, paquet Python | Bloque | Mettre à jour `requirements.in`, puis régénérer `requirements.txt` |
| Critique avec correctif, paquet Debian | Bloque | Mettre à jour l'image de base (`FROM`) et son digest |
| Critique sans correctif | Laisse passer, mais l'affiche | Vérifier si le composant est utilisé, réduire le risque ou remplacer le composant, noter un responsable et une date de révision |
| `PANNE` | Bloque | Lire les logs de l'outil. Ne jamais désactiver le contrôle |

## 3. Choisir la bonne version

Trivy donne la version **minimale** qui corrige la faille. Ce n'est pas toujours le meilleur choix.

| Étape | Où regarder | Commande |
|---|---|---|
| 1. Lister les versions | [PyPI](https://pypi.org), « Release history » | `pip index versions python-jose` |
| 2. Voir les dépendances | Le code du projet sur GitHub | `pip install --dry-run python-jose==3.5.0` |
| 3. Chercher leurs failles | [OSV.dev](https://osv.dev), GitHub Advisories | `pip-audit -r fichier.txt` |
| 4. Lire ce qui change | Le changelog, lien sur la page PyPI | |
| 5. Tester | Tests, build, analyse de l'image | `python -m pytest` |

Points d'attention :

- **Taille du saut** : dans `3.5.0`, un changement du premier chiffre peut casser du code. C'est une convention, pas une garantie.
- **Âge de la version** : une version publiée hier peut être instable ou piégée.
- **Urgence en production** : choisir le plus petit changement qui corrige.

Pour lancer ces commandes sans rien installer sur son poste :

```bash
docker run --rm -it python:3.14.11-slim-trixie bash
```

## 4. Cas réel : `python-jose`

Une version vulnérable a été ajoutée volontairement sur la branche `demo/vulnerabilite`, jamais fusionnée.

**Détection.** Trivy signale deux critiques. La porte bloque à cause de CVE-2024-33663, qui a un correctif.

![Exécution n° 8 bloquée par la porte de sécurité](docs/images/01-run-rouge.png)

![Résumé de sécurité avec une critique corrigeable](docs/images/02-resume-bloque.png)

**La faille.** `python-jose` 3.3.0 accepte une clé **publique** comme secret de signature. Comme tout le monde peut connaître cette clé, un attaquant peut fabriquer un faux jeton. La [fiche publique](https://github.com/advisories/GHSA-6c5p-j8vq-pqhj) indique les versions touchées et la version corrigée.

![Fiche GitHub Advisory de CVE-2024-33663](docs/images/03-fiche-cve.png)

**Comparaison des versions** (30 décembre 2026) :

| | 3.3.0 | 3.4.0 | 3.5.0 |
|---|---|---|---|
| Test qui reproduit la faille | Échoue | Passe | Passe |
| `pyasn1` installé | 0.6.5 | **0.4.8 (2019)** | 0.6.5 |
| Failles connues de `pyasn1` | 0 | **8** | 0 |
| Python annoncé, au maximum | 3.9 | 3.11 | 3.13 |

**Ce que les outils ont affiché.**

Versions disponibles, avec `pip index versions` :

![Liste des versions de python-jose](docs/images/04-versions.png)

Dépendances de chaque version, avec `pip install --dry-run` : 3.4.0 installe `pyasn1` 0.4.8, et 3.5.0 installe `pyasn1` 0.6.5.

![Dépendances installées avec 3.4.0 et 3.5.0](docs/images/05-dependances.png)

Failles connues, dépendances comprises, avec `pip-audit` :

![Résultat de pip-audit pour 3.4.0 et 3.5.0](docs/images/06-pip-audit.png)

| Paquet | Avec 3.4.0 | Avec 3.5.0 |
|---|---|---|
| `python-jose` | 1, sans correctif | 1, sans correctif |
| `pyasn1` | **8**, toutes corrigées dans 0.6.5 | 0 |
| `ecdsa` | 1, sans correctif | 1, sans correctif |
| **Total** | **10** | **2** |

`pip-audit` affiche 15 et 3 lignes, car il répète certaines failles. Le tableau compte chaque identifiant une seule fois.

**Décision : 3.5.0.** La version 3.4.0 corrige la faille, mais elle impose un ancien `pyasn1` qui en apporte 8 autres.

**Tests.** Le projet a deux groupes de tests :

| Fichier | Ce qu'il vérifie | Nombre |
|---|---|---|
| `tests/test_main.py` | L'API : `/health` et `/devis` | 9 |
| `tests/test_jose.py` (branche de démo) | La bibliothèque `python-jose` | 3 |

L'API n'utilise pas `python-jose`. Ses 9 tests passent donc même avec la version vulnérable : ils ne suffisent pas pour valider la mise à jour. Les 3 autres tests vérifient que :

1. un jeton normal fonctionne ;
2. un jeton signé avec un mauvais secret est refusé ;
3. une clé publique est refusée comme secret (c'est la faille : ce test échoue avec 3.3.0).

![Tests lancés avec les versions 3.3.0, 3.4.0 et 3.5.0](docs/images/07-tests.png)

**Risque restant.** Avec 3.5.0, deux failles n'ont pas de correctif : CVE-2026-85394 (`python-jose`) et CVE-2024-23342 (`ecdsa`, une dépendance). Dans un vrai projet, je remplacerais cette bibliothèque.

**Preuves.**

| Exécution | Commit | Version | Résultat |
|---|---|---|---|
| [n° 8](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52596330903) | `36c2270` | 3.3.0 | **Bloquée** : 1 critique avec correctif |
| [n° 9](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52797083831) | `7ee2392` | 3.5.0 | **Réussie** : 12 tests passés, aucune critique avec correctif |

![Exécution n° 9 réussie après la mise à jour](docs/images/08-run-vert.png)

## 5. Vérifier avant de fermer l'alerte

Ces cinq vérifications servent pour chaque remédiation. La dernière colonne donne le résultat pour `python-jose` 3.5.0.

| Vérification | Résultat pour `python-jose` |
|---|---|
| L'image a été reconstruite (Trivy analyse l'image, pas `requirements.txt`) | Oui, par l'exécution n° 9 |
| La faille a disparu | Oui, la porte ne bloque plus |
| La mise à jour n'apporte pas de nouvelle critique avec correctif | Oui, la porte est verte |
| Les tests passent | Oui, 12 sur 12 |
| Les risques restants sont notés | Oui : CVE-2026-85394 et CVE-2024-23342, sans correctif |
