# Guide des exceptions et de l'alerte

Comment accepter un risque pour un temps limité, sans désactiver le contrôle de sécurité ? Et comment être prévenu quand le pipeline bloque ?

## 1. Pourquoi des exceptions ?

Une vulnérabilité critique qui a un correctif bloque le pipeline. Mais parfois, on ne peut pas corriger tout de suite : la mise à jour casse l'application, ou la fonction vulnérable n'est pas utilisée.

| Mauvaise solution | Bonne solution |
|---|---|
| Désactiver Trivy ou la règle : on ne voit plus **aucune** faille | Écrire une exception : elle vise **une** faille, dans **un** paquet, jusqu'à **une** date |

## 2. Écrire une exception

Les exceptions sont dans `exceptions.json`, à la racine du projet. Une liste vide (`[]`) veut dire « aucune exception » : c'est l'état normal.

```json
[
  {
    "cve": "CVE-2025-47273",
    "paquet": "setuptools",
    "justification": "Copie interne de pip, jamais utilisée par notre API",
    "responsable": "ouma",
    "expiration": "2027-01-29"
  }
]
```

| Champ | Question |
|---|---|
| `cve` et `paquet` | Quel risque, exactement ? |
| `justification` | Pourquoi l'accepte-t-on ? |
| `responsable` | Qui répond de cette décision ? |
| `expiration` | Jusqu'à quand ? (90 jours au maximum) |

Le fichier est dans Git : on sait qui a ajouté chaque exception, et quand.

## 3. Les règles

`scripts/gate.py` vérifie chaque exception.

| Situation | Décision |
|---|---|
| Exception complète et valable | La faille ne bloque plus, mais l'exception reste **visible** dans le résumé |
| Champ manquant, date illisible, ou durée de plus de 90 jours | Exception refusée : la faille bloque |
| Date dépassée | Exception refusée : la faille bloque **de nouveau**, automatiquement |
| Fichier absent ou illisible | `PANNE` : le pipeline bloque |
| Secret détecté | **Aucune exception possible** : un secret publié doit être révoqué |

## 4. Démonstration

**Contexte.** L'image n'a aucune vulnérabilité critique avec correctif. Pour l'essai, j'ai ajouté `HIGH` aux sévérités bloquantes, sur mon poste seulement. La faille CVE-2025-47273 de `setuptools` (HIGH, avec correctif) devient alors bloquante.

| Essai | Exception | Résultat | Code |
|---|---|---|---|
| 1 | Aucune | Bloqué | 1 |
| 2 | Valable jusqu'au 29/01/2027 | Passe | 0 |
| 3 | Expirée le 01/12/2026 | Bloqué | 1 |
| 4 | Aucune, règle normale (`CRITICAL`) | Passe | 0 |

### Essai 1 : sans exception, la faille bloque

![Sans exception : le pipeline est bloqué](docs/images/exceptions-0-sans-exception.png)

### Essai 2 : avec une exception valable, le pipeline passe

Le risque reste écrit dans le résumé, avec le responsable et la raison.

![Exception valable : le pipeline peut continuer](docs/images/exceptions-1-valable.png)

### Essai 3 : l'exception a expiré, la faille bloque de nouveau

Seule la date a changé. Personne n'a besoin de se souvenir de l'exception : la date fait le travail.

![Exception expirée : le pipeline est bloqué](docs/images/exceptions-2-expiree.png)

### Essai 4 : retour à la normale

La liste est vide et seules les critiques bloquent.

![Retour à la règle normale](docs/images/exceptions-3-retour-normal.png)

## 5. Tests automatiques

La porte de sécurité décide de tout, donc elle est testée elle aussi. `tests/test_gate.py` est lancé à chaque exécution du pipeline. Il contient 12 tests, qui s'ajoutent aux 9 tests de l'API :

![21 tests réussis](docs/images/exceptions-4-tests.png)

Pour les exceptions, ils vérifient que :

- une exception valable lève le blocage ;
- une exception expirée, trop longue, sans raison, sans responsable, avec une date illisible ou pour un autre paquet ne lève rien.

## 6. L'alerte automatique

Si un job échoue sur `main`, le pipeline crée une issue GitHub avec le numéro du commit et le lien vers les preuves. Si l'issue est déjà ouverte, il ajoute un commentaire : trop d'alertes, et plus personne ne les lit.

Seul le job « Alerte » a le droit d'écrire dans les issues (`issues: write`).

### Quand tout va bien : pas d'alerte

Exécution n° 13, sur `main`. Le job « Alerte » est grisé : il n'a pas été lancé.

![Exécution réussie, alerte non lancée](docs/images/alerte-1-run-vert.png)

### Quand la porte bloque : l'alerte part

Pour ne pas casser `main`, j'ai utilisé une branche `test/alerte`, jamais fusionnée. J'y ai rendu `exceptions.json` illisible. La porte s'est mise en `PANNE`, et l'alerte est partie ([exécution n° 14](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52840945816)).

![Porte bloquée, alerte envoyée](docs/images/alerte-2-run-bloque.png)

L'issue a été créée par `github-actions`, sans action de ma part :

![Issue créée automatiquement](docs/images/alerte-3-liste-issues.png)

![Contenu de l'issue, avec le lien vers les preuves](docs/images/alerte-4-issue.png)

Le titre dit « sur main » car l'alerte est prévue pour cette branche.

## 7. Avant d'ajouter une exception

1. La mise à jour est-elle vraiment impossible aujourd'hui ? Voir le [guide de remédiation](REMEDIATION.md).
2. La fonction vulnérable est-elle utilisée par l'application ?
3. Peut-on réduire le risque en attendant ?
4. Qui est responsable, et quelle est la date la plus proche possible ?

## 8. Questions fréquentes

**Que faire si une critique bloque la livraison, mais que la mise à jour casse l'application ?**
Écrire une exception, le temps de trouver la bonne solution. Pendant ce temps, réduire le risque, et préparer la correction avant la date d'expiration.

**Pourquoi une date d'expiration ?**
Une exception est temporaire par définition. Le problème doit être résolu, pas oublié. À la date prévue, la faille bloque de nouveau et oblige à prendre une décision.

**Comment changer la durée maximale, par exemple à 30 jours ?**
Une seule ligne de `scripts/gate.py` :

```python
DUREE_MAX = timedelta(days=30)
```

Les tests passent encore : leur exception valable dure 16 jours, donc moins de 30.

## 9. Limite

Une personne qui peut modifier `exceptions.json` peut accepter un risque seule. Dans une vraie équipe, je demanderais une validation par l'équipe sécurité avant la fusion (par exemple avec un fichier `CODEOWNERS` et une branche protégée).
