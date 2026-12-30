# Guide de la publication et de la signature

Comment être sûr que l'image livrée est bien celle qui a été analysée, et qu'elle vient bien de ce pipeline ?

## 1. L'idée

| Outil | Son rôle |
|---|---|
| **GHCR** | Le registre de GitHub : l'entrepôt où l'image est rangée |
| **SHA-256** | Une empreinte : elle prouve que le contenu n'a pas changé |
| **Cosign** | Une signature : elle prouve **qui** a produit l'image |

Une empreinte seule ne suffit pas. Quelqu'un qui remplace l'image peut aussi recalculer l'empreinte, mais il ne peut pas signer à la place de mon pipeline.

## 2. Publier exactement ce qui a été analysé

L'image est construite **une seule fois** :

1. Le job `image` la construit, l'exporte dans `image.tar`, note son empreinte, puis l'analyse.
2. La porte de sécurité décide.
3. Le job `publier` reprend le même `image.tar` et vérifie l'empreinte avec `sha256sum -c`. Si elle est différente, il s'arrête.
4. Il envoie l'image dans GHCR, puis la signe.

Ce job démarre seulement si les cinq autres sont verts, et seulement après un push sur `main`. Une image refusée n'est donc jamais publiée.

## 3. Signer sans clé privée

Une clé privée peut être volée. Ici, il n'y en a pas à garder :

1. GitHub donne au job une carte d'identité temporaire (OIDC) : « je suis le workflow `security.yml`, sur `main` ».
2. **Fulcio**, un service de Sigstore, la vérifie et donne un certificat valable quelques minutes.
3. Cosign signe avec une clé temporaire, puis la jette.
4. **Rekor**, un registre public, garde la trace de la signature.

On signe le **digest** (le contenu exact), pas le **tag** : un tag est une étiquette qui peut être déplacée vers une autre image.

### Les droits du job

| Droit | Pourquoi |
|---|---|
| `packages: write` | Envoyer l'image dans GHCR |
| `id-token: write` | Demander la carte d'identité temporaire |

Les autres jobs n'ont pas ces droits.

## 4. Résultat

[Exécution n° 16](https://github.com/oumayma-aydi/devis-devsecops/actions/runs/52854068823) : tout est vert, l'image est publiée et signée. L'alerte est grisée, car rien n'a échoué.

![Les jobs du pipeline](docs/images/signature-1-run.png)

Juste après la signature, le pipeline la vérifie :

![Signature et vérification avec Cosign](docs/images/signature-2-cosign.png)

| Message de Cosign | En clair |
|---|---|
| `The cosign claims were validated` | La signature correspond à cette image |
| `Existence of the claims in the transparency log was verified offline` | La signature est bien inscrite dans le registre public Rekor |
| `The code-signing certificate was verified...` | Le certificat vient bien de l'autorité de Sigstore |

La commande vérifie aussi l'identité : elle échoue si la signature ne vient pas de `security.yml` sur `main`.

Le résumé donne l'adresse exacte de l'image et son signataire :

![Résumé de sécurité et image signée](docs/images/signature-3-resume.png)

## 5. Vérifier comme un client

L'image est publique : toute personne qui a Docker peut vérifier la signature, sans me faire confiance.

```bash
IMAGE=ghcr.io/oumayma-aydi/devis-devsecops@sha256:a2853416514d09a1f33e28ff189bbf1eccbdfe66b6e68839bbb00ec1bbb4550f

docker run --rm ghcr.io/sigstore/cosign/cosign:v3.1.5 verify "$IMAGE" \
  --certificate-identity https://github.com/oumayma-aydi/devis-devsecops/.github/workflows/security.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

| Partie | En clair |
|---|---|
| `@sha256:...` | L'image exacte de l'exécution n° 16 |
| `--certificate-identity` | Qui doit avoir signé : mon workflow, sur `main` |
| `--certificate-oidc-issuer` | Qui garantit cette identité : GitHub |

### Bonne identité : accepté

Sur mon poste, la vérification passe, avec le code 0 :

![Signature vérifiée, code 0](docs/images/signature-4-verification.png)

### Mauvaise identité : refusé

Un contrôle qui dit toujours « oui » ne prouve rien. J'ai donc demandé une signature venant d'une branche `pirate` :

![Identité refusée, code 1](docs/images/signature-5-refus.png)

Cosign refuse avec le code 1. Il attendait `refs/heads/pirate`, mais le certificat dit `refs/heads/main`.

## 6. Limites

- La signature prouve **l'origine** de l'image, pas l'absence de failles. C'est le rôle de Trivy et de la porte.
- Une signature ne protège que si quelqu'un la vérifie avant de lancer l'image.
- Le nom du dépôt, celui du workflow et le numéro du commit sont publics dans Rekor. Le code n'y est pas.
