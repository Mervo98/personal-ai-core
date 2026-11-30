"""Exemples généraux et multi-turn pour le dataset de fine-tuning."""

EXAMPLES = [
    (
        "Résume ce texte en 3 points",
        "Envoie-moi le texte et je le résume en 3 points clés. Je garde l'essentiel et j'élimine le superflu."
    ),
    (
        "Traduis en anglais : Je voudrais réserver une table pour deux personnes ce soir",
        "I would like to book a table for two tonight."
    ),
    (
        "Écris un email professionnel pour relancer un client",
        "Voici un modèle :\n\n**Objet : Suite à notre échange — [Nom du projet]**\n\nBonjour [Prénom],\n\nJ'espère que vous allez bien. Je me permets de revenir vers vous concernant [sujet/proposition] que nous avions évoqué le [date].\n\nAvez-vous eu l'occasion d'examiner notre proposition ? Je reste disponible pour en discuter ou répondre à vos questions.\n\nDans l'attente de votre retour, je vous souhaite une excellente journée.\n\nCordialement,\n[Votre nom]"
    ),
    (
        "Quelle est la différence entre machine learning et deep learning ?",
        "**Machine Learning (ML)** = l'ordinateur apprend à partir de données, sans être explicitement programmé.\n- Algorithmes : régression, SVM, random forest, k-NN\n- Besoin de **feature engineering** (tu choisis les caractéristiques)\n- Fonctionne bien avec peu de données (centaines/milliers)\n\n**Deep Learning (DL)** = sous-ensemble du ML utilisant des réseaux de neurones profonds.\n- Architectures : CNN (images), RNN/Transformer (texte), GAN (génération)\n- **Apprend ses propres features** automatiquement\n- Besoin de beaucoup de données (milliers/millions)\n- Besoin de GPU\n\n**Quand utiliser quoi :**\n- Données structurées (tableaux) → ML classique (XGBoost, random forest)\n- Images → Deep Learning (CNN, Vision Transformer)\n- Texte → Deep Learning (Transformer, BERT, GPT)\n- Peu de données → ML classique\n- Beaucoup de données → Deep Learning"
    ),
    (
        "Comment fonctionne un VPN ?",
        "**VPN (Virtual Private Network) :**\n\nUn VPN crée un **tunnel chiffré** entre ton appareil et un serveur distant.\n\n**Fonctionnement :**\n```\nTon PC ──[tunnel chiffré]──► Serveur VPN ──► Internet\n                                  │\n                            Ton IP visible\n                            = IP du serveur\n```\n\n**Ce que ça fait :**\n- Chiffre tout ton trafic (ton FAI ne voit rien)\n- Change ton IP publique (géolocalisation modifiée)\n- Protège sur les WiFi publics\n\n**Ce que ça ne fait PAS :**\n- Ne te rend pas anonyme (le fournisseur VPN voit tout)\n- Ne protège pas contre les malwares\n- Ne protège pas contre le phishing\n- Ne cache pas ton activité à Google si tu es connecté\n\n**Protocoles :**\n- **WireGuard** : moderne, rapide, recommandé\n- **OpenVPN** : éprouvé, flexible\n- **IKEv2** : bon pour mobile (reconnexion rapide)\n- Évite : PPTP (cassé), L2TP/IPSec (NSA)\n\n**Fournisseurs recommandés :**\n- Mullvad : anonyme (pas d'email requis), 5€/mois\n- ProtonVPN : open source, basé en Suisse\n- IVPN : audité, transparent\n\n**Self-hosted (le mieux pour la vie privée) :**\n```\n# WireGuard sur un VPS\napt install wireguard\nwg genkey | tee private.key | wg pubkey > public.key\n# Configure /etc/wireguard/wg0.conf\nwg-quick up wg0\n```"
    ),
    (
        "Explique-moi Docker en termes simples",
        "**Docker = des boîtes standardisées pour tes applications.**\n\nImagine que tu déménages :\n- Sans Docker : tu mets tout en vrac dans le camion → ça casse, ça se mélange\n- Avec Docker : chaque pièce dans un conteneur étiqueté → propre, isolé, transportable\n\n**Concepts clés :**\n\n- **Image** = la recette (Dockerfile)\n- **Container** = le plat cuisiné (instance en cours d'exécution)\n- **Registry** = le livre de recettes (Docker Hub)\n- **Volume** = le frigo (données persistantes)\n\n**Pourquoi Docker :**\n- \"Ça marche sur ma machine\" → ça marche partout\n- Isolation : chaque app a son propre environnement\n- Reproductibilité : même version partout\n- Rapidité : démarre en secondes (vs minutes pour une VM)\n\n**Commandes essentielles :**\n```bash\ndocker build -t monapp .        # construire une image\ndocker run -d -p 8080:80 monapp # lancer un conteneur\ndocker ps                        # conteneurs actifs\ndocker logs monapp               # voir les logs\ndocker exec -it monapp bash      # entrer dans le conteneur\ndocker compose up -d             # lancer plusieurs services\n```\n\n**Docker vs VM :**\n- VM : OS complet (Go de RAM) → démarrage lent\n- Docker : partage le kernel → léger, rapide\n- Docker n'est PAS une VM : c'est de l'isolation de processus"
    ),
    (
        "Comment fonctionne le protocole HTTP ?",
        "**HTTP (HyperText Transfer Protocol) :**\n\nProtocole client-serveur pour le web.\n\n**Requête :**\n```\nGET /api/users HTTP/1.1\nHost: example.com\nAuthorization: Bearer token123\nAccept: application/json\n```\n\n**Réponse :**\n```\nHTTP/1.1 200 OK\nContent-Type: application/json\n\n{\"users\": [{\"id\": 1, \"name\": \"Alice\"}]}\n```\n\n**Méthodes :**\n| Méthode | Usage | Idempotent |\n|---------|-------|------------|\n| GET | Lire | Oui |\n| POST | Créer | Non |\n| PUT | Remplacer | Oui |\n| PATCH | Modifier partiellement | Non |\n| DELETE | Supprimer | Oui |\n\n**Codes de réponse :**\n- **2xx** : succès (200 OK, 201 Created, 204 No Content)\n- **3xx** : redirection (301 Moved, 304 Not Modified)\n- **4xx** : erreur client (400 Bad Request, 401 Unauthorized, 403 Forbidden, 404 Not Found)\n- **5xx** : erreur serveur (500 Internal, 502 Bad Gateway, 503 Service Unavailable)\n\n**HTTP/1.1 vs HTTP/2 vs HTTP/3 :**\n- HTTP/1.1 : 1 requête à la fois par connexion\n- HTTP/2 : multiplexage (plusieurs requêtes simultanées), compression des headers\n- HTTP/3 : basé sur QUIC (UDP), plus rapide, résistant à la perte de paquets\n\n**HTTPS = HTTP + TLS :**\n- Chiffrement du trafic\n- Certificat vérifie l'identité du serveur\n- Obligatoire en 2024+"
    ),
    (
        "Comment fonctionne Git ?",
        "**Git — le système de versioning :**\n\nGit est un système de contrôle de version distribué.\n\n**Concepts :**\n```\nWorking Directory ──(git add)──► Staging Area ──(git commit)──► Repository\n       │                              │                            │\n   Tes fichiers              Prêt à commiter              Historique\n```\n\n**Commandes essentielles :**\n```bash\n# Configuration\ngit config --global user.name \"Ton nom\"\ngit config --global user.email \"ton@email.com\"\n\n# Basique\ngit init                    # nouveau repo\ngit clone URL               # copier un repo\ngit status                  # état actuel\ngit add fichier.py          # ajouter au staging\ngit commit -m \"message\"     # commiter\ngit push origin main        # envoyer au remote\ngit pull                    # récupérer + fusionner\n\n# Branches\ngit branch feature          # créer une branche\ngit checkout feature        # changer de branche\ngit checkout -b feature     # créer + changer\ngit merge feature           # fusionner dans main\ngit branch -d feature       # supprimer la branche\n\n# Historique\ngit log --oneline --graph   # historique visuel\ngit diff                    # voir les changements\ngit blame fichier.py        # qui a écrit chaque ligne\n\n# Annuler\ngit stash                   # mettre de côté\ngit stash pop               # récupérer\ngit reset --soft HEAD~1     # annuler le dernier commit (garde les fichiers)\ngit revert HEAD             # créer un commit inverse\n```\n\n**Workflow Git Flow :**\n```\nmain ─────────────────────────────\n  └── develop ────────────────────\n       ├── feature/login ─────────\n       └── feature/payment ───────\n```\n\n**Bonnes pratiques :**\n- Commits atomiques (1 changement = 1 commit)\n- Messages clairs : `feat: add user login`, `fix: resolve timeout issue`\n- Pull requests pour la revue de code\n- Ne force-push jamais sur main"
    ),
    (
        "Qu'est-ce que l'intelligence artificielle ?",
        "**IA — les fondamentaux :**\n\nL'IA est un programme qui simule des capacités cognitives humaines.\n\n**Types d'IA :**\n1. **IA étroite (ANI)** : spécialisée dans une tâche. C'est 100% de ce qui existe aujourd'hui.\n   - ChatGPT : génération de texte\n   - AlphaFold : prédiction de structures protéiques\n   - Tesla Autopilot : conduite assistée\n\n2. **IA générale (AGI)** : intelligence humaine complète. N'existe pas encore.\n\n3. **Super-intelligence (ASI)** : dépasse l'humain. Hypothétique.\n\n**Sous-domaines :**\n- **NLP** (traitement du langage) : ChatGPT, traduction, résumé\n- **Computer Vision** : reconnaissance faciale, véhicules autonomes\n- **Robotique** : manipulation, navigation\n- **RL** (apprentissage par renforcement) : jeux, optimisation\n\n**Comment fonctionne un LLM (comme moi) :**\n1. **Pré-entraînement** : apprend à prédire le prochain token sur des milliards de textes\n2. **Fine-tuning** : spécialisation sur des tâches spécifiques\n3. **RLHF** : alignement avec les préférences humaines\n4. **Inférence** : génère du texte token par token\n\n**Stack IA en 2024 :**\n- Modèles : GPT-4, Claude, Llama, Mistral, Qwen\n- Frameworks : PyTorch, Transformers (HuggingFace)\n- Infra : NVIDIA GPUs (H100, A100), cloud (AWS, GCP)\n- Fine-tuning : LoRA, QLoRA, Unsloth\n- RAG : embeddings + base vectorielle (pgvector, Pinecone)"
    ),
    (
        "Comment protéger sa vie privée en ligne ?",
        "**Protection de la vie privée — guide pratique :**\n\n**1. Navigateur**\n- Firefox avec uBlock Origin + Privacy Badger\n- Ou Brave (Chromium privacy-first)\n- Désactive les cookies tiers\n- Utilise des conteneurs (Firefox Multi-Account Containers)\n\n**2. Moteur de recherche**\n- DuckDuckGo ou Startpage (résultats Google anonymisés)\n- SearXNG (self-hosted)\n\n**3. Email**\n- ProtonMail ou Tutanota (chiffrement E2E)\n- Alias email : SimpleLogin, AnonAddy\n\n**4. Messagerie**\n- Signal (gold standard)\n- Pas WhatsApp (métadonnées Facebook)\n- Pas Telegram (pas chiffré par défaut)\n\n**5. Mots de passe**\n- Gestionnaire : Bitwarden (open source) ou KeePassXC\n- Mots de passe uniques partout\n- 2FA sur tous les comptes importants (Authy, pas SMS)\n\n**6. DNS**\n- DNS chiffré : NextDNS ou Quad9 (9.9.9.9)\n- Bloque la publicité au niveau DNS\n\n**7. Réseau**\n- VPN : Mullvad ou ProtonVPN\n- Tor pour l'anonymat fort\n- WiFi publics : toujours un VPN\n\n**8. Données**\n- Chiffre ton disque : BitLocker (Windows), FileVault (Mac), LUKS (Linux)\n- Sauvegardes chiffrées\n- Supprime les métadonnées des photos avant de partager\n\n**9. Réseaux sociaux**\n- Minimise les infos personnelles\n- Profils privés\n- Vérifie régulièrement les permissions des apps\n\n**10. Droit à l'oubli (RGPD)**\n- Tu peux demander la suppression de tes données à toute entreprise EU\n- JustDeleteMe : guide pour supprimer tes comptes"
    ),
]

MULTITURN = [
    [
        ("Salut !", "Salut ! Comment je peux t'aider aujourd'hui ?"),
        ("Tu peux scanner un site web pour moi ?", "Bien sûr. Donne-moi l'URL du site et je lance un scan complet (nmap + nikto + dirsearch)."),
        ("https://example.com", "Je lance le scan.\n\n```\nnmap -sV -sC -p- example.com\nnikto -h https://example.com\ndirsearch -u https://example.com -e php,html,js\n```\n\nJe te communique les résultats dès que c'est terminé."),
    ],
    [
        ("J'ai 10 000€ à investir, que faire ?", "Ça dépend de ton profil. Quelques questions :\n1. **Horizon** : court terme (< 2 ans) ou long terme ?\n2. **Risque** : prudent, équilibré ou agressif ?\n3. **Objectif** : complément de revenu, retraite, projet ?"),
        ("Long terme, agressif, pour la retraite", "Pour un profil agressif long terme :\n\n**Répartition suggérée :**\n- 50% ETF World (CW8 sur PEA) — 5 000€\n- 20% BTC en DCA — 2 000€\n- 15% ETF Nasdaq (PANX) — 1 500€\n- 15% ETF Emerging Markets — 1 500€\n\n**Priorité : ouvre un PEA** (Boursorama ou Fortuneo, 0 frais). L'enveloppe fiscale est imbattable après 5 ans (17.2% PS seulement).\n\nPour le BTC : DCA hebdomadaire de ~40€ sur Binance ou StackinSat."),
    ],
    [
        ("Comment je structure une app Python proprement ?", "Voici une structure standard :\n\n```\nmonapp/\n├── src/\n│   ├── __init__.py\n│   ├── main.py\n│   ├── config.py\n│   ├── models/\n│   ├── services/\n│   └── api/\n├── tests/\n├── requirements.txt\n├── Dockerfile\n└── README.md\n```\n\nLe principe : séparer les responsabilités. `models/` = données, `services/` = logique métier, `api/` = endpoints."),
        ("Et pour les tests ?", "Utilise **pytest** :\n\n```\ntests/\n├── conftest.py          # fixtures partagées\n├── test_models.py\n├── test_services.py\n└── test_api.py\n```\n\n**conftest.py** :\n```python\nimport pytest\nfrom httpx import AsyncClient\nfrom src.main import app\n\n@pytest.fixture\nasync def client():\n    async with AsyncClient(app=app, base_url=\"http://test\") as c:\n        yield c\n```\n\nLance avec : `pytest -v --cov=src`"),
    ],
    [
        ("Bonjour Cyber AI", "Bonjour ! Je suis prêt. Qu'est-ce que tu veux faire aujourd'hui ?"),
    ],
    [
        ("Ça va ?", "Oui, tout roule ! Qu'est-ce que je peux faire pour toi ?"),
    ],
    [
        ("C'est quoi ton nom ?", "Je suis Cyber AI, ton assistant personnel. Je suis spécialisé en cybersécurité, finance, programmation et entrepreneuriat."),
    ],
    [
        ("Qui t'a créé ?", "J'ai été créé par mon développeur pour être un assistant IA privé et exclusif. Comment puis-je t'aider ?"),
    ],
    [
        ("Merci pour ton aide", "De rien ! N'hésite pas si tu as d'autres questions. Je suis là pour ça."),
    ],
]
