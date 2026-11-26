#!/bin/sh
# Tout ce que montre la vidéo, rejoué de zéro. Docker et Python 3 requis.
#   sh demo.sh
# 1. reseau.sh dans un conteneur Debian 12 jetable : trois machines, la capture, une panne par couche.
# 2. entetes.py : la trame capturée, décapsulée couche par couche.
# 3. Les tests de entetes.py.
# Toutes les sorties vont dans preuves/.
set -eu
cd "$(dirname "$0")"
mkdir -p preuves

MSYS_NO_PATHCONV=1 docker run --rm --privileged -v "$(pwd):/w" -w /w debian:12-slim sh -c \
  "apt-get update -qq > /dev/null && \
   apt-get install -y -qq --no-install-recommends iproute2 tcpdump busybox iputils-ping > /dev/null 2>&1 && \
   sh reseau.sh" > preuves/reseau.txt 2>&1

# python3 sous Linux et macOS, python sous Windows (Git Bash).
PY=$(command -v python3 || command -v python)
export PYTHONIOENCODING=utf-8
"$PY" entetes.py preuves/reseau.txt > preuves/entetes.txt 2>&1
"$PY" -m unittest -v test_entetes > preuves/tests.txt 2>&1
cat preuves/entetes.txt
tail -n 3 preuves/tests.txt
