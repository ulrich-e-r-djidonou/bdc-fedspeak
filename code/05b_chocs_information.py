"""
05b_chocs_information.py

Décomposition de Jarociński et Karadi (2020) : une surprise de taux accompagnée
d'une réaction boursière de sens contraire est lue comme un choc de politique
monétaire ; de même sens, comme une information sur l'économie.

Les auteurs travaillent sur une demi-heure autour de l'annonce. Ici la fenêtre
dure deux jours, et taux et bourse montent ensemble presque tous les jours pour
des raisons sans lien avec la banque centrale. D'où le placebo : la même
décomposition, appliquée à autant de fenêtres ordinaires tirées dans les mêmes
années. Seul l'écart entre annonces et placebo dit quelque chose de la Banque.

Le même contraste entre annonces et jours ordinaires identifie l'effet d'une
surprise de la Banque sur les autres marchés (Rigobon et Sack, 2004) : ce que
la covariance gagne les jours d'annonce, rapporté à ce que la variance gagne.

Sorties : results/chocs_information.json
          results/chocs_par_annonce.csv
          results/placebo_correlations.csv
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from commun import RESULTS, console_utf8
from estimation import GRAINE, mco, p_permutation, tirage_apparie
from panneau import IndicesAbsents, construire, purger

MATURITES = ["BT_3M", "BT_6M", "BT_1Y", "GoC_2Y"]
TIRAGES = 5000


def surprise_de_taux(taux: np.ndarray) -> np.ndarray:
    """Première composante principale, à l'échelle du rendement 2 ans (dernière colonne)."""
    _, _, Vt = np.linalg.svd(taux - taux.mean(0), full_matrices=False)
    f = taux @ Vt[0]
    f *= np.sign(np.corrcoef(f, taux[:, -1])[0, 1])
    return f * taux[:, -1].std(ddof=1) / f.std(ddof=1)


def rotation_mediane(i: np.ndarray, s: np.ndarray) -> dict:
    """Restrictions de signe, solution médiane de l'ensemble admissible.

    On cherche i = mp + info, avec mp et info orthogonaux, s réagissant
    négativement à mp et positivement à info. Avec la factorisation
    [i s] = Q R, toute solution s'écrit avec un angle a de (0, pi/2) :
        mp   = r11 cos(a) (cos(a) q1 - sin(a) q2)
        info = r11 sin(a) (sin(a) q1 + cos(a) q2)
    et la part de variance de i attribuée à l'information vaut sin(a)^2.
    """
    Q, R = np.linalg.qr(np.column_stack([i, s]))
    signe = np.sign(np.diag(R))
    Q, R = Q * signe, (R.T * signe).T
    r11, r12, r22 = R[0, 0], R[0, 1], R[1, 1]
    if r12 >= 0:
        bas, haut = np.arctan(r12 / r22), np.pi / 2
    else:
        bas, haut = 0.0, np.arctan(-r22 / r12)
    a = (bas + haut) / 2
    mp = r11 * np.cos(a) * (np.cos(a) * Q[:, 0] - np.sin(a) * Q[:, 1])
    info = r11 * np.sin(a) * (np.sin(a) * Q[:, 0] + np.cos(a) * Q[:, 1])
    return {"mp": mp, "info": info, "part_info": float(np.sin(a) ** 2),
            "part_info_min": float(np.sin(bas) ** 2), "part_info_max": float(np.sin(haut) ** 2)}


def resumer(taux: np.ndarray, bourse: np.ndarray) -> dict:
    i = surprise_de_taux(taux)
    rot = rotation_mediane(i, bourse)
    meme_sens = np.sign(i) == np.sign(bourse)
    return {
        "correlation": float(np.corrcoef(i, bourse)[0, 1]),
        "part_jours_meme_sens": float(meme_sens.mean()),
        # Restriction simple : tout le mouvement d'un jour va à un seul choc.
        "part_info_simple": float(np.sum(i[meme_sens] ** 2) / np.sum(i ** 2)),
        "part_info_mediane": rot["part_info"],
    }


def rigobon_sack(xa: np.ndarray, ya: np.ndarray, xo: np.ndarray, yo: np.ndarray) -> float:
    """Réaction de y à une surprise d'un point de base sur x (annonces a, ordinaires o)."""
    ca, co = np.cov(xa, ya), np.cov(xo, yo)
    return float((ca[0, 1] - co[0, 1]) / (ca[0, 0] - co[0, 0]))


def effets_des_surprises(purge: pd.DataFrame, dates: pd.DatetimeIndex, ordi: pd.DatetimeIndex,
                         tirages: int = 2000) -> list[dict]:
    """Effet d'une hausse de 10 pb du 2 ans due à l'annonce, intervalle bootstrap."""
    rng = np.random.default_rng(GRAINE)
    a, o = purge.loc[dates], purge.loc[ordi]
    ia = rng.integers(0, len(a), (tirages, len(a)))
    io = rng.integers(0, len(o), (tirages, len(o)))
    xa, xo = a["GoC_2Y_j1"].to_numpy(), o["GoC_2Y_j1"].to_numpy()
    lignes = []
    for var in ("GoC_10Y", "USDCAD", "TSX"):
        ya, yo = a[f"{var}_j1"].to_numpy(), o[f"{var}_j1"].to_numpy()
        boot = [rigobon_sack(xa[j], ya[j], xo[k], yo[k]) for j, k in zip(ia, io)]
        bas, haut = np.percentile(boot, [2.5, 97.5])
        lignes.append({"variable": var, "effet_10pb": 10 * rigobon_sack(xa, ya, xo, yo),
                       "ic_bas": 10 * float(bas), "ic_haut": 10 * float(haut)})
    return lignes


def comparer_au_placebo(evt: pd.DataFrame, jours: pd.DataFrame, fenetre: str,
                        garder=lambda d: d, tirages: int = TIRAGES) -> dict:
    """Corrélation taux-bourse, annonces retenues contre fenêtres ordinaires."""
    purge = purger(jours, fenetre)
    cols = [f"{m}_{fenetre}" for m in MATURITES] + [f"TSX_{fenetre}"]
    complet = purge[cols].notna().all(axis=1)
    dates = pd.DatetimeIndex(garder(evt)["date"])
    dates = dates[complet.loc[dates].to_numpy()]
    ordi = purge.index[jours["ordinaire"] & complet]
    A, O = purge.loc[dates, cols].to_numpy(), purge.loc[ordi, cols].to_numpy()
    corr = lambda M: float(np.corrcoef(surprise_de_taux(M[:, :-1]), M[:, -1])[0, 1])
    ref = np.array([corr(O[k]) for k in
                    tirage_apparie(dates.year.to_numpy(), ordi.year.to_numpy(), tirages)])
    obs = corr(A)
    p = 2 * min((1 + (ref <= obs).sum()), (1 + (ref >= obs).sum())) / (tirages + 1)
    rangs = pd.DataFrame({"i": surprise_de_taux(A[:, :-1]), "s": A[:, -1]})
    return {"n": len(dates), "correlation": obs, "spearman": float(rangs.corr("spearman").iloc[0, 1]),
            "placebo_mediane": float(np.median(ref)), "p": float(min(p, 1.0))}


def main() -> None:
    console_utf8()
    try:
        evt, jours = construire()
    except IndicesAbsents as e:
        print(f"::warning::{e}. Décomposition non recalculée, anciens résultats conservés.")
        return
    purge = purger(jours, "j1")
    cols = [f"{m}_j1" for m in MATURITES]
    complet = purge[cols + ["TSX_j1"]].notna().all(axis=1)
    dates = pd.DatetimeIndex(evt["date"])
    dates = dates[complet.loc[dates].to_numpy()]
    ordi = purge.index[jours["ordinaire"] & complet]

    T, S = purge.loc[dates, cols].to_numpy(), purge.loc[dates, "TSX_j1"].to_numpy()
    observe = resumer(T, S)

    To, So = purge.loc[ordi, cols].to_numpy(), purge.loc[ordi, "TSX_j1"].to_numpy()
    tirs = tirage_apparie(dates.year.to_numpy(), ordi.year.to_numpy(), TIRAGES)
    placebo = pd.DataFrame([resumer(To[k], So[k]) for k in tirs])

    resultat = {"n": len(dates), "n_fenetres_ordinaires": len(ordi), "statistiques": {}}
    for nom, valeur in observe.items():
        ref = placebo[nom].to_numpy()
        # Bilatéral : les annonces pourraient s'écarter dans un sens ou dans l'autre.
        p = 2 * min((1 + (ref <= valeur).sum()), (1 + (ref >= valeur).sum())) / (TIRAGES + 1)
        resultat["statistiques"][nom] = {
            "annonces": valeur, "placebo_mediane": float(np.median(ref)),
            "placebo_p2_5": float(np.percentile(ref, 2.5)),
            "placebo_p97_5": float(np.percentile(ref, 97.5)), "p": float(min(p, 1.0)),
        }
    placebo[["correlation"]].round(4).to_csv(
        RESULTS / "placebo_correlations.csv", index=False, encoding="utf-8")
    resultat["effets_des_surprises"] = effets_des_surprises(purge, dates, ordi)
    resultat["robustesse_correlation"] = {
        nom: comparer_au_placebo(evt, jours, fen, garder, tirages=2000)
        for nom, fen, garder in [
            ("fenetre_j0", "j0", lambda d: d),
            ("statu_quo", "j1", lambda d: d[d["decision_bp"] == 0]),
            ("changement", "j1", lambda d: d[d["decision_bp"] != 0]),
            ("sans_fomc", "j1", lambda d: d[~d["fomc_fenetre"]]),
            ("sans_2020_ni_2022", "j1", lambda d: d[~d["date"].dt.year.isin([2020, 2022])]),
            ("2009_2017", "j1", lambda d: d[d["date"].dt.year <= 2017]),
            ("2018_2026", "j1", lambda d: d[d["date"].dt.year >= 2018]),
        ]
    }

    rot = rotation_mediane(surprise_de_taux(T), S)
    resultat["ensemble_identifie_part_info"] = [rot["part_info_min"], rot["part_info_max"]]

    chocs = pd.DataFrame({"date": dates, "surprise_taux": surprise_de_taux(T), "surprise_bourse": S,
                          "choc_monetaire": rot["mp"], "choc_information": rot["info"]})
    chocs.round(4).to_csv(RESULTS / "chocs_par_annonce.csv", index=False, encoding="utf-8")

    # Le ton du communiqué est-il lié à l'un des deux chocs ?
    d = evt.merge(chocs, on="date")
    resultat["ton_et_chocs"] = []
    for ton in ("lexique", "supervise"):
        ctrl = [f"z_{ton}_prec", "decision_bp", "ecart_avant"]
        e = d.dropna(subset=[f"z_{ton}", *ctrl])
        Z = np.column_stack([np.ones(len(e)), e[ctrl]])
        for choc in ("surprise_taux", "choc_monetaire", "choc_information"):
            r = mco(e[choc].to_numpy(), np.column_stack([Z, e[f"z_{ton}"]]))
            resultat["ton_et_chocs"].append({
                "ton": ton, "choc": choc, "n": len(e), "b": float(r.b[-1]), "et": float(r.et[-1]),
                "p": p_permutation(e[choc].to_numpy(), e[f"z_{ton}"].to_numpy(), Z)})

    (RESULTS / "chocs_information.json").write_text(
        json.dumps(resultat, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resultat, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
