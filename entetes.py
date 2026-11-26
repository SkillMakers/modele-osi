"""Décapsulation d'une trame Ethernet capturée, couche par couche, comme le fait la machine qui la reçoit.

Lit la sortie de « tcpdump -xx » (les octets de la trame en hexadécimal) dans preuves/reseau.txt,
puis retire les en-têtes un par un : Ethernet (couche 2), IPv4 (couche 3), TCP (couche 4),
et affiche ce qui reste : la requête HTTP (couche 7).

    python entetes.py preuves/reseau.txt
"""
import re
import sys


def octets_capture(texte):
    """Les octets du premier vidage « tcpdump -xx » trouvé dans le texte (lignes « 0x0000:  0200 0000 … »)."""
    octets = bytearray()
    for ligne in texte.splitlines():
        m = re.match(r"\s+0x([0-9a-f]{4}):\s+((?:[0-9a-f]{2,4} ?)+)", ligne)
        if m:
            if int(m.group(1), 16) != len(octets):
                break   # un deuxième vidage commence : on s'arrête au premier
            octets += bytes.fromhex(m.group(2).replace(" ", ""))
        elif octets:
            break
    return bytes(octets)


def mac(b):
    return ":".join(f"{x:02x}" for x in b)


def ipv4(b):
    return ".".join(str(x) for x in b)


def ethernet(trame):
    """Couche 2. En-tête de 14 octets : MAC destination (6), MAC source (6), type du contenu (2)."""
    if len(trame) < 14:
        raise ValueError(f"trame trop courte pour un en-tête Ethernet ({len(trame)} octets)")
    entete = {
        "taille": 14,
        "destination": mac(trame[0:6]),
        "source": mac(trame[6:12]),
        "type": f"0x{int.from_bytes(trame[12:14], 'big'):04x}",   # 0x0800 = un paquet IPv4
    }
    return entete, trame[14:]


def ip(paquet):
    """Couche 3. Sa taille est écrite dans l'en-tête : le champ IHL, en mots de 4 octets (5 = 20 octets).

    La longueur totale du paquet sert à couper la fin : une trame Ethernet trop courte est complétée par des
    zéros (bourrage), qui ne font pas partie du paquet.
    """
    if len(paquet) < 20 or paquet[0] >> 4 != 4:
        raise ValueError("ce n'est pas un en-tête IPv4 complet")
    taille = (paquet[0] & 0x0F) * 4
    longueur = int.from_bytes(paquet[2:4], "big")
    if not 20 <= taille <= longueur <= len(paquet):
        raise ValueError(f"en-tête IPv4 incohérent (IHL {taille} octets, longueur totale {longueur}, "
                         f"{len(paquet)} octets reçus)")
    entete = {
        "taille": taille,
        "version": 4,
        "longueur totale": longueur,
        "ttl": paquet[8],
        "protocole": paquet[9],   # 6 = TCP, 17 = UDP, 1 = ICMP
        "source": ipv4(paquet[12:16]),
        "destination": ipv4(paquet[16:20]),
    }
    return entete, paquet[taille:longueur]


def tcp(segment):
    """Couche 4. Taille dans le champ « data offset », en mots de 4 octets : 20 octets minimum, plus les options."""
    taille = (segment[12] >> 4) * 4 if len(segment) >= 20 else 0
    if not 20 <= taille <= len(segment):
        raise ValueError(f"en-tête TCP incomplet ou incohérent ({len(segment)} octets reçus)")
    entete = {
        "taille": taille,
        "port source": int.from_bytes(segment[0:2], "big"),
        "port destination": int.from_bytes(segment[2:4], "big"),
    }
    return entete, segment[taille:]


def decapsuler(trame):
    """Les trois en-têtes et les données de l'application, dans l'ordre où le récepteur les retire."""
    eth, paquet = ethernet(trame)
    if eth["type"] != "0x0800":
        raise ValueError(f"la trame ne contient pas d'IPv4 (type {eth['type']})")
    entete_ip, segment = ip(paquet)
    if entete_ip["protocole"] != 6:
        raise ValueError(f"le paquet ne contient pas de TCP (protocole {entete_ip['protocole']})")
    entete_tcp, donnees = tcp(segment)
    return eth, entete_ip, entete_tcp, donnees


def main():
    if len(sys.argv) != 2:
        sys.exit("usage : python entetes.py preuves/reseau.txt")
    with open(sys.argv[1], encoding="utf-8") as f:
        trame = octets_capture(f.read())
    if not trame:
        sys.exit(f"aucun vidage « tcpdump -xx » trouvé dans {sys.argv[1]}")
    eth, entete_ip, entete_tcp, donnees = decapsuler(trame)
    print(f"Trame capturée : {len(trame)} octets")
    print(f"Couche 2, Ethernet : {eth['taille']} octets  {eth['source']} -> {eth['destination']}, type {eth['type']}")
    print(f"Couche 3, IPv4     : {entete_ip['taille']} octets  {entete_ip['source']} -> "
          f"{entete_ip['destination']}, TTL {entete_ip['ttl']}, protocole {entete_ip['protocole']}")
    print(f"Couche 4, TCP      : {entete_tcp['taille']} octets  port {entete_tcp['port source']} -> "
          f"port {entete_tcp['port destination']} ({entete_tcp['taille'] - 20} octets d'options)")
    print(f"Couche 7, HTTP     : {len(donnees)} octets")
    lignes = donnees.decode("ascii", errors="replace").split("\r\n")
    for i, ligne in enumerate(lignes):
        if i < len(lignes) - 1:
            print(f"    {ligne}\\r\\n")   # chaque ligne d'en-tête HTTP finit par \r\n
        elif ligne:
            print(f"    {ligne}")          # un corps de message, sans \r\n final
    total = eth["taille"] + entete_ip["taille"] + entete_tcp["taille"] + len(donnees)
    print(f"Total : {eth['taille']} + {entete_ip['taille']} + {entete_tcp['taille']} + {len(donnees)} = {total} octets")


if __name__ == "__main__":
    main()
