"""
04b_dates_fomc.py

Dates des décisions régulières de la Réserve fédérale (dernier jour de chaque
réunion du FOMC), pour repérer les annonces canadiennes dont la fenêtre
contient aussi une décision américaine.

Le calendrier est publié plus d'un an d'avance : ce script se relance à la
main une fois l'an, il ne fait pas partie de la mise à jour automatique.

Sources : federalreserve.gov, fomchistorical{année}.htm (réunions de plus de
          cinq ans) et fomccalendars.htm (années récentes et à venir).
Sortie  : data/market/dates_fomc.csv
"""

from __future__ import annotations

import html
import re
import time
from datetime import date

import pandas as pd
import requests

from commun import MARKET, console_utf8

BASE = "https://www.federalreserve.gov/monetarypolicy/"
HEADERS = {"User-Agent": "Mozilla/5.0 (academic-research; bdc-fedspeak)"}
PREMIERE_ANNEE = 2009

NOMS = "January February March April May June July August September October November December".split()
MOIS = {m: i + 1 for i, m in enumerate(NOMS)} | {m[:3]: i + 1 for i, m in enumerate(NOMS)}

HISTORIQUE_RE = re.compile(
    r"^([A-Z][a-z]+)(?:/([A-Z][a-z]+))?\s+(\d+)(?:\s*-\s*(?:([A-Z][a-z]+)\s+)?(\d+))?"
    r"\s*Meeting\s*-\s*(\d{4})$"
)


def lire_historique(page: str, source: str) -> list[dict]:
    """Titres du type « April 30-May 1 Meeting - 2013 » ; les réunions
    imprévues, annulées ou tenues par téléphone portent une autre mention."""
    lignes = []
    for titre in re.findall(r"<h5[^>]*>\s*([^<]*?)\s*</h5>", page):
        titre = re.sub(r"\s+", " ", html.unescape(titre)).strip()
        m = HISTORIQUE_RE.match(titre)
        if m:
            m1, m1b, j1, m2, j2, an = m.groups()
            lignes.append({"date": date(int(an), MOIS[m2 or m1b or m1], int(j2 or j1)),
                           "libelle_source": titre, "source": source})
    return lignes


def lire_calendrier(page: str, source: str) -> list[dict]:
    lignes = []
    for bloc in re.split(r"(?=<h4><a[^>]*>\d{4} FOMC Meetings)", page)[1:]:
        an = int(re.search(r"(\d{4}) FOMC Meetings", bloc).group(1))
        for mois, jours in re.findall(
            r"fomc-meeting__month[^>]*>\s*<strong>([^<]*)</strong>.*?"
            r"fomc-meeting__date[^>]*>\s*([^<]*)<", bloc, flags=re.S,
        ):
            m = re.fullmatch(r"(\d+)(?:-(\d+))?\*?", jours.strip())
            if m:  # exclut « 22 (notation vote) »
                lignes.append({
                    "date": date(an, MOIS[mois.split("/")[-1].strip()], int(m.group(2) or m.group(1))),
                    "libelle_source": f"{mois} {jours.strip()} {an}", "source": source})
    return lignes


def main() -> None:
    console_utf8()
    lignes = []
    calendrier = requests.get(BASE + "fomccalendars.htm", headers=HEADERS, timeout=30)
    calendrier.raise_for_status()
    recentes = lire_calendrier(calendrier.text, BASE + "fomccalendars.htm")
    premiere_recente = min(l["date"].year for l in recentes)
    for an in range(PREMIERE_ANNEE, premiere_recente):
        url = f"{BASE}fomchistorical{an}.htm"
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        lignes += lire_historique(r.text, url)
        time.sleep(0.5)
    out = pd.DataFrame(lignes + recentes).sort_values("date")

    par_an = pd.to_datetime(out["date"]).dt.year.value_counts().sort_index()
    # Huit réunions régulières par an ; en 2020, celle des 17 et 18 mars a été annulée.
    attendu = {an: (7 if an == 2020 else 8) for an in par_an.index}
    if par_an.to_dict() != attendu:
        raise SystemExit(f"Nombre de réunions inattendu : {par_an.to_dict()}")
    out.to_csv(MARKET / "dates_fomc.csv", index=False, encoding="utf-8")
    print(f"{len(out)} réunions, {out['date'].min()} à {out['date'].max()}")


if __name__ == "__main__":
    main()
