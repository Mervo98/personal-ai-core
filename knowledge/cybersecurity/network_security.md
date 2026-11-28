# Sécurité réseau — Fondamentaux

La sécurité réseau protège l'intégrité, la confidentialité et la disponibilité des données en transit et des infrastructures de communication.

## Modèle OSI et surface d'attaque

Chaque couche du modèle OSI présente des vecteurs d'attaque spécifiques :
- Couche 2 (Liaison) : ARP spoofing, MAC flooding, VLAN hopping.
- Couche 3 (Réseau) : IP spoofing, ICMP redirect, fragmentation attacks.
- Couche 4 (Transport) : SYN flood, TCP hijacking, scan de ports.
- Couche 7 (Application) : injection, XSS, attaques sur les protocoles applicatifs (HTTP, DNS, SMTP).

## Pare-feu (Firewalls)

### Types de pare-feu
- **Filtrage de paquets** (stateless) : règles sur IP source/destination, port, protocole. Rapide mais ne suit pas l'état des connexions.
- **Stateful** : suit l'état des connexions TCP/UDP. Bloque les paquets qui ne correspondent pas à une connexion établie.
- **Applicatif (WAF)** : inspecte le contenu HTTP, détecte les injections SQL, XSS, etc. Exemples : ModSecurity, Cloudflare WAF.
- **Next-Generation (NGFW)** : combine stateful, inspection profonde (DPI), IPS intégré, contrôle applicatif. Exemples : Palo Alto, Fortinet.

### Bonnes pratiques
- Politique de refus par défaut (deny all, puis autoriser le nécessaire).
- Segmentation en zones (DMZ, LAN, management).
- Journalisation de tout le trafic refusé.
- Revue régulière des règles (supprimer les règles obsolètes).

## Systèmes de détection et prévention d'intrusion (IDS/IPS)

### IDS (Intrusion Detection System)
Surveille le trafic et génère des alertes sans bloquer. Deux approches :
- **Par signatures** : compare le trafic à une base de patterns connus (Snort, Suricata).
- **Par anomalie** : détecte les écarts par rapport à un profil de trafic normal (Zeek/Bro).

### IPS (Intrusion Prevention System)
Comme l'IDS mais en coupure : bloque le trafic malveillant en temps réel. Risque de faux positifs bloquant du trafic légitime. Doit être calibré finement.

### SIEM (Security Information and Event Management)
Centralise et corrèle les logs de multiples sources (firewall, IDS, serveurs, endpoints). Exemples : Splunk, ELK Stack, Wazuh. Permet la détection d'attaques multi-étapes et la conformité réglementaire.

## VPN (Virtual Private Network)

Crée un tunnel chiffré entre deux points à travers un réseau non fiable.

### Protocoles
- **IPsec** : chiffrement au niveau réseau (couche 3). Modes transport et tunnel. IKEv2 pour l'échange de clés.
- **WireGuard** : moderne, rapide, code minimal (~4000 lignes). Utilise Curve25519, ChaCha20, BLAKE2s.
- **OpenVPN** : basé sur TLS, flexible, multiplateforme. Plus lent que WireGuard mais très configurable.

### Cas d'usage
- Accès distant sécurisé (télétravail).
- Interconnexion de sites (site-to-site).
- Contournement de la censure (attention au cadre légal).

## Segmentation réseau

### Principes
Diviser le réseau en segments isolés pour limiter la propagation d'une attaque (mouvement latéral).

### VLAN (Virtual LAN)
Segmentation logique au niveau 2. Chaque VLAN est un domaine de broadcast séparé. Les VLANs communiquent via un routeur (inter-VLAN routing) avec des ACL.

### Micro-segmentation
Segmentation fine au niveau de chaque workload ou application, typiquement dans les environnements cloud et SDN. Politiques de sécurité appliquées entre chaque machine virtuelle ou conteneur (zero trust network).

### DMZ (Zone démilitarisée)
Réseau tampon entre Internet et le LAN interne. Héberge les services exposés (serveur web, mail, DNS public). Deux pare-feu : un entre Internet et la DMZ, un entre la DMZ et le LAN.

## Protocoles de sécurité réseau

### TLS (Transport Layer Security)
Chiffrement des communications applicatives. TLS 1.3 : handshake en 1-RTT, suppression des algorithmes faibles. Vérifier : certificat valide, chaîne de confiance, HSTS activé.

### DNS Security
- DNSSEC : signatures cryptographiques sur les enregistrements DNS (protège contre le cache poisoning).
- DoH / DoT : chiffrement des requêtes DNS (DNS over HTTPS / DNS over TLS).
- Filtrage DNS : bloquer les domaines malveillants connus.

### 802.1X
Authentification réseau au niveau port (NAC). Le switch refuse le trafic jusqu'à ce que le client s'authentifie via un serveur RADIUS. Utilisé en entreprise pour le WiFi (WPA2/3-Enterprise) et le filaire.
