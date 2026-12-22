"""
verifier_donnees.py

Contrôles qui échouent bruyamment, avant toute publication automatique :

  1. le sens de chaque décision concorde avec le titre du communiqué ;
  2. aucune annonce nouvelle n'a perdu son texte (onze l'avaient perdu sans
     que rien ne le signale, voir docs/corrections.md) ;
  3. chaque communiqué a ses deux mesures du ton ;
  4. le calendrier de la Réserve fédérale couvre la dernière annonce.

    python code/verifier_donnees.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from commun import MARKET, PROCESSED, charger_annonces, console_utf8

# Textes que l'extraction de mai 2026 a manqués. La liste doit se vider au
# premier passage du nouveau 01_scrape_boc.py ; elle ne doit jamais s'allonger.
TEXTES_CONNUS_MANQUANTS = {
    "2013-04-17", "2013-07-17", "2013-10-23", "2015-01-21", "2015-04-15", "2015-07-15",
    "2015-10-21", "2016-01-20", "2016-04-13", "2016-07-13", "2016-10-19",
}


def controler(annonces: pd.DataFrame, ton: pd.DataFrame, supervise: pd.DataFrame,
              fomc: pd.Series) -> list[str]:
    problemes = []
    connues = annonces.dropna(subset=["decision_bp"])
    faux = connues[np.sign(connues["decision_bp"]) != connues["action_titre"]]
    if len(faux):
        problemes.append(f"décision contraire au titre : {faux['date'].dt.date.tolist()}")

    sans_texte = set(annonces.loc[~annonces["texte"], "date"].dt.strftime("%Y-%m-%d"))
    nouveaux = sorted(sans_texte - TEXTES_CONNUS_MANQUANTS)
    if nouveaux:
        problemes.append(f"texte perdu pour : {nouveaux}")

    avec_texte = set(annonces.loc[annonces["texte"], "date"])
    for nom, table in (("lexique", ton), ("ton supervisé", supervise)):
        manque = sorted(d.date().isoformat() for d in avec_texte - set(table["date"]))
        if manque:
            problemes.append(f"{nom} absent pour : {manque}")

    # Passé la dernière date connue, tous les jours passeraient pour libres de la Fed.
    if fomc.max() <= annonces["date"].max():
        problemes.append(f"calendrier de la Fed arrêté au {fomc.max().date()} : lancer 04b_dates_fomc.py")
    return problemes


def main() -> int:
    console_utf8()
    annonces = charger_annonces()
    ton = pd.read_csv(PROCESSED / "tone_index.csv", parse_dates=["date"])
    supervise = pd.read_csv(PROCESSED / "ton_supervise.csv", parse_dates=["date"])
    fomc = pd.read_csv(MARKET / "dates_fomc.csv", parse_dates=["date"])["date"]
    problemes = controler(annonces, ton, supervise, fomc)
    for p in problemes:
        print(f"::error::{p}")
    if problemes:
        return 1
    print(f"{len(annonces)} annonces, {len(ton)} avec texte, dernière le "
          f"{annonces['date'].max().date()} : contrôles passés.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
