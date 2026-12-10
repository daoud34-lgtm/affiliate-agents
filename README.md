# Affiliate Agent

Agent IA expert en marketing d'affiliation (produits numériques) propulsé par le
[Mistral Agents SDK](https://docs.mistral.ai). Il fait la veille des meilleures offres
(ClickBank, Digistore24, impact.com, Awin, CJ Affiliate, PartnerStack...), rédige des
contenus prêts à publier (articles, posts, emails) et produit des rapports d'action
quotidiens, sauvegardés en Markdown dans `reports/`.

## Commandes

```bash
# Discuter avec l'agent (nécessite MISTRAL_API_KEY dans .env)
uv run --env-file .env agents chat

# Recherche d'offres en une commande
uv run --env-file .env python main.py

# Diagnostics de l'agent
uv run agents info

# Déploiement géré par Mistral (après git push)
uv run --env-file .env agents deploy
```

## Capacités

- **Connecteur `web_search`** : recherche web et lecture de pages pour vérifier chaque
  donnée (commissions, EPC, gravité) avant de la rapporter.
- **`save_research_report`** : sauvegarde un rapport/contenu en Markdown dans `reports/`.
- **`list_saved_reports`** : liste les rapports déjà produits.

## Modèle de mission type

> « Fais une veille des meilleures offres SaaS à commission récurrente cette semaine,
> recommande les 3 meilleures, et écris un post LinkedIn pour la première. »

## Module `video-factory`

Usine à vidéos d'affiliation sans visage : génération automatique de vidéos verticales
(TikTok / Shorts / Reels) avec voix off TTS française, sous-titres mot à mot et fond animé,
à partir des scripts de `video-factory/plan.json`.

```bash
cd video-factory
pip install -r requirements.txt
python3 factory.py          # génère la vidéo du jour
python3 factory.py --all    # les 15 vidéos du plan
python3 scheduler.py        # calendrier de publication 30 jours
```

Une vidéo de démonstration est incluse dans `video-factory/output/video-01.mp4`.
Détails dans [`video-factory/README.md`](video-factory/README.md).
