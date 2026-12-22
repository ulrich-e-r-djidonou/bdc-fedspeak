"""
05c_prevision.py

Le ton d'un communiqué annonce-t-il la décision suivante ?

La note de mai 2026 l'affirmait à partir du graphique. Deux raisons d'en
douter : les décisions sont très persistantes, donc tout indicateur corrélé à
la décision du jour l'est aussi à la suivante ; et le marché des bons du
Trésor intègre déjà des attentes. Le ton doit donc battre ces deux repères.

  repère 1 : décision du jour
  repère 2 : écart entre le bon du Trésor 3 mois et la cible, à J+1

En échantillon (HC3 et permutation), puis hors échantillon avec une fenêtre
croissante, enfin sur les seules annonces postérieures au gel du lexique.

Sorties : results/prevision.json
          results/hors_echantillon_strict.csv
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from commun import GEL_LEXIQUE, RESULTS, console_utf8
from estimation import clark_west, mco, p_permutation
from panneau import IndicesAbsents, construire

REPERES = ["decision_bp", "ecart_apres"]
PREMIERE_FENETRE = 40


def regression(d: pd.DataFrame, x: str, ctrl: list[str]) -> dict:
    Z = np.column_stack([np.ones(len(d)), d[ctrl]]) if ctrl else np.ones((len(d), 1))
    y = d["suite_bp"].to_numpy()
    r = mco(y, np.column_stack([Z, d[x]]))
    return {"n": len(d), "b": float(r.b[-1]), "et": float(r.et[-1]), "p_hc3": r.p(-1),
            "p_perm": p_permutation(y, d[x].to_numpy(), Z),
            "r2": r.r2, "r2_sans_ton": mco(y, Z).r2 if ctrl else 0.0}


def previsions(d: pd.DataFrame, regresseurs: list[str]) -> np.ndarray:
    """Prévision de chaque décision avec les seules annonces déjà connues."""
    y = d["suite_bp"].to_numpy()
    X = np.column_stack([np.ones(len(d)), d[regresseurs]]) if regresseurs else np.ones((len(d), 1))
    out = np.full(len(d), np.nan)
    for t in range(PREMIERE_FENETRE, len(d)):
        # y[t-1] est la décision annoncée en t, connue au moment de prévoir y[t].
        out[t] = X[t] @ np.linalg.lstsq(X[:t], y[:t], rcond=None)[0]
    return out


def main() -> None:
    console_utf8()
    try:
        evt, _ = construire()
    except IndicesAbsents as e:
        print(f"::warning::{e}. Prévision non recalculée, anciens résultats conservés.")
        return
    d = evt.dropna(subset=["suite_bp", "ecart_apres", "decision_bp", "lexique", "supervise"])
    d = d.sort_values("date").reset_index(drop=True)
    sortie: dict = {"n": len(d), "en_echantillon": [], "hors_echantillon": {}}

    echantillons = {"complet": d, "sans_2020": d[d["date"].dt.year != 2020]}
    for nom, e in echantillons.items():
        for ton in ("lexique", "supervise"):
            for etiquette, ctrl in {"seul": [], "decision": ["decision_bp"], "decision_et_marche": REPERES}.items():
                sortie["en_echantillon"].append(
                    {"echantillon": nom, "ton": ton, "controles": etiquette,
                     **regression(e, f"z_{ton}", ctrl)})

    # Hors échantillon : le ton brut, sans centrage calculé sur le futur.
    modeles = {
        "aucun_changement": None, "decision": ["decision_bp"], "marche": REPERES,
        "marche_lexique": REPERES + ["lexique"], "marche_supervise": REPERES + ["supervise"],
        "decision_lexique": ["decision_bp", "lexique"], "decision_supervise": ["decision_bp", "supervise"],
    }
    prev = {m: (np.zeros(len(d)) if r is None else previsions(d, r)) for m, r in modeles.items()}
    test = slice(PREMIERE_FENETRE, None)
    y = d["suite_bp"].to_numpy()[test]
    sortie["hors_echantillon"] = {
        "n": len(y), "debut": str(d["date"].iloc[PREMIERE_FENETRE].date()),
        "reqm": {m: float(np.sqrt(np.mean((y - p[test]) ** 2))) for m, p in prev.items()},
        "clark_west": {
            g: dict(zip(("t", "p"), clark_west(y, prev[p][test], prev[g][test])))
            for p, g in [("marche", "marche_lexique"), ("marche", "marche_supervise"),
                         ("decision", "decision_lexique"), ("decision", "decision_supervise"),
                         ("decision", "marche")]
        },
    }

    strict = evt.loc[evt["date"] > GEL_LEXIQUE,
                     ["date", "decision_bp", "suite_bp", "lexique", "supervise", "z_lexique", "z_supervise"]]
    strict.round(3).to_csv(RESULTS / "hors_echantillon_strict.csv", index=False, encoding="utf-8")

    (RESULTS / "prevision.json").write_text(
        json.dumps(sortie, indent=2, ensure_ascii=False), encoding="utf-8")
    print(pd.DataFrame(sortie["en_echantillon"]).round(3).to_string(index=False))
    print(json.dumps(sortie["hors_echantillon"], indent=2, ensure_ascii=False))
    print(strict.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
