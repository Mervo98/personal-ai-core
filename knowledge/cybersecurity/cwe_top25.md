# CWE Top 25 — Faiblesses logicielles les plus dangereuses

Le classement CWE (Common Weakness Enumeration) du MITRE répertorie les faiblesses logicielles les plus fréquentes et les plus exploitées. Voici les catégories principales du Top 25.

## Faiblesses liées à la validation des entrées

### CWE-787 — Écriture hors limites (Out-of-bounds Write)
Le programme écrit des données au-delà de la zone mémoire allouée. Cause de buffer overflow, corruption mémoire, exécution de code arbitraire. Langages C/C++ principalement touchés.

### CWE-79 — Cross-Site Scripting (XSS)
Injection de scripts dans des pages web vues par d'autres utilisateurs. Trois types : réfléchi (reflected), stocké (stored), basé sur le DOM. Permet le vol de cookies, le détournement de session, le phishing.

### CWE-89 — Injection SQL
Insertion de commandes SQL dans les entrées utilisateur. Permet la lecture, modification ou suppression de données, voire l'exécution de commandes système. Prévention : requêtes paramétrées, ORM, validation stricte.

### CWE-20 — Validation incorrecte des entrées
Absence ou insuffisance de vérification des données fournies par l'utilisateur. Racine de nombreuses autres faiblesses (injections, dépassements). Chaque entrée doit être validée en type, longueur, format et plage.

### CWE-78 — Injection de commandes OS
Données utilisateur insérées dans des commandes système (`os.system()`, `subprocess.call(shell=True)`). Permet l'exécution arbitraire de commandes. Prévention : ne jamais construire de commandes par concaténation, utiliser des API sans shell.

## Faiblesses liées à l'authentification et l'autorisation

### CWE-862 — Autorisation manquante
Le programme ne vérifie pas si l'utilisateur a le droit d'effectuer l'action demandée. Permet l'accès non autorisé aux données et fonctions. Chaque endpoint doit vérifier les permissions côté serveur.

### CWE-863 — Autorisation incorrecte
La vérification existe mais est mal implémentée. Exemples : vérification uniquement côté client, contrôle sur le rôle mais pas sur la ressource spécifique (IDOR).

### CWE-306 — Authentification manquante pour fonction critique
Fonctions sensibles (admin, configuration, suppression) accessibles sans authentification. Souvent trouvé dans les API REST et les interfaces d'administration.

### CWE-798 — Identifiants codés en dur (Hardcoded Credentials)
Mots de passe, clés API ou tokens intégrés directement dans le code source. Découvrables par rétro-ingénierie ou dans les dépôts publics. Utiliser des gestionnaires de secrets (Vault, variables d'environnement sécurisées).

## Faiblesses liées à la mémoire

### CWE-416 — Utilisation après libération (Use After Free)
Accès à une zone mémoire après sa libération. Peut mener à un crash, une corruption de données ou une exécution de code. Exploitation sophistiquée (heap spraying). Prévention : nullifier les pointeurs après free, utiliser des langages memory-safe (Rust).

### CWE-125 — Lecture hors limites (Out-of-bounds Read)
Lecture au-delà des limites d'un buffer. Peut exposer des données sensibles en mémoire (cf. Heartbleed, CVE-2014-0160). Prévention : vérification systématique des indices et tailles.

### CWE-476 — Déréférencement de pointeur nul
Accès à un pointeur NULL provoquant un crash (DoS). Dans certains cas exploitable pour l'exécution de code. Prévention : vérifications de nullité, types optionnels.

## Faiblesses liées à la conception

### CWE-434 — Upload de fichiers sans restriction
L'application accepte des fichiers uploadés sans vérifier leur type, contenu ou emplacement de stockage. Permet l'upload de webshells, de malware. Prévention : validation du type MIME et du contenu, stockage hors webroot, renommage.

### CWE-352 — Cross-Site Request Forgery (CSRF)
L'application exécute une action demandée par un site tiers au nom de l'utilisateur authentifié. Prévention : tokens CSRF synchronisés, attribut SameSite sur les cookies, vérification du header Origin/Referer.

### CWE-502 — Désérialisation non sécurisée
Données sérialisées non fiables reconstruites en objets sans validation. Permet l'exécution de code arbitraire (gadget chains). Langages touchés : Java, PHP, Python (pickle), .NET. Prévention : ne jamais désérialiser de données non fiables, utiliser des formats simples (JSON).

### CWE-22 — Traversée de répertoire (Path Traversal)
Manipulation de chemins de fichiers avec `../` pour accéder à des fichiers hors du répertoire prévu. Exemple : `GET /download?file=../../../etc/passwd`. Prévention : canonicalisation des chemins, liste blanche, chroot.

## Faiblesses cryptographiques

### CWE-327 — Algorithme cryptographique inadéquat
Utilisation de MD5, SHA-1, DES, RC4 ou d'algorithmes maison. Ces algorithmes ont des collisions ou des faiblesses connues. Utiliser : SHA-256+, AES-256, bcrypt/argon2, courbes elliptiques modernes.

### CWE-330 — Valeurs aléatoires insuffisamment robustes
Utilisation de `rand()`, `Math.random()` ou de graines prévisibles pour des fonctions de sécurité (tokens, clés). Utiliser : `/dev/urandom`, `secrets` (Python), `crypto.getRandomValues()` (JS).
