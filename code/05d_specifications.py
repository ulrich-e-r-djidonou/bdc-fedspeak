"""
05d_specifications.py

Courbe de spécifications : le résultat principal dépend-il d'un choix
particulier de mesure, de fenêtre, de contrôles ou d'échantillon ?

  6 mesures du ton x 2 fenêtres x 5 jeux de contrôles x 3 échantillons
  = 180 estimations par variable de marché.

Sorties : results/specifications.csv
          results/specifications_resume.csv
"""

from __future__ import annotations

from importlib import import_module
from itertools import product

import numpy as np
import pandas as pd

from commun import PROCESSED, RESULTS, console_utf8
from estimation import mco
from lexicon_tone import get_lexicons
from lexiques_variantes import compter_publie, lexique_origine, lexique_sans_commerce
from panneau import AMERICAINES, IndicesAbsents, charger_tons, construire

VARIABLES = ["GoC_2Y", "GoC_5Y", "GoC_10Y", "USDCAD", "TSX"]
TONS = ["lexique", "publie", "origine", "sans_commerce", "supervise", "prospectif"]
FENETRES = ["j1", "j0"]
ECHANTILLONS = {
    "complet": lambda d: d,
    "sans_fomc": lambda d: d[~d["fomc_fenetre"]],
    "sans_2020": lambda d: d[d["date"].dt.year != 2020],
}


def jeux_de_controles(ton: str, fenetre: str) -> dict[str, list[str]]:
    texte = [f"z_{ton}_prec", "decision_bp", "ecart_avant"]
    us = [f"{c}_{fenetre}" for c in AMERICAINES]
    return {
        "aucun": [],
        "decision": texte,
        "decision_us": texte + us,
        "decision_us_bt1m": texte + us + [f"BT_1M_{fenetre}"],
        "decision_us_bt3m": texte + us + [f"BT_3M_{fenetre}"],
    }


def variantes_de_ton() -> pd.DataFrame:
    """Les six mesures, une colonne chacune."""
    indice = import_module("03_tone_index")
    clean = pd.read_csv(PROCESSED / "boc_press_releases_clean.csv", parse_dates=["date"])
    tons = charger_tons()

    def noter(lexique):
        motif, sens = indice.compiler(*lexique)
        return [indice.score_release(t, motif, sens)["tone_score_net"] for t in clean["body_clean"]]

    h, d = get_lexicons()
    extra = pd.DataFrame({
        "date": clean["date"],
        "publie": [indice.score_net(compter_publie(t, h), compter_publie(t, d))
                   for t in clean["body_clean"]],
        "origine": noter(lexique_origine()),
        "sans_commerce": noter(lexique_sans_commerce()),
    })
    return tons.merge(extra, on="date", validate="one_to_one")


def toutes_les_specifications(evt: pd.DataFrame) -> pd.DataFrame:
    lignes = []
    for var, ton, fen, ech in product(VARIABLES, TONS, FENETRES, ECHANTILLONS):
        base = ECHANTILLONS[ech](evt)
        for nom, ctrl in jeux_de_controles(ton, fen).items():
            y, x = f"{var}_{fen}", f"z_{ton}"
            d = base.dropna(subset=[y, x, *ctrl])
            X = np.column_stack([np.ones(len(d)), d[ctrl + [x]]])
            r = mco(d[y].to_numpy(), X)
            bas, haut = r.ic(-1)
            lignes.append({"variable": var, "ton": ton, "fenetre": fen, "echantillon": ech,
                           "controles": nom, "n": len(d), "b": r.b[-1], "ic_bas": bas,
                           "ic_haut": haut, "p": r.p(-1)})
    return pd.DataFrame(lignes)


def main() -> None:
    console_utf8()
    try:
        evt, _ = construire(variantes_de_ton())
    except IndicesAbsents as e:
        print(f"::warning::{e}. Spécifications non recalculées, anciens résultats conservés.")
        return
    specs = toutes_les_specifications(evt)
    specs.to_csv(RESULTS / "specifications.csv", index=False, encoding="utf-8", float_format="%.5f")

    avec = specs[specs["controles"] != "aucun"]
    resume = pd.concat([
        g.groupby("variable", sort=False).agg(
            n_specs=("b", "size"), b_median=("b", "median"), b_min=("b", "min"), b_max=("b", "max"),
            part_positive=("b", lambda s: (s > 0).mean()),
            part_p05=("p", lambda s: (s < 0.05).mean()),
        ).reset_index().assign(jeu=nom)
        for nom, g in [("toutes", specs), ("avec_controles", avec),
                       ("sans_controle", specs[specs["controles"] == "aucun"])]
    ])
    resume.to_csv(RESULTS / "specifications_resume.csv", index=False, encoding="utf-8")
    pd.set_option("display.width", 200, "display.max_columns", 30)
    print(resume.round(3).to_string(index=False))
    print(specs[specs["p"] < 0.05].groupby(["variable", "ton", "controles"]).size().to_string())


if __name__ == "__main__":
    main()
