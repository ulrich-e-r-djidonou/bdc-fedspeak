"""
05e_changement_de_texte.py

Exploratoire, ajouté après lecture des résultats principaux (voir la fin de
docs/plan_analyse.md). Ehrmann et Talmi (2020) trouvent, sur les communiqués
de la Banque du Canada, que la volatilité suit l'ampleur des changements de
formulation. On teste cette idée ici : les marchés bougent-ils davantage quand
le texte s'éloigne du précédent, quel que soit le sens ?

Distance : 1 moins la similarité cosinus (TF-IDF) avec le communiqué précédent,
sans l'énoncé de la décision ni la note finale. Une annonce dont le texte
précédent manque est écartée : la distance comparerait des textes éloignés de
plusieurs mois.

Sortie : results/changement_texte.csv
"""

from __future__ import annotations

from importlib import import_module

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from commun import PROCESSED, RESULTS, console_utf8
from estimation import centrer_reduire, holm, mco, p_permutation
from panneau import IndicesAbsents, construire, purger

VARIABLES = ["BT_3M", "GoC_2Y", "GoC_10Y", "USDCAD", "TSX"]


def distances(textes: list[str | None]) -> np.ndarray:
    """Distance de chaque texte au précédent ; NaN si l'un des deux manque."""
    X = TfidfVectorizer(sublinear_tf=True, min_df=2, stop_words="english").fit(
        [t for t in textes if t])
    V = [X.transform([t]) if t else None for t in textes]
    return np.array([np.nan] + [
        1 - (b @ a.T).toarray()[0, 0] if a is not None and b is not None else np.nan
        for a, b in zip(V, V[1:])
    ])


def main() -> None:
    console_utf8()
    try:
        evt, jours = construire()
    except IndicesAbsents as e:
        print(f"::warning::{e}. Changement de texte non recalculé, anciens résultats conservés.")
        return
    phrases_de_fond = import_module("03c_ton_supervise").phrases_de_fond
    clean = pd.read_csv(PROCESSED / "boc_press_releases_clean.csv", parse_dates=["date"])
    textes = evt[["date"]].merge(clean[["date", "body_clean"]], on="date", how="left")["body_clean"]
    evt["distance"] = distances(
        [" ".join(phrases_de_fond(t)) if isinstance(t, str) else None for t in textes])
    evt["changement"] = (evt["decision_bp"] != 0).astype(float)
    evt["avec_rpm"] = evt["rpm"].astype(float)

    purge = purger(jours, "j1")
    lignes = []
    for var in VARIABLES:
        col = f"{var}_j1"
        evt["amplitude"] = purge.loc[evt["date"], col].abs().to_numpy()
        # Agitation récente du même marché, arrêtée trois jours avant l'annonce.
        evt["agitation"] = purge[col].abs().rolling(60).mean().shift(3).loc[evt["date"]].to_numpy()
        ctrl = ["changement", "avec_rpm", "agitation"]
        d = evt.dropna(subset=["distance", "amplitude", *ctrl])
        Z = np.column_stack([np.ones(len(d)), d[ctrl]])
        x, y = centrer_reduire(d["distance"]), d["amplitude"].to_numpy()
        r = mco(y, np.column_stack([Z, x]))
        bas, haut = r.ic(-1)
        lignes.append({"variable": var, "n": len(d), "b": r.b[-1], "ic_bas": bas, "ic_haut": haut,
                       "p_perm": p_permutation(y, x, Z), "amplitude_moyenne": y.mean()})
    out = pd.DataFrame(lignes)
    out["p_holm"] = holm(out["p_perm"].tolist())
    out.to_csv(RESULTS / "changement_texte.csv", index=False, encoding="utf-8")
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
