# BdC Fedspeak

Le ton des communiqués de la Banque du Canada déplace-t-il les marchés, au-delà de la décision de taux ? Étude d'événement sur 143 annonces, de janvier 2009 à décembre 2026.

Point de départ : [Wang, Zhang et Han (2026)](https://www.bankofcanada.ca/2026/04/sparks-at-bank-article-2026-10/), de la Banque du Canada, notent le ton de ces communiqués avec un modèle de langage, sans tester son effet sur les prix.

## Résultats (données arrêtées au 9 décembre 2026)

- **Les annonces déplacent les taux.** Le rendement à 2 ans varie 1,8 fois plus qu'un jour ordinaire, et 1,6 fois lors des statu quo.
- **Aucun effet du ton n'est détecté.** 0 test sur 8. Un effet de moins de 2,2 à 2,4 points de base par écart-type sur le 2 ans resterait invisible.
- **Il reste un indice fragile.** 40 spécifications sur 900 passent 5 %, ce que donne le hasard (41 en moyenne). Mais 39 viennent du ton supervisé, dans le sens attendu. L'indice s'efface quand on tient compte des marchés américains.
- **Taux et bourse vont en sens contraire** (corrélation de −0,35, contre −0,03 un jour ordinaire). Le résultat vient des 35 changements de taux, pas des statu quo.
- **Le ton n'améliore pas la prévision de la décision suivante**, une fois connue celle du jour.

Article : `article/article_ton_bdc_2026-12.docx`. Il remplace la note de mai 2026, dont les erreurs sont listées dans [docs/corrections.md](docs/corrections.md). Plan déposé avant les estimations : [docs/plan_analyse.md](docs/plan_analyse.md).

L'automatisation rafraîchit `data/`, `results/` et les figures les 5 et 20 du mois. L'article, lui, est une photographie datée.

## Chaîne de calcul

| Étape | Script |
|---|---|
| Communiqués | `01_scrape_boc.py`, `02_clean_text.py`, `02b_merge_rates.py` (date les décisions) |
| Ton | `03_tone_index.py` (lexique gelé), `03c_ton_supervise.py` (24 autres banques centrales) |
| Marchés | `04_market_data.py` ; `04b_dates_fomc.py`, à lancer une fois par an |
| Estimations | `05_event_study.py`, `05b_chocs_information.py`, `05c_prevision.py`, `05d_specifications.py`, `05e_changement_de_texte.py` |
| Figures et contrôles | `06_plot_tone.py`, `07_figures_resultats.py`, `verifier_donnees.py`, `verifier_figures.py` |

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Les scripts se lancent dans l'ordre du tableau (`01` avec `--mode full`).

## Données et licences

Communiqués et séries Valet de la Banque du Canada, rendements américains de FRED. Deux sources sont téléchargées à l'exécution dans `data/externe/`, hors dépôt : les phrases annotées de [Shah et coll. (2025)](https://arxiv.org/abs/2505.17048v2), sous licence CC BY-NC-SA 4.0, et les indices boursiers de Yahoo Finance. Code sous licence MIT.
