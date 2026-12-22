"""
02b_merge_rates.py

Date chaque décision de taux et la rattache à son communiqué.

Source : API Valet de la Banque du Canada, série V39079 (taux cible du
financement à un jour, quotidienne depuis le 2009-04-21). Voir commun.py pour
la règle de datation et la raison pour laquelle la valeur du jour de
l'annonce ne convient pas.

Entrées : data/raw/boc_press_releases.csv (toutes les annonces, avec ou sans texte)
          data/processed/boc_press_releases_clean.csv
          data/market/dates_fomc.csv
Sorties : data/processed/annonces.csv (une ligne par annonce)
          data/processed/boc_press_releases_clean.csv (rate_pct et rate_change_bp)
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import requests

from commun import (MARKET, MOIS_RPM, PROCESSED, RAW, RPM_MEME_JOUR_DEPUIS,
                    action_du_titre, console_utf8, taux_autour)

CLEAN = PROCESSED / "boc_press_releases_clean.csv"


def fetch_overnight_rate() -> pd.Series:
    r = requests.get(
        "https://www.bankofcanada.ca/valet/observations/V39079/json",
        params={"start_date": "2009-04-21", "end_date": date.today().isoformat()},
        timeout=30,
    )
    r.raise_for_status()
    valeurs = {
        pd.Timestamp(o["d"]): float(o["V39079"]["v"])
        for o in r.json()["observations"]
        if o.get("V39079", {}).get("v")
    }
    return pd.Series(valeurs).sort_index()


def dater_decisions(annonces: pd.DataFrame, cible: pd.Series) -> pd.DataFrame:
    """Ajoute taux_avant, taux_apres et decision_bp à chaque annonce."""
    out = annonces.sort_values("date").reset_index(drop=True).copy()
    taux = [taux_autour(cible, d) for d in out["date"]]
    out["taux_avant"] = [t[0] for t in taux]
    out["taux_apres"] = [t[1] for t in taux]
    out["decision_bp"] = ((out["taux_apres"] - out["taux_avant"]) * 100).round()
    return out


def controler_sens(annonces: pd.DataFrame) -> None:
    """Le titre du communiqué dit le sens de la décision : il doit concorder."""
    connu = annonces["decision_bp"].notna()
    ecart = annonces[connu & (np.sign(annonces["decision_bp"]) != annonces["action_titre"])]
    if len(ecart):
        raise SystemExit(
            "Décision et titre se contredisent :\n"
            + ecart[["date", "decision_bp", "title"]].to_string(index=False)
        )
    # Seule la toute dernière annonce peut attendre son taux (publié le lendemain).
    en_attente = annonces[~connu]
    if len(en_attente) > 1 or (len(en_attente) and en_attente.index[0] != annonces.index[-1]):
        raise SystemExit("Taux introuvable pour :\n" + en_attente[["date", "title"]].to_string())
    if len(en_attente):
        print(f"Taux pas encore publié pour l'annonce du {en_attente['date'].iloc[0].date()}")


def main() -> None:
    console_utf8()
    brut = pd.read_csv(RAW / "boc_press_releases.csv", parse_dates=["date"])
    clean = pd.read_csv(CLEAN, parse_dates=["date"])
    cible = fetch_overnight_rate()
    print(f"V39079 : {len(cible)} observations, jusqu'au {cible.index[-1].date()}")

    annonces = brut[["date", "title", "url"]].copy()
    annonces["action_titre"] = annonces["title"].map(action_du_titre)
    annonces = dater_decisions(annonces, cible)
    controler_sens(annonces)

    fomc = pd.read_csv(MARKET / "dates_fomc.csv", parse_dates=["date"])["date"]
    annonces["rpm"] = (
        annonces["date"].dt.month.isin(MOIS_RPM) & (annonces["date"] >= RPM_MEME_JOUR_DEPUIS)
    )
    # La fenêtre va jusqu'à J+1 : une décision américaine le lendemain y entre aussi.
    lendemain = annonces["date"] + pd.offsets.BDay(1)
    annonces["fomc_fenetre"] = annonces["date"].isin(fomc) | lendemain.isin(fomc)
    annonces["texte"] = annonces["url"].isin(clean["url"])
    annonces.to_csv(PROCESSED / "annonces.csv", index=False, encoding="utf-8")

    cols = [c for c in clean.columns if c not in ("rate_pct", "rate_change_bp")]
    clean = clean[cols].merge(
        annonces[["date", "taux_apres", "decision_bp"]].rename(
            columns={"taux_apres": "rate_pct", "decision_bp": "rate_change_bp"}),
        on="date", how="left", validate="one_to_one",
    )
    clean.to_csv(CLEAN, index=False, encoding="utf-8")

    print(f"{len(annonces)} annonces, dont {annonces['texte'].sum()} avec texte")
    print("Décisions (pb) :")
    print(annonces["decision_bp"].value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
