# VoxLab

Prototype local d’un chat vocal en français avec deux agents spécialisés :

- **agent dépôt** : fichiers et commandes de test dans un conteneur Docker limité au dépôt ;
- **agent PC** : informations système, fichiers de `%USERPROFILE%\VoxLab-Playground` et ouverture du Bloc-notes ou de la Calculatrice sous Windows.

Une interface web limitée à `127.0.0.1` affiche la transcription, les outils, les arguments et les approbations. **La voix ne suffit jamais à approuver une action.**

## Sécurité du prototype

- mode `simulated` par défaut, sans appel Mistral et sans action réelle ;
- mode `real` réservé à Windows et à une activation explicite ;
- tous les outils des agents sont en `permission_mode="ask"` ;
- dépôt monté seul dans Docker, réseau désactivé, `.git` monté en lecture seule ;
- commandes limitées à Git en lecture et aux tests allowlistés ;
- aucune administration Windows, aucun shell PC arbitraire, registre, souris, clavier ou capture d’écran ;
- fichiers sensibles, liens symboliques et chemins hors des dossiers autorisés refusés ;
- serveur local avec cookie HttpOnly `SameSite=Strict` et vérification de l’origine ;
- aucun enregistrement audio et suppression des événements locaux après sept jours.

Ce prototype n’est pas une frontière de sécurité contre un acteur local malveillant. Utilisez uniquement des dépôts et dossiers jetables.

## Prérequis

- Windows pour le mode réel ;
- Python 3.12 et [`uv`](https://docs.astral.sh/uv/) ;
- Docker Desktop pour l’agent dépôt réel ;
- un microphone et des haut-parleurs ;
- une clé API Mistral configurée localement dans `MISTRAL_API_KEY`.

Configuration réelle minimale :

- dépôt : `%USERPROFILE%\VoxLab` ;
- dossier PC : `%USERPROFILE%\VoxLab-Playground` ;
- applications : Bloc-notes et Calculatrice.

Les variables `VOXLAB_REPO_PATH`, `VOXLAB_PLAYGROUND_PATH` et `VOXLAB_DATABASE_PATH` permettent de modifier ces chemins sans modifier le code.

## Essayer sans action réelle

```powershell
uv sync
uv run python -m voxlab --mode simulated
```

Ouvrez l’URL locale affichée, démarrez la session puis envoyez par exemple :

- `dépôt, montre le statut Git` ;
- `dépôt, montre le diff` ;
- `PC, donne les informations système` ;
- `PC, ouvre la Calculatrice`.

Chaque action simulée attend votre clic **Approuver** ou **Refuser**.

## Activer le mode réel sous Windows

Vérifiez d’abord les chemins et le contenu des dossiers autorisés, puis installez le support audio :

```powershell
uv sync --extra audio
$env:MISTRAL_API_KEY="votre-clé-locale"
uv run python -m voxlab --mode real
```

Le mode réel utilise le microphone, les haut-parleurs, l’API Mistral, Docker et les adaptateurs Windows. Il reste soumis à l’approbation de chaque outil. N’utilisez pas de dépôt ou de dossier contenant des données sensibles.

## Tests et vérification

```powershell
uv run pytest
uv run ruff check .
uv run python -m compileall -q voxlab
```

Les tests utilisent des contrôleurs simulés. Le support audio réel et l’adaptateur Windows doivent être validés sur votre PC ; ils ne sont pas exécutables dans l’environnement Linux utilisé pour le développement.

Pour inclure le test d’intégration Docker réel sur votre machine :

```powershell
$env:VOXLAB_TEST_DOCKER="1"
uv run pytest tests/test_docker_integration.py -q
```

## Limites

- pas d’intégration native à Vibe Desktop ;
- pas de WhatsApp ni de déploiement managé ;
- pas de contrôle souris/clavier/écran ;
- pas de PowerShell arbitraire ni de droits administrateur ;
- pas de push Git depuis la session vocale ;
- la saisie texte est réservée au mode simulation.
