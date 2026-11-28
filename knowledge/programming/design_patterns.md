# Patrons de conception (Design Patterns)

Les patrons de conception sont des solutions éprouvées à des problèmes récurrents en conception logicielle. Ils sont classés en trois familles : créationnels, structurels et comportementaux.

## Patrons créationnels

### Singleton

Garantit qu'une classe n'a qu'une seule instance et fournit un point d'accès global. Utile pour les connexions de base de données, les fichiers de configuration ou les pools de threads. Attention : c'est un état global déguisé qui rend les tests difficiles. Préférer l'injection de dépendances quand c'est possible.

### Factory Method

Délègue la création d'objets à des sous-classes via une méthode dédiée. Le code appelant manipule une interface, sans connaître la classe concrète instanciée. Exemple : un `DocumentParser.create(format)` qui retourne un `PDFParser` ou un `HTMLParser` selon le format.

### Abstract Factory

Fournit une interface pour créer des familles d'objets liés sans spécifier leurs classes concrètes. Exemple : une factory d'interface graphique qui produit des boutons, menus et fenêtres cohérents pour Windows ou macOS.

### Builder

Sépare la construction d'un objet complexe de sa représentation. Permet de construire étape par étape avec une API fluide : `QueryBuilder().select("name").where("age > 18").order_by("name").build()`.

## Patrons structurels

### Decorator

Ajoute dynamiquement des responsabilités à un objet sans modifier sa classe. Les décorateurs Python (`@cache`, `@retry`, `@login_required`) en sont l'application directe. Chaque décorateur enveloppe l'objet et délègue les appels.

### Adapter

Convertit l'interface d'une classe en une autre interface attendue par le client. Utile pour intégrer une bibliothèque tierce dont l'API ne correspond pas au contrat interne. L'adaptateur traduit les appels sans modifier le code source d'origine.

### Repository

Encapsule la logique d'accès aux données derrière une interface de collection. Le code métier appelle `repository.find_by_id(id)` sans savoir si les données viennent d'une base SQL, d'une API REST ou d'un fichier. Facilite les tests avec des implémentations en mémoire.

### Proxy

Fournit un substitut qui contrôle l'accès à l'objet réel : proxy de cache (évite les appels réseau répétés), proxy de sécurité (vérifie les permissions), proxy distant (communique avec un serveur).

## Patrons comportementaux

### Observer

Définit une relation un-à-plusieurs : quand un objet change d'état, tous ses observateurs sont notifiés. Base des systèmes événementiels, des webhooks et du pattern pub/sub. En Python : signaux Django, événements asyncio.

### Strategy

Encapsule des algorithmes interchangeables derrière une interface commune. Le client choisit la stratégie à l'exécution. Exemple : un système de tri qui accepte différentes fonctions de comparaison, ou un module de paiement qui supporte Stripe, PayPal ou virement.

### Command

Encapsule une requête comme un objet, permettant de paramétrer les clients, mettre en file d'attente, journaliser ou annuler des opérations. Chaque commande a une méthode `execute()` et optionnellement `undo()`. Base des systèmes de tâches et des undo/redo.

## Architecture MVC et variantes

Le patron **Model-View-Controller** sépare les données (Model), la présentation (View) et la logique de contrôle (Controller). Variantes courantes : MVP (Model-View-Presenter) où le présenteur gère toute la logique UI, et MVVM (Model-View-ViewModel) utilisé dans les frameworks réactifs où le ViewModel expose des données observables.

## Principes SOLID associés

- **S** : Responsabilité unique — une classe, une raison de changer.
- **O** : Ouvert/fermé — ouvert à l'extension, fermé à la modification.
- **L** : Substitution de Liskov — une sous-classe remplace sa classe parente sans casser le contrat.
- **I** : Ségrégation des interfaces — préférer plusieurs interfaces spécifiques à une interface monolithique.
- **D** : Inversion des dépendances — dépendre des abstractions, pas des implémentations concrètes.
