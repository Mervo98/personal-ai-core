# Bonnes pratiques Python

Guide des conventions, outils et techniques pour écrire du code Python robuste, maintenable et sécurisé.

## Typage statique

Python est dynamiquement typé, mais les annotations de type (PEP 484) permettent une vérification statique avec `mypy`, `pyright` ou `basedpyright`. Le typage améliore la documentation, l'autocomplétion et la détection d'erreurs avant l'exécution.

Conseils : annoter les signatures de fonctions publiques, utiliser `typing.Protocol` plutôt que l'héritage pour le duck typing, utiliser `TypeAlias` pour les types complexes, exploiter `TypedDict` pour les dictionnaires structurés. Depuis Python 3.10, préférer `X | None` à `Optional[X]` et `list[int]` à `List[int]`.

## Environnements virtuels et dépendances

Toujours isoler les dépendances avec un environnement virtuel (`python -m venv .venv`). Figer les versions dans `requirements.txt` (via `pip freeze`) ou utiliser `pyproject.toml` avec un gestionnaire moderne : `uv` (rapide, compatible pip), `poetry` ou `pdm`. Ne jamais installer de paquets dans le Python système.

Bonnes pratiques : séparer les dépendances de production et de développement, auditer régulièrement avec `pip-audit` ou `safety`, épingler les versions majeures et mineures (`sqlalchemy~=2.0`), vérifier les licences avec `liccheck`.

## Tests

### Outils et frameworks

- **pytest** : framework de test standard. Découverte automatique, fixtures, paramétrisation, plugins.
- **unittest.mock** : simulation d'objets pour isoler le code testé. `patch()`, `MagicMock`, `PropertyMock`.
- **coverage** : mesure la couverture de code. Viser 80-90 % sur le code métier critique.
- **hypothesis** : tests basés sur les propriétés — génère automatiquement des cas de test.

### Organisation

Placer les tests dans un répertoire `tests/` séparé. Nommer les fichiers `test_<module>.py`. Utiliser des fixtures pour le setup/teardown. Marquer les tests lents ou nécessitant des ressources externes avec `@pytest.mark`. Exécuter les tests dans la CI avant chaque merge.

## Programmation asynchrone

`asyncio` permet la concurrence sur les E/S (réseau, fichiers, base de données) avec un seul thread. Utiliser `async def` et `await` pour les fonctions asynchrones. Bibliothèques clés : `httpx` (client HTTP async), `asyncpg` (PostgreSQL), `aiofiles` (fichiers).

Pièges courants : ne pas mélanger code synchrone bloquant et code async (utiliser `run_in_executor` si nécessaire), ne pas oublier d'`await` une coroutine, limiter la concurrence avec `asyncio.Semaphore` pour éviter de surcharger les serveurs distants.

## Sécurité

### Injections

- **SQL** : ne jamais construire de requêtes par concaténation de chaînes. Utiliser les requêtes paramétrées (`text("select * from users where id = :id")` avec SQLAlchemy).
- **Commandes système** : éviter `os.system()` et `shell=True` dans `subprocess`. Passer les arguments comme une liste : `subprocess.run(["ls", "-la", path])`.
- **Modèles** : ne jamais passer de données utilisateur dans `eval()`, `exec()` ou `pickle.loads()`.

### Secrets et configuration

Stocker les secrets dans des variables d'environnement ou un fichier `.env` (jamais dans le code source). Utiliser `pydantic.SecretStr` pour éviter les fuites dans les logs. Ne jamais committer `.env`, clés SSH ou certificats. Utiliser `.gitignore` et des outils de détection comme `gitleaks`.

### Dépendances

Maintenir les dépendances à jour pour les correctifs de sécurité. Utiliser `pip-audit` pour détecter les vulnérabilités connues (CVE). Préférer les paquets avec un historique de maintenance actif et des releases signées.

## Packaging et distribution

Structure recommandée avec `pyproject.toml` (PEP 621) :

```
mon-projet/
  pyproject.toml
  src/
    mon_paquet/
      __init__.py
      core.py
  tests/
    test_core.py
```

Utiliser la disposition `src/` pour éviter les imports accidentels depuis le répertoire courant. Définir les points d'entrée dans `[project.scripts]`. Publier sur PyPI avec `python -m build` et `twine upload`.

## Outils de qualité

- **ruff** : linter et formateur ultra-rapide, remplace flake8 + isort + black.
- **mypy / pyright** : vérification statique des types.
- **pre-commit** : exécute les vérifications avant chaque commit git.
- **bandit** : analyse de sécurité statique du code Python.
