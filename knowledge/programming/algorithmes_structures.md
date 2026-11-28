# Algorithmes et structures de données

Référence des algorithmes fondamentaux et des structures de données essentielles, avec leur complexité temporelle et spatiale.

## Complexité algorithmique (notation Big-O)

La complexité mesure la croissance du temps ou de l'espace en fonction de la taille de l'entrée `n` :

- **O(1)** : constant — accès à un élément par index, insertion dans une table de hachage.
- **O(log n)** : logarithmique — recherche dichotomique, opérations sur un arbre équilibré.
- **O(n)** : linéaire — parcours d'un tableau, recherche séquentielle.
- **O(n log n)** : quasi-linéaire — tri fusion, tri rapide en moyenne.
- **O(n²)** : quadratique — tri à bulles, tri par insertion sur données inversées.
- **O(2ⁿ)** : exponentiel — sous-ensembles, certains problèmes de backtracking.

## Algorithmes de tri

### Tri rapide (Quicksort)

Diviser pour régner : choisir un pivot, partitionner en éléments plus petits et plus grands, puis trier récursivement chaque partition. Complexité moyenne O(n log n), pire cas O(n²) avec un mauvais pivot. En pratique, le plus rapide des tris par comparaison grâce à la localité mémoire. Tri en place, non stable.

### Tri fusion (Mergesort)

Divise le tableau en deux moitiés, trie récursivement, puis fusionne. Complexité garantie O(n log n) dans tous les cas. Stable mais nécessite O(n) d'espace supplémentaire. Adapté au tri de listes chaînées et au tri externe (fichiers volumineux).

### Tri par insertion

Insère chaque élément à sa place dans la partie déjà triée. O(n²) en pire cas, mais O(n) sur données presque triées. Utilisé par Python (Timsort) pour les petites sous-séquences.

## Algorithmes de recherche

### Recherche dichotomique (Binary Search)

Sur un tableau trié, compare l'élément du milieu à la cible et élimine la moitié non pertinente à chaque étape. Complexité O(log n). Variantes : `bisect_left` et `bisect_right` en Python pour trouver le point d'insertion.

### Tables de hachage (Hash Tables)

Structure clé-valeur avec accès O(1) en moyenne. Utilise une fonction de hachage pour mapper les clés à des indices. Gestion des collisions par chaînage (listes) ou adressage ouvert (sondage linéaire/quadratique). En Python : `dict` et `set`.

## Structures de données

### Piles et files

- **Pile (Stack)** : LIFO (Last In, First Out). Opérations push/pop en O(1). Usage : évaluation d'expressions, backtracking, appels de fonctions.
- **File (Queue)** : FIFO (First In, First Out). Enqueue/dequeue en O(1) avec `collections.deque`. Usage : BFS, files de tâches, buffers.
- **File de priorité** : extraction du minimum en O(log n). Implémentée via un tas binaire (`heapq` en Python). Usage : Dijkstra, ordonnancement.

### Arbres

- **Arbre binaire de recherche (BST)** : chaque noeud a au plus deux enfants ; le sous-arbre gauche contient les valeurs inférieures, le droit les supérieures. Recherche, insertion, suppression en O(log n) si l'arbre est équilibré.
- **Arbre AVL / Rouge-Noir** : BST auto-équilibrés garantissant O(log n) pour toutes les opérations. Utilisés en interne par `TreeMap` (Java), `std::map` (C++).
- **B-Tree / B+Tree** : arbres multi-chemins optimisés pour le disque. Base des index de bases de données relationnelles. Chaque noeud contient plusieurs clés et pointe vers des pages disque.
- **Trie (arbre préfixe)** : stocke des chaînes caractère par caractère. Recherche de préfixe en O(m) où m est la longueur du mot. Usage : autocomplétion, dictionnaires, routage IP.

### Graphes

Représentation : **liste d'adjacence** (efficace en mémoire pour les graphes creux) ou **matrice d'adjacence** (accès O(1) pour vérifier une arête).

- **BFS (parcours en largeur)** : explore niveau par niveau avec une file. Trouve le plus court chemin en nombre d'arêtes. Complexité O(V + E).
- **DFS (parcours en profondeur)** : explore en profondeur avec une pile ou la récursion. Détecte les cycles, effectue le tri topologique. Complexité O(V + E).
- **Dijkstra** : plus court chemin depuis une source dans un graphe pondéré (poids positifs). Utilise une file de priorité. Complexité O((V + E) log V).
- **Bellman-Ford** : plus court chemin avec poids négatifs possibles. Complexité O(V × E). Détecte les cycles négatifs.

## Programmation dynamique

Technique de résolution qui décompose un problème en sous-problèmes qui se chevauchent, en mémorisant les résultats déjà calculés. Approches : top-down (récursion + mémoïsation) ou bottom-up (tableau itératif). Exemples classiques : suite de Fibonacci, problème du sac à dos, plus longue sous-séquence commune (LCS), distance d'édition (Levenshtein).
