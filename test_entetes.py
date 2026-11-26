"""Tests de entetes.py : la décapsulation d'une vraie trame capturée, en-tête par en-tête.

    python -m unittest -v test_entetes
"""
import unittest

from entetes import decapsuler, octets_capture

# Une requête HTTP capturée sur le câble 1 par reseau.sh (sortie « tcpdump -xx »), copie figée d'une exécution du
# 26/11/2026. Chaque exécution de demo.sh refait preuves/reseau.txt : le port source et l'horodatage y changent.
CAPTURE = """\
23:24:33.099493 IP 192.168.1.10.44766 > 10.0.0.20.80: Flags [P.], length 54: HTTP: GET / HTTP/1.1
\t0x0000:  0200 0000 0001 0200 0000 0010 0800 4500
\t0x0010:  006a 3c88 4000 4006 3240 c0a8 010a 0a00
\t0x0020:  0014 aede 0050 559b ba87 fd2f bb27 8018
\t0x0030:  01f6 cc22 0000 0101 080a ad57 1293 7b7f
\t0x0040:  7f48 4745 5420 2f20 4854 5450 2f31 2e31
\t0x0050:  0d0a 486f 7374 3a20 3130 2e30 2e30 2e32
\t0x0060:  300d 0a43 6f6e 6e65 6374 696f 6e3a 2063
\t0x0070:  6c6f 7365 0d0a 0d0a
1 packet captured
"""


class TestDecapsulation(unittest.TestCase):

    def setUp(self):
        self.trame = octets_capture(CAPTURE)

    def test_lecture_du_vidage(self):
        """Les 8 lignes du vidage hexadécimal donnent une trame de 120 octets."""
        # GIVEN : la sortie de tcpdump (CAPTURE)
        # WHEN
        trame = octets_capture(CAPTURE)
        # THEN
        self.assertEqual(len(trame), 120)

    def test_ethernet(self):
        """Couche 2 : 14 octets, du PC vers le routeur, contenu IPv4."""
        # GIVEN : la trame capturée (setUp)
        # WHEN
        eth, _, _, _ = decapsuler(self.trame)
        # THEN
        self.assertEqual(eth, {"taille": 14, "destination": "02:00:00:00:00:01",
                               "source": "02:00:00:00:00:10", "type": "0x0800"})

    def test_ip(self):
        """Couche 3 : 20 octets, du PC au serveur (et non au routeur), TTL 64, contenu TCP."""
        # GIVEN : la trame capturée (setUp)
        # WHEN
        _, entete_ip, _, _ = decapsuler(self.trame)
        # THEN
        self.assertEqual(entete_ip["taille"], 20)
        self.assertEqual((entete_ip["source"], entete_ip["destination"]), ("192.168.1.10", "10.0.0.20"))
        self.assertEqual(entete_ip["ttl"], 64)
        self.assertEqual(entete_ip["protocole"], 6)
        self.assertEqual(entete_ip["longueur totale"], 120 - 14)

    def test_tcp(self):
        """Couche 4 : 32 octets (20 + 12 d'options), vers le port 80."""
        # GIVEN : la trame capturée (setUp)
        # WHEN
        _, _, entete_tcp, _ = decapsuler(self.trame)
        # THEN
        self.assertEqual(entete_tcp, {"taille": 32, "port source": 44766, "port destination": 80})

    def test_donnees_http(self):
        """Couche 7 : il reste exactement la requête HTTP de 54 octets, et les tailles s'additionnent."""
        # GIVEN : la trame capturée (setUp)
        # WHEN
        eth, entete_ip, entete_tcp, donnees = decapsuler(self.trame)
        # THEN
        self.assertEqual(donnees, b"GET / HTTP/1.1\r\nHost: 10.0.0.20\r\nConnection: close\r\n\r\n")
        self.assertEqual(eth["taille"] + entete_ip["taille"] + entete_tcp["taille"] + len(donnees), 120)

    def test_trame_qui_ne_contient_pas_d_ipv4(self):
        """Une trame ARP (type 0x0806) est refusée : il n'y a pas de paquet IP à l'intérieur."""
        # GIVEN : la même trame, avec le type Ethernet de l'ARP
        trame_arp = self.trame[:12] + bytes.fromhex("0806") + self.trame[14:]
        # WHEN / THEN
        with self.assertRaisesRegex(ValueError, "0x0806"):
            decapsuler(trame_arp)

    def test_paquet_qui_ne_contient_pas_de_tcp(self):
        """Un paquet UDP (protocole 17) est refusé par le décodeur TCP."""
        # GIVEN : la même trame, avec le numéro de protocole d'UDP dans l'en-tête IP (octet 14 + 9)
        trame_udp = bytearray(self.trame)
        trame_udp[14 + 9] = 17
        # WHEN / THEN
        with self.assertRaisesRegex(ValueError, "protocole 17"):
            decapsuler(bytes(trame_udp))


    def test_lecture_s_arrete_au_premier_vidage(self):
        """Deux vidages à la suite (le décalage repart à 0x0000) : seul le premier est lu."""
        # GIVEN : la capture, suivie d'un deuxième vidage
        deux = CAPTURE + "\t0x0000:  ffff ffff ffff 0200 0000 0010 0806 0001\n"
        # WHEN
        trame = octets_capture(deux)
        # THEN
        self.assertEqual(trame, self.trame)

    def test_bourrage_ethernet_ignore(self):
        """Des zéros de bourrage après le paquet IP ne sont pas comptés comme données HTTP."""
        # GIVEN : la trame, suivie de 6 octets de bourrage
        trame_bourree = self.trame + bytes(6)
        # WHEN
        _, _, _, donnees = decapsuler(trame_bourree)
        # THEN
        self.assertEqual(len(donnees), 54)

    def test_en_tete_ip_incoherent(self):
        """Une longueur totale IP de 0 (capture faite sur la machine qui envoie) est refusée, sans résultat faux."""
        # GIVEN : la trame, avec une longueur totale IP mise à 0
        trame_faussee = bytearray(self.trame)
        trame_faussee[14 + 2:14 + 4] = bytes(2)
        # WHEN / THEN
        with self.assertRaisesRegex(ValueError, "incohérent"):
            decapsuler(bytes(trame_faussee))


if __name__ == "__main__":
    unittest.main()
