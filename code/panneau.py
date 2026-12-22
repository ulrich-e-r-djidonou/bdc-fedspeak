"""
panneau.py

Assemble les données d'estimation : variations de marché autour des annonces
et pendant des fenêtres ordinaires, ton, décision, surprise de taux.

Unités : points de base pour les taux, pour cent (100 fois le log) pour le
taux de change et les indices boursiers.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from commun import EXTERNE, PROCESSED, charger_annonces, charger_marche
from estimation import centrer_reduire

TAUX = ["GoC_2Y", "GoC_5Y", "GoC_10Y", "BT_1M", "BT_3M", "BT_6M", "BT_1Y", "UST_2Y", "UST_10Y"]
PRIX = ["USDCAD", "TSX", "SPX"]
AMERICAINES = ["UST_2Y", "UST_10Y", "SPX"]
FENETRES = {"j1": 1, "j0": 0}  # clôture J-1 à J+1, ou J-1 à J


class IndicesAbsents(RuntimeError):
    pass


def niveaux() -> pd.DataFrame:
    """Toutes les séries sur le calendrier obligataire canadien.

    Une série étrangère non cotée un jour donné garde sa dernière valeur :
    chaque fenêtre couvre ainsi les mêmes jours pour toutes les variables.
    """
    chemin = EXTERNE / "indices_boursiers.csv"
    if not chemin.exists():
        raise IndicesAbsents("indices_boursiers.csv absent : lancer 04_market_data.py")
    m = charger_marche()
    indices = pd.read_csv(chemin, parse_dates=["date"]).set_index("date")
    calendrier = m["GoC_2Y"].dropna().index
    calendrier = calendrier[calendrier >= "2008-12-01"]
    toutes = m.join(indices, how="outer").sort_index().ffill(limit=5)
    return toutes.reindex(calendrier)


def variations(niv: pd.DataFrame) -> pd.DataFrame:
    """Variations autour de chaque jour J du calendrier, colonnes « GoC_2Y_j1 », etc."""
    v = pd.concat([niv[TAUX] * 100, np.log(niv[PRIX]) * 100], axis=1)
    out = {
        f"{c}_{nom}": v[c].shift(-apres) - v[c].shift(1)
        for nom, apres in FENETRES.items() for c in v.columns
    }
    return pd.DataFrame(out, index=niv.index)


def marquer_jours(var: pd.DataFrame, annonces: pd.DataFrame, cible: pd.Series) -> pd.DataFrame:
    """Ajoute `annonce` et `ordinaire` (à plus de deux jours de toute décision)."""
    cal = var.index
    pos = cal.get_indexer(annonces["date"])
    if (pos < 0).any():
        raise ValueError(f"Annonce hors calendrier : {annonces['date'][pos < 0].tolist()}")
    # Décisions hors calendrier : changements de cible loin de toute annonce.
    chgt = cible.dropna().diff()
    dates_chgt = chgt[chgt.fillna(0) != 0].index
    pos_chgt = cal.searchsorted(dates_chgt)
    hors = [p for p in pos_chgt if np.min(np.abs(pos - p)) > 2]
    proche = np.zeros(len(cal), bool)
    for p in np.concatenate([pos, np.array(hors, dtype=int)]):
        proche[max(0, p - 2):p + 3] = True
    out = var.copy()
    out["annonce"] = False
    out.iloc[pos, out.columns.get_loc("annonce")] = True
    out["ordinaire"] = ~proche & (cal >= annonces["date"].min())
    return out


def purger(var: pd.DataFrame, fenetre: str) -> pd.DataFrame:
    """Retire la composante américaine, estimée sur les seuls jours ordinaires."""
    X_noms = [f"{c}_{fenetre}" for c in AMERICAINES]
    cibles = [f"{c}_{fenetre}" for c in TAUX + PRIX if c not in AMERICAINES]
    ordi = var[var["ordinaire"]].dropna(subset=X_noms + cibles)
    X = np.column_stack([np.ones(len(ordi)), ordi[X_noms]])
    B = np.linalg.lstsq(X, ordi[cibles].to_numpy(), rcond=None)[0]
    toutes = np.column_stack([np.ones(len(var)), var[X_noms]])
    residus = var[cibles].to_numpy() - toutes @ B
    return pd.DataFrame(residus, index=var.index, columns=cibles)


def charger_tons() -> pd.DataFrame:
    lex = pd.read_csv(PROCESSED / "tone_index.csv", parse_dates=["date"])
    sup = pd.read_csv(PROCESSED / "ton_supervise.csv", parse_dates=["date"])
    return lex[["date", "tone_score_net"]].rename(columns={"tone_score_net": "lexique"}).merge(
        sup[["date", "ton_supervise", "ton_prospectif"]].rename(
            columns={"ton_supervise": "supervise", "ton_prospectif": "prospectif"}),
        on="date", validate="one_to_one")


def construire(tons: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retourne (évén., jours) : une ligne par annonce, et tous les jours marqués."""
    niv = niveaux()
    annonces = charger_annonces()
    jours = marquer_jours(variations(niv), annonces, niv["OvernightTarget"])
    evt = annonces.merge(jours, left_on="date", right_index=True, how="left")

    pos = niv.index.get_indexer(evt["date"])
    bt3 = niv["BT_3M"].to_numpy()
    evt["ecart_avant"] = (bt3[pos - 1] - evt["taux_avant"]) * 100
    apres = np.minimum(pos + 1, len(bt3) - 1)
    evt["ecart_apres"] = np.where(pos + 1 < len(bt3), (bt3[apres] - evt["taux_apres"]) * 100, np.nan)

    tons = charger_tons() if tons is None else tons
    noms = [c for c in tons.columns if c != "date"]
    evt = evt.merge(tons, on="date", how="left")
    # Ton précédent : dernier communiqué dont le texte est disponible.
    for c in noms:
        evt[f"{c}_prec"] = evt[c].shift(1).ffill()
        evt[f"z_{c}"] = centrer_reduire(evt[c])
        evt[f"z_{c}_prec"] = (evt[f"{c}_prec"] - evt[c].mean()) / evt[c].std()
    # Changement de cible jusqu'à l'annonce suivante, décisions hors calendrier comprises.
    evt["suite_bp"] = (evt["taux_apres"].shift(-1) - evt["taux_apres"]) * 100
    return evt, jours
