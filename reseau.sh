#!/bin/sh
# Trois machines Linux reliées par deux câbles : un PC, un routeur, un serveur web.
#
#   PC 192.168.1.10/24 ── câble 1 ── 192.168.1.1  ROUTEUR  10.0.0.1 ── câble 2 ── 10.0.0.20/24 SERVEUR
#
# Chaque machine est un espace de noms réseau (ip netns), chaque câble une paire veth.
# Se lance par « sh demo.sh », qui l'exécute dans un conteneur Debian 12 jetable et privilégié, après avoir installé
# iproute2, tcpdump, busybox et iputils-ping (absents de l'image debian:12-slim).
set -eu

# Les adresses MAC sont fixées pour être lisibles à l'écran (02:… = adresse « administrée localement »).
MAC_PC=02:00:00:00:00:10
MAC_R1=02:00:00:00:00:01
MAC_R2=02:00:00:00:00:02
MAC_SRV=02:00:00:00:00:20

# Repartir de zéro si le script est relancé dans le même conteneur.
for m in pc routeur serveur; do ip netns del $m 2>/dev/null || true; done

for m in pc routeur serveur; do
  ip netns add $m
  ip -n $m link set lo up
done

# Câble 1 : PC <-> routeur. Câble 2 : routeur <-> serveur.
# cable NOM MACHINE_A IFACE_A MAC_A MACHINE_B IFACE_B MAC_B : une paire veth, chaque bout dans sa machine.
# Noms provisoires (NOM-a, NOM-b) : le conteneur a déjà son propre eth0.
cable() {
  ip link add "$1-a" address "$4" type veth peer name "$1-b" address "$7"
  ip link set "$1-a" netns "$2"
  ip link set "$1-b" netns "$5"
  ip -n "$2" link set "$1-a" name "$3"
  ip -n "$5" link set "$1-b" name "$6"
}
cable c1 pc eth0 $MAC_PC routeur eth0 $MAC_R1
cable c2 routeur eth1 $MAC_R2 serveur eth0 $MAC_SRV

ip -n pc addr add 192.168.1.10/24 dev eth0
ip -n routeur addr add 192.168.1.1/24 dev eth0
ip -n routeur addr add 10.0.0.1/24 dev eth1
ip -n serveur addr add 10.0.0.20/24 dev eth0
for i in "pc eth0" "routeur eth0" "routeur eth1" "serveur eth0"; do
  set -- $i
  ip -n "$1" link set "$2" up
done

# Le routeur fait suivre les paquets d'un réseau à l'autre ; PC et serveur passent par lui.
ip netns exec routeur sh -c 'echo 1 > /proc/sys/net/ipv4/ip_forward'
ip -n pc route add default via 192.168.1.1
ip -n serveur route add default via 10.0.0.1

# Serveur web (couche 7) : busybox httpd sur le port 80, une seule page.
mkdir -p /srv/www
printf 'Bonjour depuis le serveur\n' > /srv/www/index.html
# Au premier plan (-f) et en tâche de fond, pour pouvoir l'arrêter à la panne de couche 4.
demarrer_serveur() {
  ip netns exec serveur busybox httpd -f -p 80 -h /srv/www &
  HTTPD=$!
  # Attendre que le port 80 accepte les connexions (5 s au plus).
  for i in $(seq 50); do
    ip netns exec serveur bash -c 'exec 3<>/dev/tcp/127.0.0.1/80' 2>/dev/null && return 0
    sleep 0.1
  done
  echo "le serveur web ne démarre pas" >&2
  exit 1
}
demarrer_serveur

# prete FICHIER : attend que tcpdump ait écrit « listening on » (la capture a démarré), 5 s au plus.
prete() {
  for i in $(seq 50); do
    grep -q 'listening on' "$1" 2>/dev/null && return 0
    sleep 0.1
  done
  echo "la capture $1 n'a pas démarré" >&2
  exit 1
}

# fin_capture PID FICHIER : attend la fin d'une capture et signale un échec sans arrêter le script.
fin_capture() {
  code=0
  wait "$1" || code=$?
  [ "$code" -eq 0 ] || echo "ÉCHEC de la capture $2 (code $code : aucun paquet vu en 10 s ?)"
}

# titre TEXTE : un séparateur lisible dans la sortie.
titre() { printf '\n=== %s\n' "$1"; }

# requete PORT CHEMIN : le PC demande une page au serveur, comme un navigateur (http.sh).
requete() {
  echo "\$ bash http.sh 10.0.0.20 $1 $2"
  code=0
  ip netns exec pc timeout 8 bash http.sh 10.0.0.20 "$1" "$2" 2>&1 || code=$?
  echo "code retour : $code"
}

titre "Configuration"
for m in pc routeur serveur; do
  echo "--- $m"
  ip -n $m -br link show | grep -v '^lo'
  ip -n $m -br addr show | grep -v '^lo'
done

# 1. Le même paquet, capturé des deux côtés du routeur.
#    Filtre : le segment TCP vers le port 80 qui porte des données (drapeau PSH), donc la requête HTTP.
FILTRE='tcp dst port 80 and (tcp[tcpflags] & tcp-push != 0)'
timeout 10 ip netns exec routeur tcpdump -i eth0 -l -n -K -e -v -c 1 "$FILTRE" > /tmp/cote-pc.txt 2>&1 &
CAPTURE1=$!
timeout 10 ip netns exec routeur tcpdump -i eth1 -l -n -K -e -v -c 1 "$FILTRE" > /tmp/cote-serveur.txt 2>&1 &
CAPTURE2=$!
timeout 10 ip netns exec routeur tcpdump -i eth0 -l -n -xx -c 1 "$FILTRE" > /tmp/octets.txt 2>&1 &
CAPTURE3=$!
for f in /tmp/cote-pc.txt /tmp/cote-serveur.txt /tmp/octets.txt; do prete $f; done

titre "1. Requête HTTP du PC vers le serveur, à travers le routeur"
requete 80 /
fin_capture $CAPTURE1 /tmp/cote-pc.txt
fin_capture $CAPTURE2 /tmp/cote-serveur.txt
fin_capture $CAPTURE3 /tmp/octets.txt

titre "Table ARP du PC : l'adresse MAC de chaque voisin direct"
echo "\$ ip neigh (sur le PC)"
ip -n pc neigh

titre "Capture côté PC (câble 1, interface eth0 du routeur)"
cat /tmp/cote-pc.txt
titre "Capture côté serveur (câble 2, interface eth1 du routeur)"
cat /tmp/cote-serveur.txt
titre "La trame en octets (câble 1)"
cat /tmp/octets.txt

# 2. Une panne par couche.
titre "2. Couche 7 : la page n'existe pas"
requete 80 /absente.html

titre "3. Couche 4 : le serveur web est arrêté, plus aucun programme n'écoute sur le port 80"
kill $HTTPD
wait $HTTPD 2>/dev/null || true
echo "\$ ping -c 1 -W 1 10.0.0.20"
ip netns exec pc ping -c 1 -W 1 10.0.0.20 | grep -E 'bytes from|packets'
requete 80 /
demarrer_serveur

titre "4. Couche 3 : le PC n'a plus de passerelle"
ip -n pc route del default
echo "\$ ip route (sur le PC)"
ip -n pc route
requete 80 /
ip -n pc route add default via 192.168.1.1

titre "5. Couche 1 : le câble 1 est débranché côté routeur"
ip -n routeur link set eth0 down
echo "\$ ip -br link show eth0 (sur le PC)"
ip -n pc -br link show eth0
requete 80 /
ip -n routeur link set eth0 up
