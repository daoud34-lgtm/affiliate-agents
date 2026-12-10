"""Genere un calendrier de publication de 30 jours a partir du plan.json."""
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
PLATFORMS = [
    ("TikTok + Shorts + Reel", "12h30"),
    ("TikTok + Shorts + Reel", "19h00"),
    ("TikTok + Shorts + Reel", "12h30"),
]


def main():
    with open(ROOT / "plan.json", encoding="utf-8") as f:
        plan = json.load(f)
    videos = plan["videos"]
    lines = [
        "# Calendrier de publication - 30 jours",
        "",
        "Chaque jour : 1 video generee par factory.py, postee sur les 3 plateformes.",
        "Regle : a J14, repere tes 3 meilleures videos et refais des variantes.",
        "",
        "| Jour | Date | Video | Titre | Plateformes | Heure |",
        "|---|---|---|---|---|---|",
    ]
    start = date.today()
    for i in range(30):
        v = videos[i % len(videos)]
        platform, hour = PLATFORMS[i % len(PLATFORMS)]
        lines.append(
            f"| J{i + 1} | {start + timedelta(days=i)} | {v['id']} | {v['title']} | {platform} | {hour} |"
        )
    out = ROOT / "output" / "calendrier-30-jours.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Calendrier ecrit : {out}")


if __name__ == "__main__":
    main()
