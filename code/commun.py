"""
commun.py

Chemins, datation des décisions et fenêtres d'événement partagés par tous
les scripts.

La datation est le point fragile du projet. La série V39079 donne le taux
cible EN VIGUEUR un jour donné, pas le taux ANNONCÉ ce jour-là : jusqu'en
2020 les deux coïncident, depuis 2022 un changement ne prend effet que le
lendemain de l'annonce. Lire la série à la date de l'annonce attribuait donc
chaque décision récente au communiqué suivant. Une décision se mesure ici par
l'écart entre la première observation postérieure à l'annonce et la dernière
observation antérieure, ce qui est juste dans les deux régimes.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
MARKET = ROOT / "data" / "market"
EXTERNE = ROOT / "data" / "externe"  # téléchargé à l'exécution, hors dépôt
RESULTS = ROOT / "results"
FIGURES = ROOT / "article" / "figures"

# Date du dernier ajustement du lexique (commit 6e812d9). Tout communiqué
# postérieur est un vrai test hors échantillon pour l'indice.
GEL_LEXIQUE = pd.Timestamp("2026-04-30")

# Décisions antérieures à V39079 (qui débute le 2009-04-21) : taux avant et
# après, lus dans le titre et la première phrase des trois communiqués.
DECISIONS_AVANT_V39079 = {
    "2009-01-20": (1.50, 1.00),
    "2009-03-03": (1.00, 0.50),
    "2009-04-21": (0.50, 0.25),
}

# Le Rapport sur la politique monétaire paraît le jour même de l'annonce
# depuis le 23 janvier 2013 (note d'information du communiqué du 2012-12-04) ;
# auparavant il suivait d'un ou deux jours.
RPM_MEME_JOUR_DEPUIS = pd.Timestamp("2013-01-23")
MOIS_RPM = (1, 4, 7, 10)


def console_utf8() -> None:
    """Évite les UnicodeEncodeError de la console Windows (cp1252)."""
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")


def action_du_titre(titre: str) -> int:
    """Sens de la décision d'après le titre : -1 baisse, 0 statu quo, +1 hausse."""
    t = titre.lower()
    if re.search(r"\b(lowers?|reduces?|cuts?)\b", t):
        return -1
    if re.search(r"\b(increases?|raises?)\b", t):
        return 1
    return 0


def taux_autour(cible: pd.Series, date: pd.Timestamp) -> tuple[float, float]:
    """Taux cible avant et après une annonce. NaN si la série ne va pas assez loin."""
    cle = date.strftime("%Y-%m-%d")
    if cle in DECISIONS_AVANT_V39079:
        return DECISIONS_AVANT_V39079[cle]
    avant = cible[cible.index < date]
    apres = cible[cible.index > date]
    return (
        float(avant.iloc[-1]) if len(avant) else np.nan,
        float(apres.iloc[0]) if len(apres) else np.nan,
    )


def variation_fenetre(serie: pd.Series, date: pd.Timestamp, avant: int = 1,
                      apres: int = 1, log: bool = False) -> float:
    """Variation entre la clôture J-avant et la clôture J+apres, en jours cotés.

    J est la date d'annonce. `apres=0` s'arrête à la clôture du jour même.
    Une série non cotée le jour J (férié américain) prend sa dernière valeur
    connue : la fenêtre reste alignée sur le calendrier canadien de l'appelant.
    """
    s = serie.dropna()
    pos = s.index.searchsorted(date, side="left")  # première obs >= J
    i0 = pos - avant
    if pos < len(s) and s.index[pos] == date:
        i1 = pos + apres
    else:
        i1 = pos - 1 + apres
    if i0 < 0 or i1 >= len(s) or i1 < 0:
        return np.nan
    a, b = s.iloc[i0], s.iloc[i1]
    return float(100 * np.log(b / a)) if log else float(b - a)


def charger_marche() -> pd.DataFrame:
    m = pd.read_csv(MARKET / "market_series_wide.csv", parse_dates=["date"])
    return m.set_index("date").sort_index()


def charger_annonces() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "annonces.csv", parse_dates=["date"])


def nombre_fr(x: float, dec: int = 2, signe: bool = False) -> str:
    """Nombre à la française : virgule décimale, vrai signe moins."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "n. d."
    t = f"{x:+.{dec}f}" if signe else f"{x:.{dec}f}"
    if float(t) == 0:
        t = t.lstrip("+-")
    return t.replace("-", "\u2212").replace(".", ",")
