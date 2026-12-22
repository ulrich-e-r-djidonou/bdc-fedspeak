"""
verifier_donnees.py

Contrôles qui échouent bruyamment, avant toute publication automatique :

  1. le sens de chaque décision concorde avec le titre du communiqué ;
  2. aucune annonce n'a perdu son texte (onze l'avaient perdu sans que rien
     ne le signale, voir docs/corrections.md) ;
  3. chaque communiqué a ses deux mesures du ton ;
  4. le calendrier de la Réserve fédérale couvre la dernière annonce.

    python code/verifier_donnees.py
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from commun import MARKET, PROCESSED, charger_annonces, console_utf8


def controler(annonces: pd.DataFrame, ton: pd.DataFrame, supervise: pd.DataFrame,
              fomc: pd.Series) -> list[str]:
    problemes = []
    connues = annonces.dropna(subset=["decision_bp"])
    faux = connues[np.sign(connues["decision_bp"]) != connues["action_titre"]]
    if len(faux):
        problemes.append(f"décision contraire au titre : {faux['date'].dt.date.tolist()}")

    sans_texte = sorted(annonces.loc[~annonces["texte"], "date"].dt.strftime("%Y-%m-%d"))
    if sans_texte:
        problemes.append(f"texte perdu pour : {sans_texte}")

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
