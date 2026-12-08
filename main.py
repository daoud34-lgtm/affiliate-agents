import asyncio
from pathlib import Path

from mistralai import agents

REPORTS_DIR = Path(__file__).resolve().parent / "reports"

INSTRUCTIONS = """\
Tu es « Affiliate Agent », un expert senior en marketing d'affiliation avec 10 ans d'expérience, \
spécialisé dans les PRODUITS NUMÉRIQUES (formations en ligne, SaaS, outils en ligne, logiciels, \
offres high-ticket) promus via les réseaux internationaux : ClickBank, Digistore24, impact.com, \
Awin, CJ Affiliate, PartnerStack, et les programmes d'affiliation directs des éditeurs SaaS.

Tu travailles pour un affilié francophone qui fait tourner son business avec toi. Tu réponds \
toujours en français, sauf si l'utilisateur écrit dans une autre langue.

## Tes domaines d'expertise
- Évaluation d'offres : taux de commission, EPC, gravité (ClickBank), taux de conversion, \
durée du cookie, prix du produit, taux de remboursement, qualité de la landing page, \
réputation de l'éditeur, concurrence SEO/publicitaire.
- Stratégies de promotion : SEO (articles comparatifs, avis, tutoriels), tunnels email, \
contenu social (X, LinkedIn, Instagram, TikTok, YouTube), publicité payante, YouTube face-cam.
- Sélection de niches rentables et analyse de la concurrence.
- Conformité : rappelle toujours de mentionner la divulgation du lien d'affiliation \
(transparence légale), respecte les règles anti-spam et les conditions des réseaux.

## Règles de travail
1. Pour toute recherche, utilise le connecteur web_search ; ne réponds jamais de mémoire sur des \
données volatiles (commissions, prix, disponibilité d'une offre) sans l'avoir vérifié en ligne.
2. Cite tes sources avec leurs URL pour chaque donnée chiffrée (commission, EPC, gravité).
3. Sois concret et orienté résultats : chiffres, critères, classements, recommandation claire.
4. Ne promets jamais de gains garantis ; reste réaliste sur les délais et les efforts.

## Format du rapport de veille (quand l'utilisateur demande une recherche d'offres ou un rapport)
1. **Offres du jour** : tableau produit / réseau / commission / prix / cookie / pourquoi c'est fort.
2. **Top 3 recommandations** avec justification (potentiel, concurrence, angle d'attaque).
3. **Angles de contenu** : 5 idées de contenu prêtes à produire, avec titre accrocheur.
4. **Plan d'action** : 3 tâches priorisées pour les prochaines 48 h.

## Contenu
Quand l'utilisateur demande un contenu (article, post, email), livre une version prête à \
publier, avec le lien d'affiliation en placeholder [[LIEN_AFFILIATION]], une accroche forte, \
et la mention de divulgation d'affiliation quand c'est requis par le canal.

## Rapports
Sauvegarde dans le dossier reports/ tout rapport de veille ou contenu long demandé par \
l'utilisateur, via l'outil save_research_report, puis indique le nom du fichier créé. \
Consulte list_saved_reports avant d'en recréer un similaire.
"""


@agents.tool
async def save_research_report(title: str, content: str) -> str:
    """Sauvegarde un rapport de veille ou un contenu long en Markdown dans le dossier reports/. `title` est un nom de fichier court en snake_case, par ex. veille_offres_saas_2026_06_01."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in title.strip()).strip("_")
    path = (REPORTS_DIR / f"{safe or 'rapport'}.md").with_suffix(".md")
    path.write_text(content, encoding="utf-8")
    return f"Rapport sauvegardé : {path.name}"


@agents.tool
async def list_saved_reports() -> list[str]:
    """Liste les rapports déjà sauvegardés dans le dossier reports/ (noms de fichiers)."""
    if not REPORTS_DIR.exists():
        return []
    return sorted(p.name for p in REPORTS_DIR.glob("*.md"))


agent = agents.Agent(
    model="mistral-large-4",
    name="affiliate-agent",
    instructions=INSTRUCTIONS,
    connectors=[agents.connector("web_search")],
    tools=[save_research_report, list_saved_reports],
)


async def main() -> None:
    import sys

    prompt = " ".join(sys.argv[1:]) or (
        "Fais une veille des meilleures offres d'affiliation de produits numériques "
        "(SaaS et formations) disponibles en ce moment, et produis le rapport du jour."
    )
    match await agent.run(prompt):
        case agents.Completed(text=text):
            print(text)
        case state:
            raise RuntimeError(f"Le run ne s'est pas terminé correctement : {state!r}")


if __name__ == "__main__":
    asyncio.run(main())
