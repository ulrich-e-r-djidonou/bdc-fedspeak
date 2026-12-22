"""
04_market_data.py

Récupère les séries nécessaires à l'étude d'événement.

Publiées dans le dépôt :
  - API Valet de la Banque du Canada : rendements GoC 2, 5 et 10 ans, bons du
    Trésor 1, 3, 6 et 12 mois, taux cible, USD/CAD. La série FXUSDCAD ne
    commence qu'en 2017 ; elle est prolongée jusqu'en 2007 par le taux de midi
    IEXE0101 (moyenne de la journée ensuite, donc rupture de définition).
  - FRED : rendements du Trésor américain 2 et 10 ans (DGS2, DGS10), domaine public.

Gardées hors du dépôt (data/externe/, voir .gitignore), car les fournisseurs
d'indices n'autorisent pas la redistribution des niveaux :
  - Yahoo Finance : S&P/TSX (^GSPTSE) et S&P 500 (^GSPC).

Sorties : data/market/market_series.csv (format long)
          data/market/market_series_wide.csv (format large)
          data/externe/indices_boursiers.csv
"""

from __future__ import annotations

import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd
import requests

from commun import EXTERNE, MARKET, console_utf8

VALET = "https://www.bankofcanada.ca/valet/observations/{}/json"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"
DEBUT = "2001-01-01"

SERIES_VALET = {
    "GoC_2Y": "BD.CDN.2YR.DQ.YLD",
    "GoC_5Y": "BD.CDN.5YR.DQ.YLD",
    "GoC_10Y": "BD.CDN.10YR.DQ.YLD",
    "BT_1M": "TB.CDN.30D.MID",
    "BT_3M": "TB.CDN.90D.MID",
    "BT_6M": "TB.CDN.180D.MID",
    "BT_1Y": "TB.CDN.1Y.MID",
    "OvernightTarget": "V39079",
    "USDCAD_midi": "IEXE0101",
    "USDCAD_moyen": "FXUSDCAD",
}
SERIES_FRED = {"UST_2Y": "DGS2", "UST_10Y": "DGS10"}
INDICES = {"TSX": "^GSPTSE", "SPX": "^GSPC"}


def lire_valet(identifiant: str) -> pd.Series:
    r = requests.get(VALET.format(identifiant),
                     params={"start_date": DEBUT, "end_date": date.today().isoformat()},
                     timeout=60)
    r.raise_for_status()
    valeurs = {o["d"]: (o.get(identifiant) or {}).get("v") for o in r.json()["observations"]}
    s = pd.to_numeric(pd.Series(valeurs, dtype="object"), errors="coerce").dropna()
    if s.empty:
        raise RuntimeError(f"Aucune observation pour {identifiant}")
    s.index = pd.to_datetime(s.index)
    return s.sort_index()


def lire_fred(identifiant: str) -> pd.Series:
    r = requests.get(FRED, params={"id": identifiant, "cosd": DEBUT}, timeout=60)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text), na_values=".")
    return pd.Series(df.iloc[:, 1].values, index=pd.to_datetime(df.iloc[:, 0])).dropna()


def raccorder_usdcad(midi: pd.Series, moyen: pd.Series) -> pd.Series:
    """Taux de midi jusqu'à la veille de la première moyenne quotidienne."""
    return pd.concat([midi[midi.index < moyen.index[0]], moyen])


def lire_indices() -> pd.DataFrame:
    import yfinance as yf

    colonnes = {}
    for nom, symbole in INDICES.items():
        h = yf.Ticker(symbole).history(start="2008-06-01", auto_adjust=False)
        if h.empty:
            raise RuntimeError(f"Yahoo Finance n'a rien renvoyé pour {symbole}")
        h.index = h.index.tz_localize(None).normalize()
        colonnes[nom] = h["Close"]
    return pd.DataFrame(colonnes).rename_axis("date")


def main() -> None:
    console_utf8()
    # Une série Valet ou FRED absente arrête tout : la version précédente la
    # laissait simplement disparaître du fichier publié.
    with ThreadPoolExecutor(4) as pool:
        valet = dict(zip(SERIES_VALET, pool.map(lire_valet, SERIES_VALET.values())))
        fred = dict(zip(SERIES_FRED, pool.map(lire_fred, SERIES_FRED.values())))
    series = valet | fred
    series["USDCAD"] = raccorder_usdcad(series.pop("USDCAD_midi"), series.pop("USDCAD_moyen"))

    large = pd.DataFrame(series).sort_index().rename_axis("date")
    long = (large.melt(ignore_index=False, var_name="series", value_name="value")
            .dropna().reset_index()[["date", "series", "value"]]
            .sort_values(["series", "date"]))
    MARKET.mkdir(parents=True, exist_ok=True)
    long.to_csv(MARKET / "market_series.csv", index=False, encoding="utf-8")
    large.to_csv(MARKET / "market_series_wide.csv", encoding="utf-8")
    for nom, s in series.items():
        print(f"  {nom:16s} {len(s):5d} obs, {s.index[0].date()} à {s.index[-1].date()}")

    # Les indices boursiers viennent d'un service non officiel, qui refuse
    # parfois les serveurs d'intégration continue. L'étude d'événement le
    # signale et garde ses derniers résultats au lieu de bloquer la mise à jour.
    try:
        indices = lire_indices()
        EXTERNE.mkdir(parents=True, exist_ok=True)
        indices.to_csv(EXTERNE / "indices_boursiers.csv", encoding="utf-8")
        print(f"  TSX et S&P 500   {len(indices):5d} obs, jusqu'au {indices.index[-1].date()}")
    except Exception as erreur:  # noqa: BLE001 - toute panne du service mène au même repli
        print(f"::warning::Indices boursiers indisponibles ({erreur}). "
              "L'étude d'événement ne sera pas recalculée.")


if __name__ == "__main__":
    main()
