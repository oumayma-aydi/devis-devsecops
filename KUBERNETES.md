# Guide Kubernetes : n'accepter que les images signées

Le pipeline signe l'image. Mais une signature ne protège que si quelqu'un la vérifie avant de lancer l'image. Ici, Kubernetes le fait automatiquement.

## 1. Les outils

| Outil | Son rôle |
|---|---|
| **kind** | Un petit Kubernetes de test, dans un conteneur Docker |
| **kubectl** | La commande pour parler au cluster |
| **Kyverno** | Il contrôle chaque demande, et l'accepte ou la refuse selon mes règles |

## 2. Ce qui se passe

```mermaid
sequenceDiagram
    participant U as kubectl
    participant K as Kubernetes
    participant Y as Kyverno
    participant G as GHCR

    U->>K: 1. Crée ce pod
    K->>Y: 2. Est-ce autorisé ?
    Y->>G: 3. Cherche la signature de l'image
    G-->>Y: 4. Signature (ou rien)
    Y->>Y: 5. Signée par security.yml sur main ? Pas de root ?
    alt Tout est correct
        Y-->>K: Oui
        K-->>U: Pod créé
    else Image non signée, ou root
        Y-->>K: Non
        K-->>U: Erreur : demande refusée
    end
```

Ce contrôle s'appelle un **contrôle d'admission**. C'est la dernière barrière : même si quelqu'un contourne le pipeline, son image ne démarre pas.

## 3. Les deux règles

Elles sont dans [`k8s/regles.yaml`](k8s/regles.yaml) et s'appliquent au namespace `devis`.

| Règle | Ce qu'elle exige |
|---|---|
| `image-signee` | Toutes les images sont signées par `security.yml`, sur la branche `main` |
| `pas-de-root` | Le pod déclare `runAsNonRoot: true`, et aucun conteneur ne l'annule |

La première règle contrôle aussi les conteneurs de préparation (`initContainers`) et de débogage (`ephemeralContainers`). Sinon, il suffirait d'y cacher une image non signée.

![Le cluster est prêt et les règles sont actives](docs/images/k8s-1-cluster-et-regles.png)

## 4. Mon image signée est acceptée

[`k8s/application.yaml`](k8s/application.yaml) lance l'API avec le même durcissement que Docker Compose :

| Docker Compose | Kubernetes |
|---|---|
| `read_only: true` | `readOnlyRootFilesystem: true` |
| `cap_drop: [ALL]` | `capabilities: drop: [ALL]` |
| `no-new-privileges:true` | `allowPrivilegeEscalation: false` |
| `HEALTHCHECK` | `readinessProbe` et `livenessProbe` |

Le pod démarre, avec l'utilisateur 10001 et pas root :

![Le pod tourne avec l'utilisateur 10001](docs/images/k8s-2-image-acceptee.png)

L'API répond depuis le cluster :

![L'API dans le navigateur](docs/images/k8s-4-api.png)

## 5. Les demandes dangereuses sont refusées

![Deux demandes refusées, code 1](docs/images/k8s-3-refus.png)

| Test | Résultat | Pourquoi |
|---|---|---|
| [`pod-non-signe.yaml`](k8s/pod-non-signe.yaml) : une image nginx connue | Refusé | Elle n'est pas signée par mon pipeline |
| [`pod-root.yaml`](k8s/pod-root.yaml) : mon image, sans `runAsNonRoot` | Refusé | Elle est signée, mais mal lancée |

## 6. Questions fréquentes

**Le pipeline bloque déjà les images dangereuses. Pourquoi vérifier encore ici ?**
Le pipeline contrôle seulement les images qu'il construit. Quelqu'un qui a accès au cluster pourrait lancer une autre image, sans passer par le pipeline. Il faut donc vérifier la signature juste avant de lancer l'image.

**Et si Kyverno n'arrive pas à joindre le registre ?**
La demande est refusée (*fail-closed*). C'est la même règle que dans le pipeline : pas de preuve, pas de passage.

## 7. Un problème rencontré

La première création du cluster a échoué avec `etcdserver: request timed out`. etcd est la base de données de Kubernetes, et elle répondait trop lentement.

J'ai vérifié la mémoire, le processeur et le disque : il y avait assez de place partout. La même commande a réussi au deuxième essai. La cause probable est le disque, occupé par le gros téléchargement juste avant.

## 8. Refaire la démonstration

Il faut Docker, kind et kubectl.

```bash
kind create cluster --name devis --wait 3m \
  --image kindest/node:v1.36.4@sha256:099e049362a1526b2db71494e1947aae99bd16290d7c895f2b7ea312e3cbfaed
kubectl create -f https://github.com/kyverno/kyverno/releases/download/v1.20.0/install.yaml
kubectl -n kyverno rollout status deployment/kyverno-admission-controller --timeout=5m

kubectl apply -f k8s/regles.yaml
sleep 10
kubectl apply -f k8s/application.yaml      # acceptée
kubectl apply -f k8s/pod-non-signe.yaml    # refusée
kubectl apply -f k8s/pod-root.yaml         # refusée

kind delete cluster --name devis
```

## 9. Limites

- C'est un cluster de test sur mon poste. Le pipeline ne déploie pas automatiquement.
- Les règles protègent seulement le namespace `devis`.
- Un administrateur du cluster peut supprimer les règles. En production, il faut limiter ce droit et surveiller les changements.
