# Guide de l'archivage des preuves

Comment garder les preuves de sécurité hors de GitHub, sans donner de mot de passe AWS au pipeline ?

## 1. Pourquoi archiver ?

GitHub supprime les artefacts après 90 jours par défaut. Et si le dépôt est supprimé, les preuves partent avec. Un auditeur peut pourtant les demander bien plus tard.

Le pipeline envoie donc une copie dans un **bucket S3** : un espace de stockage privé chez AWS.

## 2. Entrer chez AWS sans mot de passe

Un mot de passe AWS gardé dans GitHub pourrait être volé. À la place, le job demande un accès temporaire avec **OIDC** (OpenID Connect) :

```mermaid
sequenceDiagram
    participant J as Job « archiver »
    participant G as GitHub (OIDC)
    participant A as AWS (IAM / STS)
    participant S as Bucket S3

    J->>G: 1. Demande un jeton d'identité
    G-->>J: 2. Jeton signé : dépôt + branche main
    J->>A: 3. Envoie le jeton et le nom du rôle
    A->>A: 4. Vérifie la signature, le dépôt et la branche
    alt Identité correcte
        A-->>J: 5. Accès temporaire (15 minutes)
        J->>S: 6. Dépose les preuves (s3:PutObject)
    else Autre dépôt ou autre branche
        A-->>J: Accès refusé
    end
```

| Étape | Ce qui se passe | Où c'est écrit |
|---|---|---|
| 1 et 2 | GitHub signe un jeton qui dit quel dépôt et quelle branche lancent le job | `id-token: write` dans `security.yml` |
| 3 | Le job demande le rôle `github-archive-preuves` | `role-to-assume` dans `security.yml` |
| 4 | AWS compare l'identité avec la seule valeur autorisée | La condition `sub` dans `infra/main.tf` |
| 5 | L'accès expire seul après 15 minutes | `role-duration-seconds: 900` |
| 6 | Le rôle permet seulement de déposer | `s3:PutObject` dans `infra/main.tf` |

Il n'y a donc aucun mot de passe AWS dans GitHub.

### Le nom exact du dépôt

Pour les dépôts créés après le 15 juillet 2026, GitHub ajoute des numéros dans l'identité. Un nom de compte peut être repris par quelqu'un d'autre, pas un numéro. Je ne les ai pas devinés : un petit workflow, sur une branche de test jamais fusionnée, a lu l'identité dans le jeton.

![L'identité lue par un workflow de test](docs/images/archive-1-identite.png)

## 3. Créer le bucket avec Terraform

L'infrastructure est écrite dans [`infra/main.tf`](infra/main.tf). On peut la relire, la garder dans Git et la refaire à l'identique.

| Élément | Pourquoi |
|---|---|
| Bucket S3 | Ranger les preuves |
| Accès public bloqué | Fermé à Internet, même en cas d'erreur |
| Versions activées | Un fichier remplacé garde son ancienne version |
| Chiffrement AES-256 | Fichiers illisibles si un disque est volé |
| Suppression après un an | Limiter le coût |
| Fournisseur OIDC | AWS accepte les jetons signés par GitHub |
| Rôle | **Qui** : seulement ce dépôt, sur `main` |
| Droit du rôle | **Quoi** : seulement `s3:PutObject`, déposer |

J'ai lancé Terraform dans **AWS CloudShell**, un terminal déjà connecté au compte. Il n'y a donc aucune clé AWS à créer ni à garder.

`terraform plan` montre ce qui sera créé, avant de toucher à quoi que ce soit. Ici, le blocage de l'accès public :

![Extrait du plan : accès public bloqué](docs/images/archive-2-plan-prive.png)

`terraform apply` crée les 8 éléments :

![8 éléments créés](docs/images/archive-3-apply.png)

Un nouveau `plan` vérifie que AWS est identique au fichier. Il montrerait aussi une modification faite à la main :

![Aucun écart entre AWS et le fichier](docs/images/archive-4-no-changes.png)

## 4. Relier GitHub au bucket

![Les variables du dépôt](docs/images/archive-6-variables.png)

![Le secret du dépôt](docs/images/archive-7-secret.png)

`AWS_ROLE_ARN` n'est pas un mot de passe : sans un jeton signé pour ce dépôt, il ne donne aucun accès. Il est rangé dans les secrets pour cacher le numéro du compte AWS dans les logs.

## 5. Le job d'archivage

Le job `archiver` récupère les preuves, vérifie leurs empreintes, demande un accès temporaire, puis dépose les fichiers.

Il démarre **même si la porte de sécurité a bloqué** : un refus est aussi une preuve. Chaque exécution a son dossier, `preuves/<commit>/<exécution>/`, donc rien n'est écrasé. Si l'archivage échoue sur `main`, une alerte est créée.

[Exécution n° 19](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52865064105) :

![Les jobs du pipeline](docs/images/archive-8-run.png)

![Les fichiers envoyés dans S3](docs/images/archive-10-envoi.png)

Les 11 fichiers sont dans le bucket :

![Le bucket S3](docs/images/archive-11-coffre.png)

![Les 11 fichiers archivés](docs/images/archive-12-fichiers.png)

## 6. Vérifier

### Les preuves n'ont pas changé

Je les ai récupérées depuis S3, comme un auditeur, puis j'ai vérifié leurs empreintes :

![Empreintes identiques](docs/images/archive-13-audit.png)

### Le pipeline ne peut ni lire, ni supprimer

J'ai demandé à AWS ce que le rôle a le droit de faire, avec `simulate-principal-policy` :

![Déposer : autorisé. Lire et supprimer : refusé](docs/images/archive-14-droits.png)

Même un pipeline piraté ne peut pas supprimer les anciennes preuves.

### Un problème rencontré

Ma première simulation refusait tout, même le dépôt :

![Première simulation : tout est refusé](docs/images/archive-15-simulation-sans-region.png)

Pourtant, le pipeline venait de déposer 11 fichiers. C'était donc le test qui était faux.

- **L'indice** : `explicitDeny` veut dire qu'une règle dit clairement non. Mon fichier Terraform n'en contient aucune.
- **La cause** : AWS applique [ses propres règles](https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.md) à ce type de compte. L'une d'elles refuse les autres régions, et ma simulation n'indiquait pas de région.
- **La correction** : ajouter la région `eu-north-1` à la simulation.

## 7. Checkov

**Checkov** relit le Terraform à chaque exécution. Il est informatif. Il donne 4 conseils, que je n'ai pas cachés :

| Conseil | Ma décision |
|---|---|
| Noter chaque accès au bucket | Utile en production. Ici, le pipeline a un seul rôle, qui peut seulement déposer |
| Prévenir à chaque dépôt | Pas utile : rien ne doit réagir à un dépôt |
| Copier dans une autre région | Coûte plus cher, et ce compte AWS n'a qu'une région |
| Chiffrer avec une clé KMS | Déjà chiffré en AES-256. Une clé personnelle donne plus de contrôle, mais elle est payante |

## 8. Limites

- L'administrateur du compte AWS peut encore supprimer les preuves. En production, **S3 Object Lock** les rendrait impossibles à supprimer pendant une durée choisie.
- Les preuves sont gardées un an. La vraie durée dépend des règles de l'entreprise.
- La mémoire de Terraform (`terraform.tfstate`) est dans CloudShell. En équipe, il faudrait la partager dans un stockage protégé.
