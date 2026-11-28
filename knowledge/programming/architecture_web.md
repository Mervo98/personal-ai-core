# Architecture web

Principes et composants d'une architecture web moderne : protocoles, styles d'API, authentification, mise en cache, déploiement.

## Styles d'API

### REST (Representational State Transfer)

Architecture basée sur les ressources identifiées par des URL. Utilise les méthodes HTTP : GET (lecture), POST (création), PUT/PATCH (modification), DELETE (suppression). Principes : sans état (stateless), interface uniforme, représentation des ressources en JSON.

Bonnes pratiques REST : utiliser des noms pluriels pour les ressources (`/users/{id}`), versionner l'API (`/v1/users`), retourner les codes HTTP appropriés (201 Created, 404 Not Found, 422 Unprocessable Entity), paginer les listes, utiliser HATEOAS pour la découverte.

### GraphQL

Langage de requête développé par Meta. Le client demande exactement les champs nécessaires en une seule requête, évitant le sur-chargement (over-fetching) et le sous-chargement (under-fetching) typiques de REST. Utilise un schéma typé avec des queries (lecture), mutations (écriture) et subscriptions (temps réel).

Avantages : flexibilité côté client, typage fort, introspection. Inconvénients : complexité de mise en cache (une seule URL), risque de requêtes coûteuses (limiter la profondeur et la complexité), courbe d'apprentissage.

### gRPC

Protocole de communication binaire basé sur Protocol Buffers (protobuf) et HTTP/2. Très performant pour la communication inter-services (microservices). Supporte le streaming bidirectionnel. Utilisé par Google, Netflix, Kubernetes. Moins adapté pour les clients web (nécessite gRPC-Web).

## Authentification et autorisation

### JWT (JSON Web Tokens)

Token signé contenant des claims (identité, rôle, expiration). Transmis dans le header `Authorization: Bearer <token>`. Avantages : sans état côté serveur, vérifiable sans requête à la base. Inconvénients : non révocable avant expiration (sauf liste noire), taille du token.

Structure : header (algorithme) + payload (claims) + signature. Utiliser des durées de vie courtes (15 min) avec un refresh token (rotation). Ne jamais stocker de données sensibles dans le payload (il est seulement encodé en base64, pas chiffré).

### OAuth 2.0 et OpenID Connect

OAuth 2.0 est un framework d'autorisation déléguée : un utilisateur autorise une application tierce à accéder à ses ressources sans partager son mot de passe. Flux principaux : Authorization Code (applications web), PKCE (applications mobiles/SPA), Client Credentials (machine-to-machine).

OpenID Connect (OIDC) ajoute une couche d'identité à OAuth 2.0 : le serveur retourne un ID token (JWT) contenant l'identité de l'utilisateur en plus du token d'accès.

### Sessions et cookies

Approche classique : le serveur stocke l'état de session (en mémoire, Redis ou base) et transmet un identifiant via un cookie. Flags importants : `HttpOnly` (inaccessible au JavaScript), `Secure` (HTTPS uniquement), `SameSite=Strict` (protection CSRF).

## Microservices

Architecture où l'application est découpée en services indépendants, chacun responsable d'un domaine métier. Chaque service a sa propre base de données, communique par API REST/gRPC ou messages asynchrones (RabbitMQ, Kafka).

Avantages : déploiement indépendant, scalabilité ciblée, choix technologique par service. Inconvénients : complexité opérationnelle (réseau, observabilité, transactions distribuées), latence inter-services.

Patterns essentiels : API Gateway (point d'entrée unique), Circuit Breaker (tolérance aux pannes), Saga (transactions distribuées), Service Discovery, Sidecar/Service Mesh (Istio, Linkerd).

## Mise en cache

### Niveaux de cache

- **Navigateur** : headers `Cache-Control`, `ETag`, `Last-Modified`. Le client ne refait pas la requête si la réponse est en cache.
- **CDN** : cache en périphérie (Cloudflare, AWS CloudFront). Réduit la latence pour les contenus statiques et les API publiques.
- **Reverse proxy** : Nginx, Varnish. Cache les réponses du serveur applicatif.
- **Application** : Redis ou Memcached. Cache les résultats de requêtes coûteuses, les sessions, les calculs fréquents.
- **Base de données** : cache de requêtes, vues matérialisées, index couvrants.

### Stratégies d'invalidation

- **TTL (Time-To-Live)** : expiration automatique après une durée fixe.
- **Cache-aside** : l'application lit le cache, en cas de miss lit la source et remplit le cache.
- **Write-through** : chaque écriture met à jour le cache et la source simultanément.
- **Write-behind** : les écritures vont au cache, puis sont propagées à la source de manière asynchrone.

## CI/CD (Intégration et déploiement continus)

Pipeline type : commit → lint + tests → build → deploy staging → tests d'intégration → deploy production.

Outils courants : GitHub Actions, GitLab CI, Jenkins, CircleCI. Conteneurisation avec Docker, orchestration avec Kubernetes ou Docker Compose pour le développement.

Bonnes pratiques : déploiements blue-green ou canary pour limiter les risques, rollback automatique en cas d'échec des health checks, infrastructure as code (Terraform, Ansible), monitoring et alertes (Prometheus, Grafana).

## Équilibrage de charge (Load Balancing)

Distribue les requêtes entrantes entre plusieurs instances du serveur applicatif. Algorithmes : round-robin, least connections, IP hash, weighted. Outils : Nginx, HAProxy, AWS ALB. Couplé aux health checks pour retirer automatiquement les instances défaillantes.
