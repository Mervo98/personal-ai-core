# OWASP Top 10 — Édition 2021

Référence mondiale des risques de sécurité les plus critiques pour les applications web, publiée par l'Open Web Application Security Project.

## A01 — Contrôle d'accès défaillant (Broken Access Control)

Un utilisateur peut accéder à des ressources ou fonctions au-delà de ses permissions. Exemples : modification de l'identifiant dans l'URL pour accéder au compte d'un autre (IDOR), élévation de privilèges, accès à l'API d'administration sans authentification. Contre-mesures : refus par défaut, vérification côté serveur de chaque requête, principe du moindre privilège.

## A02 — Défaillances cryptographiques (Cryptographic Failures)

Données sensibles (mots de passe, numéros de carte, données médicales) transmises ou stockées en clair ou avec un chiffrement faible. Exemples : HTTP au lieu de HTTPS, MD5/SHA-1 pour les mots de passe, clés codées en dur. Contre-mesures : TLS partout, bcrypt/argon2 pour les mots de passe, AES-256-GCM pour le chiffrement au repos, rotation des clés.

## A03 — Injection

Données non fiables envoyées à un interpréteur (SQL, LDAP, OS, XPath). L'injection SQL reste la plus courante : `' OR 1=1 --`. Contre-mesures : requêtes paramétrées (prepared statements), validation stricte des entrées, échappement contextuel, ORM avec liaison de paramètres.

## A04 — Conception non sécurisée (Insecure Design)

Failles architecturales absentes dès la conception, impossibles à corriger par un simple patch. Exemples : absence de limitation de débit sur la réinitialisation de mot de passe, logique métier contournable. Contre-mesures : modélisation des menaces (STRIDE, PASTA), revue d'architecture, cas d'abus dans les user stories.

## A05 — Mauvaise configuration de sécurité (Security Misconfiguration)

Paramètres par défaut laissés en production, fonctionnalités inutiles activées, messages d'erreur détaillés exposés. Exemples : répertoire `.git` accessible, compte admin par défaut, en-têtes de sécurité absents. Contre-mesures : durcissement systématique, automatisation de la configuration (IaC), audit régulier, suppression des composants inutilisés.

## A06 — Composants vulnérables et obsolètes

Bibliothèques, frameworks ou systèmes d'exploitation avec des CVE connues non corrigées. Exemple : Log4Shell (CVE-2021-44228). Contre-mesures : inventaire des dépendances (SBOM), outils d'analyse (Dependabot, Snyk, Trivy), politique de mise à jour, veille CVE.

## A07 — Défaillances d'identification et d'authentification

Mécanismes d'authentification faibles ou mal implémentés. Exemples : mots de passe faibles autorisés, absence de MFA, session non invalidée après déconnexion, brute-force non limité. Contre-mesures : MFA, politique de mots de passe robuste, verrouillage de compte, tokens de session aléatoires et éphémères.

## A08 — Défaillances d'intégrité logicielle et des données

Code ou données modifiés sans vérification. Exemples : mises à jour sans signature, désérialisation non sécurisée, pipeline CI/CD compromis (supply chain attack). Contre-mesures : signatures numériques, vérification d'intégrité (checksums, SRI), revue des dépendances, pipeline sécurisé.

## A09 — Défaillances de journalisation et de surveillance

Événements de sécurité non enregistrés ou non surveillés, rendant la détection d'intrusion impossible. Contre-mesures : journaliser les authentifications, les accès refusés, les erreurs critiques ; centraliser les logs (SIEM) ; mettre en place des alertes ; tester la détection lors des pentests.

## A10 — Falsification de requête côté serveur (SSRF)

L'application récupère une ressource distante à partir d'une URL fournie par l'utilisateur sans validation. L'attaquant peut scanner le réseau interne, accéder à des métadonnées cloud (169.254.169.254), ou atteindre des services non exposés. Contre-mesures : liste blanche des URL autorisées, bloquer les adresses internes, segmentation réseau.
