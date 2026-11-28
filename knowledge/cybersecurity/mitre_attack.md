# MITRE ATT&CK — Framework de référence

MITRE ATT&CK (Adversarial Tactics, Techniques, and Common Knowledge) est une base de connaissances publique décrivant les comportements adverses observés dans des cyberattaques réelles. Il couvre trois domaines : Enterprise (réseaux d'entreprise), Mobile et ICS (systèmes industriels).

## Structure du framework

### Tactiques
Les tactiques représentent le **pourquoi** d'une action adverse — l'objectif tactique de l'attaquant. Elles sont organisées en colonnes dans la matrice ATT&CK.

### Techniques
Les techniques décrivent le **comment** — la méthode utilisée pour atteindre l'objectif tactique. Chaque technique peut avoir des sous-techniques plus spécifiques.

### Procédures
Les procédures sont les implémentations concrètes d'une technique par un groupe d'attaquants ou un malware spécifique.

## Les 14 tactiques Enterprise

### TA0043 — Reconnaissance
Collecte d'informations sur la cible avant l'attaque. Techniques : scan actif, recherche dans les moteurs, récolte d'identifiants, identification des employés. Équivalent de la phase 1 d'un pentest.

### TA0042 — Développement de ressources
Préparation de l'infrastructure d'attaque. Techniques : achat de domaines, développement de malware, compromission de comptes, acquisition d'outils, création de faux profils.

### TA0001 — Accès initial
Première intrusion dans le réseau cible. Techniques principales : phishing (spearphishing avec pièce jointe, lien ou service), exploitation de services exposés, supply chain compromise, comptes valides compromis, drive-by compromise.

### TA0002 — Exécution
Exécution de code malveillant sur le système compromis. Techniques : PowerShell, interpréteur de commandes, scripts (Python, VBS, JS), tâches planifiées, exploitation de services, WMI.

### TA0003 — Persistance
Maintien de l'accès malgré les redémarrages et les changements de credentials. Techniques : clés de registre Run, tâches planifiées, services, comptes créés, implants bootkit, modification de binaires système.

### TA0004 — Élévation de privilèges
Passage d'un compte utilisateur à un compte administrateur ou SYSTEM. Techniques : exploitation de vulnérabilités locales, injection de processus, bypass UAC, manipulation de tokens, abus de sudo/SUID.

### TA0005 — Évasion des défenses
Contournement des mécanismes de sécurité. Techniques : obfuscation de fichiers, désactivation d'outils de sécurité, injection de processus, rootkits, utilisation de binaires légitimes (Living off the Land / LOLBins), timestomping.

### TA0006 — Accès aux identifiants
Vol de credentials. Techniques : Mimikatz (dump LSASS), keylogging, brute-force, Kerberoasting, DCSync, interception réseau, vol de cookies de session.

### TA0007 — Découverte
Exploration de l'environnement compromis. Techniques : énumération des utilisateurs, groupes, partages réseau, processus, services, registres, trust domains. Permet de planifier le mouvement latéral.

### TA0008 — Mouvement latéral
Propagation à travers le réseau interne. Techniques : pass-the-hash, pass-the-ticket, PsExec, RDP, WinRM, exploitation de services internes, SSH hijacking.

### TA0009 — Collecte
Rassemblement des données d'intérêt avant exfiltration. Techniques : capture d'écran, keylogging, collecte d'emails, accès aux partages réseau, clipboard, enregistrement audio/vidéo.

### TA0011 — Commande et contrôle (C2)
Communication avec les systèmes compromis. Techniques : protocoles applicatifs (HTTPS, DNS), tunneling, canaux chiffrés, domaines de relai, services web légitimes (Slack, Telegram, GitHub).

### TA0010 — Exfiltration
Extraction des données volées hors du réseau. Techniques : exfiltration via C2, via service cloud, via protocole alternatif (DNS tunneling, ICMP), compression et chiffrement avant envoi.

### TA0040 — Impact
Actions finales visant à nuire. Techniques : chiffrement des données (ransomware), effacement de données (wiper), déni de service, manipulation de données, défiguration.

## Utilisation pratique

### En défense (Blue Team)
- Mapper ses détections (SIEM, EDR) sur les techniques ATT&CK pour identifier les lacunes.
- Utiliser ATT&CK Navigator pour visualiser la couverture.
- Prioriser les détections sur les techniques les plus couramment observées.
- Évaluer les solutions de sécurité avec MITRE Engenuity ATT&CK Evaluations.

### En attaque (Red Team / Pentest)
- Structurer les scénarios d'attaque selon les tactiques.
- Simuler les TTP (Tactics, Techniques, Procedures) de groupes APT spécifiques.
- Utiliser les outils : Atomic Red Team (tests unitaires), Caldera (simulation automatisée), MITRE ATT&CK Navigator.

### Groupes APT référencés
ATT&CK documente plus de 130 groupes d'attaquants (APT28, APT29, Lazarus Group, FIN7, etc.) avec leurs TTP, outils et cibles habituelles. Ressource essentielle pour le Threat Intelligence.
