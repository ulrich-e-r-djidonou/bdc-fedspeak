"""
05d_specifications.py

Courbe de spécifications : le résultat principal dépend-il d'un choix
particulier de mesure, de fenêtre, de contrôles ou d'échantillon ?

  6 mesures du ton x 2 fenêtres x 5 jeux de contrôles x 3 échantillons
  = 180 estimations par variable de marché.

Ces estimations se ressemblent beaucoup : compter celles qui passent 5 % ne
suffit pas. `attendu_sans_effet` calcule combien il y en aurait si le ton
n'avait aucun effet (ajout du 22 décembre 2026, voir docs/plan_analyse.md).

Sorties : results/specifications.csv
          results/specifications_resume.csv
          results/specifications_hasard.json
"""

from __future__ import annotations

import json
from importlib import import_module
from itertools import product

import numpy as np
import pandas as pd
from scipy import stats

from commun import PROCESSED, RESULTS, console_utf8
from estimation import GRAINE, mco, t_par_colonne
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
# Un ton plus restrictif devrait relever les taux et le dollar canadien, et peser sur la bourse.
SENS_ATTENDU = {"GoC_2Y": 1, "GoC_5Y": 1, "GoC_10Y": 1, "USDCAD": -1, "TSX": -1}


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


def grille(evt: pd.DataFrame):
    """Chaque spécification : ses choix, les lignes utilisées, y, x et les contrôles."""
    for var, ton, fen, ech in product(VARIABLES, TONS, FENETRES, ECHANTILLONS):
        base = ECHANTILLONS[ech](evt)
        for nom, ctrl in jeux_de_controles(ton, fen).items():
            y, x = f"{var}_{fen}", f"z_{ton}"
            d = base.dropna(subset=[y, x, *ctrl])
            choix = {"variable": var, "ton": ton, "fenetre": fen, "echantillon": ech, "controles": nom}
            yield (choix, d.index.to_numpy(), d[y].to_numpy(), d[x].to_numpy(),
                   np.column_stack([np.ones(len(d)), d[ctrl]]))


def toutes_les_specifications(evt: pd.DataFrame) -> pd.DataFrame:
    lignes = []
    for choix, _, y, x, Z in grille(evt):
        r = mco(y, np.column_stack([Z, x]))
        bas, haut = r.ic(-1)
        lignes.append({**choix, "n": len(y), "b": r.b[-1], "ic_bas": bas, "ic_haut": haut, "p": r.p(-1)})
    return pd.DataFrame(lignes)


def attendu_sans_effet(evt: pd.DataFrame, tirages: int = 1999) -> dict:
    """Nombre d'estimations sous 5 %, observé puis attendu si le ton n'avait aucun effet.

    À chaque tirage, les résidus de marché sont redistribués au hasard entre
    les annonces (Freedman et Lane), de la même façon pour toutes les
    spécifications : leur ressemblance est conservée. `p` est la part des
    tirages qui donnent au moins autant d'estimations sous 5 % que les données.
    """
    cles = np.random.default_rng(GRAINE).random((tirages + 1, len(evt)))
    cles[0] = np.arange(len(evt))  # premier tirage : l'ordre observé
    choix, passe = [], []
    for c, lignes, y, x, Z in grille(evt):
        residus = y - Z @ np.linalg.pinv(Z) @ y
        ordre = np.argsort(cles[:, evt.index.get_indexer(lignes)], axis=1)
        t = t_par_colonne(x, Z, residus[ordre].T)
        choix.append(c)
        passe.append(np.where(np.abs(t) > stats.t.ppf(0.975, len(y) - Z.shape[1] - 1), np.sign(t), 0))
    choix, passe = pd.DataFrame(choix), np.array(passe)
    supervise = choix["ton"].isin(["supervise", "prospectif"])
    groupes = {
        "toutes": supervise | True,
        "ton_supervise": supervise,
        "ton_supervise_avec_etats_unis": supervise & choix["controles"].str.startswith("decision_us"),
    }
    sens = choix["variable"].map(SENS_ATTENDU).to_numpy()
    out: dict = {"tirages": tirages}
    for nom, g in groupes.items():
        compte = (passe[g] != 0).sum(0)
        out[nom] = {
            "n": int(g.sum()), "sous_5_pct": int(compte[0]),
            "dont_sens_attendu": int((passe[g, 0] == sens[g]).sum()),
            "moyenne_sans_effet": float(compte[1:].mean()),
            "p": float((1 + (compte[1:] >= compte[0]).sum()) / (tirages + 1)),
        }
    return out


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

    hasard = attendu_sans_effet(evt)
    # Poids de la plus forte surprise de taux, la baisse du 21 janvier 2015.
    sans = toutes_les_specifications(evt[evt["date"] != "2015-01-21"])
    hasard["sous_5_pct_sans_janvier_2015"] = int((sans["p"] < 0.05).sum())
    (RESULTS / "specifications_hasard.json").write_text(json.dumps(hasard, indent=2), encoding="utf-8")
    print(json.dumps(hasard, indent=2))


if __name__ == "__main__":
    main()
