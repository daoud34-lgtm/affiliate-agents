# AutoPilot Affiliation — usine à vidéos sans visage

Génère automatiquement des vidéos verticales (TikTok / Shorts / Reels) pour ta stratégie d'affiliation
niche **création de sites** (Framer, Webflow, Carrd) :

- Voix off française de synthèse (aucune parole à enregistrer, aucun visage à montrer)
- Sous-titres dynamiques mot par mot gravés dans la vidéo
- Fond animé dégradé + mots-clés percutants
- MP4 9:16 prêt à poster + légendes TikTok / Instagram / YouTube générées
- Calendrier de publication 30 jours

## Installation

```bash
pip3 install -r requirements.txt
```

## Utilisation

```bash
python3 factory.py              # génère la 1re vidéo (test rapide)
python3 factory.py --id video-02   # une vidéo précise
python3 factory.py --all        # toutes les vidéos du plan (15)
python3 scheduler.py            # calendrier de publication 30 jours
```

Résultat dans `output/` :

```
output/video-01.mp4                  <- la vidéo prête à poster
output/video-01/caption_tiktok.txt   <- légende TikTok
output/video-01/caption_instagram.txt
output/video-01/caption_youtube.txt
output/video-01/checklist.txt        <- checklist de publication
output/calendrier-30-jours.md        <- planning jour par jour
```

## Ajouter / modifier des vidéos

Tout est dans `plan.json`. Pour une nouvelle vidéo, ajoute un objet :

```json
{
  "id": "video-16",
  "title": "Titre de la vidéo",
  "product": "Framer",
  "palette": ["#0F172A", "#4C1D95"],
  "beats": [
    { "kw": "ACCROCHE", "text": "Phrase d'accroche lue par la voix off." },
    { "kw": "CONTENU", "text": "Le corps du message." }
  ],
  "cta": "Le lien est dans ma bio.",
  "hashtags": ["#sanscode", "#framer"]
}
```

- `kw` : le gros mot-clé affiché à l'écran pendant la section
- `text` : ce que la voix off lit (écris comme tu parles)
- `cta` : toujours inclus en fin de vidéo
- voix modifiable via `"voice"` en haut du fichier (ex. `fr-FR-DeniseNeural` pour une voix féminine)

## Routine quotidienne (10 minutes)

1. `python3 factory.py` → la vidéo du jour
2. Poste-la sur TikTok, Shorts et Reels avec les légendes générées (2-3 min par plateforme)
3. Réponds aux commentaires de la veille
4. Note vues + clics dans ton tracker

## Avant de commencer : à faire une seule fois

1. Inscris-toi aux programmes d'affiliation (gratuits) :
   - Framer : framer.com → Creator Program (50 % récurrent 12 mois, via Dub)
   - Webflow : webflow.com/affiliates (50 % jusqu'à 12 mois, via PartnerStack)
   - Carrd : carrd.com → Referral Program (30 %)
2. Crée ta page lien-en-bio (Beacons ou Linktree, gratuits) avec tes 3 liens affiliés
3. Mets la mention **« Liens partenaires — commission sur inscription »** dans tes bios
   (obligatoire en France, loi influence 2023)

## Pourquoi la publication n'est pas automatisée

L'API officielle de publication TikTok nécessite une validation d'app longue à obtenir, et les outils
non officiels violent les CGU : risque de bannissement du compte qui rapporte. La génération est 100 %
automatisée ; le post manuel prend 30 secondes avec les légendes déjà écrites. C'est le compromis sûr.
Quand ton compte aura de l'audience, tu pourras brancher l'API officielle TikTok Content Posting.
