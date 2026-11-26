#!/bin/bash
# Un client HTTP minimal, sans navigateur ni curl : bash ouvre la connexion TCP (/dev/tcp),
# on écrit la requête HTTP à la main, et on lit la réponse du serveur.
#   bash http.sh HOTE PORT CHEMIN
set -u
hote=$1
port=$2
chemin=$3

# La requête HTTP complète : trois lignes et une ligne vide, chacune terminée par \r\n.
fichier=$(mktemp)
erreur=$(mktemp)
trap 'rm -f "$fichier" "$erreur"' EXIT
printf 'GET %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n' "$chemin" "$hote" > "$fichier"

# Ouvrir la connexion TCP. En cas d'échec, bash écrit deux fois la raison (« connect: Connection refused »,
# puis la même avec le numéro de ligne) : on ne garde que la première.
exec 4>&2 2>"$erreur"
if ! exec 3<>"/dev/tcp/$hote/$port"; then
  exec 2>&4 4>&-
  head -n 1 "$erreur" >&2
  exit 1
fi
exec 2>&4 4>&-

# cat envoie la requête en une seule écriture, donc dans un seul segment TCP (printf, lui, l'envoie ligne par ligne).
cat "$fichier" >&3
printf 'requête envoyée : %s octets\n' "$(wc -c < "$fichier")"
cat <&3
exec 3>&-
