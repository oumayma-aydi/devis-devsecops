# Guide Falco : surveiller l'application pendant qu'elle tourne

Les autres contrôles agissent **avant** que l'application tourne. Mais un attaquant peut utiliser une faille encore inconnue, **après**. Falco surveille donc le conteneur en marche.

| Moment | Outil | Question |
|---|---|---|
| Avant la livraison | Gitleaks, Trivy, Semgrep | Y a-t-il un problème connu ? |
| Au lancement | Kyverno | Cette image a-t-elle le droit de démarrer ? |
| Pendant l'exécution | **Falco** | Se passe-t-il quelque chose d'anormal maintenant ? |

## 1. Ce qui se passe

```mermaid
sequenceDiagram
    participant A as Intrus
    participant C as Conteneur de l'API
    participant N as Noyau Linux
    participant F as Falco

    A->>C: Ouvre un shell (sh)
    C->>N: Demande au noyau de lancer sh
    N-->>F: Falco voit la demande (eBPF)
    F->>F: Est-ce python ou uvicorn ? Non
    F-->>F: Écrit une alerte
```

Tout programme passe par le noyau Linux pour lancer une commande. Falco observe ces demandes (*system calls*) avec **eBPF**, une technique qui ne modifie pas le noyau.

## 2. La règle

Elle est dans [`falco/regles.yaml`](falco/regles.yaml). Mon API lance seulement deux programmes : `python` et `uvicorn`. Tout autre programme dans son conteneur déclenche une alerte.

J'ai choisi une liste de ce qui est **permis**, car je ne peux pas deviner toutes les commandes d'un attaquant.

## 3. Le test

### En usage normal : aucune alerte

Après une requête et un *health check* de Docker, Falco n'a rien signalé. C'est important : une alarme qui sonne tout le temps finit par être ignorée.

### Pendant une intrusion simulée : trois alertes

J'ai ouvert un shell dans le conteneur, comme le ferait un intrus :

```bash
docker compose exec -T api sh -c 'id; head -1 /etc/passwd'
```

Falco a signalé chaque programme lancé : `sh`, `id`, puis `head`.

![Trois alertes de Falco](docs/images/falco-alertes.png)

`utilisateur=10001` montre que l'intrus n'est pas root : le `Dockerfile` limite aussi les dégâts.

## 4. Questions fréquentes

**Trivy et Kyverno ont accepté l'image. Pourquoi Falco ?**
Ils contrôlent l'image avant son lancement. Ils ne voient pas une attaque qui arrive ensuite, par une faille encore inconnue.

**Falco bloque-t-il l'attaquant ?**
Non, il détecte et prévient. Après une alerte : isoler le conteneur, garder ses logs comme preuve, chercher la cause, puis corriger et relancer une image propre.

## 5. Refaire la démonstration

```bash
docker compose up --build -d --wait
docker compose -f compose.falco.yaml up -d
sleep 10
docker compose exec -T api sh -c 'id; head -1 /etc/passwd'
sleep 3
docker compose -f compose.falco.yaml logs | grep "Programme inattendu"
docker compose -f compose.falco.yaml down
docker compose down
```

## 6. Limites

- Les alertes restent dans les logs de Falco. En production, il faudrait les envoyer à une équipe.
- Un attaquant qui utilise seulement Python ne déclenche pas cette règle. Il faudrait aussi surveiller les fichiers lus et les connexions réseau.
- Falco a besoin de droits élevés pour observer le noyau. Il a 3 droits précis au lieu de `privileged`, et aucun réseau. Il lit aussi `docker.sock`, qui donne beaucoup de pouvoir : je l'accepte sur mon poste, pour une démonstration.
