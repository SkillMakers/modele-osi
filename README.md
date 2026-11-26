# Modèle OSI et TCP/IP : cours et exercices corrigés

Code de la vidéo **Modèle OSI et TCP/IP : cours et exercices corrigés** de la chaîne
[IT Skills Maker](https://www.youtube.com/@ItSkillsMaker) : les 7 couches d'OSI, les 4 couches de TCP/IP,
l'encapsulation sur une vraie capture, et cinq exercices corrigés.

Tout ce qui est montré dans la vidéo a été exécuté : un vrai petit réseau Linux (trois machines dans un conteneur
Debian 12), une vraie requête HTTP capturée sur le câble, et la trame décapsulée octet par octet en Python.

## Le réseau

```
PC 192.168.1.10/24 ── câble 1 ── 192.168.1.1  ROUTEUR  10.0.0.1 ── câble 2 ── 10.0.0.20/24 SERVEUR WEB
```

Chaque machine est un espace de noms réseau Linux (`ip netns`), chaque câble une paire `veth`. Le serveur web est
`busybox httpd`, le client est `http.sh`, une requête HTTP écrite à la main et envoyée par bash (`/dev/tcp`).

## Lancer

```
sh demo.sh
```

Docker et Python 3 requis. Le script lance `reseau.sh` dans un conteneur `debian:12-slim` jetable et privilégié
(il installe iproute2, tcpdump, busybox et iputils-ping), puis décapsule la trame capturée avec `entetes.py` et lance
les tests. Toutes les sorties sont écrites dans [`preuves/`](preuves/).

Seulement la partie Python, sur la capture déjà faite :

```
python entetes.py preuves/reseau.txt
python -m unittest -v test_entetes
```

## Ce que montrent les preuves

| Fichier | Ce qu'on y voit |
|---|---|
| `preuves/reseau.txt` | le même paquet capturé des deux côtés du routeur : les adresses MAC changent (`02:00:00:00:00:10 > 02:00:00:00:00:01` puis `02:00:00:00:00:02 > 02:00:00:00:00:20`), les adresses IP et les ports restent (`192.168.1.10 > 10.0.0.20.80`), le TTL passe de 64 à 63 ; la table ARP du PC, qui ne connaît que l'adresse MAC du routeur ; les quatre pannes |
| `preuves/entetes.txt` | la trame décapsulée : Ethernet 14 octets + IPv4 20 + TCP 32 (dont 12 d'options) + HTTP 54 = 120 octets |
| `preuves/tests.txt` | les 10 tests de `entetes.py` |

Les quatre pannes de l'exercice de dépannage, toutes provoquées par `reseau.sh` :

| Panne | Message obtenu | Couche |
|---|---|---|
| la page n'existe pas | `HTTP/1.1 404 Not Found` | 7, application |
| le serveur web est arrêté (le ping passe toujours) | `connect: Connection refused` | 4, transport |
| le PC n'a plus de passerelle par défaut | `connect: Network is unreachable` | 3, réseau |
| le câble 1 est débranché côté routeur (`NO-CARRIER` sur le PC) | `connect: No route to host` | 1, physique |

Le dernier message parle de route, mais la cause est le câble : le message dit ce qui a échoué, pas où est la cause.

## Remarques

- Les adresses MAC sont fixées dans `reseau.sh` pour être lisibles (`02:…` = adresse administrée localement).
- La capture ne montre pas les 4 octets de contrôle (FCS) de la fin de la trame Ethernet.
- L'en-tête TCP fait 32 octets et non 20 : Linux ajoute l'option d'horodatage (10 octets) et deux octets de
  remplissage (NOP).
- Chaque exécution refait `preuves/` : le port source et l'heure changent, les tailles et les adresses restent.

## Licence

[MIT](LICENSE)
