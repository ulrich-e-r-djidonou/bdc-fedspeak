"""
05_event_study.py

Étude d'événement : le ton du communiqué déplace-t-il les marchés, une fois
prises en compte la décision, sa part de surprise et les nouvelles
américaines ? Spécification et règle de décision : docs/plan_analyse.md.

Sorties : results/etude_evenement.csv    (huit tests principaux)
          results/volatilite.csv         (jours d'annonce contre jours ordinaires)
          results/conditions.csv         (interactions, exploratoire)
          results/trajectoire.csv        (réponse cumulée de J-5 à J+10)
          results/complements.json       (témoin positif, accord des deux mesures)
          data/processed/fenetres_evenement.csv
"""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from commun import PROCESSED, RESULTS, console_utf8
from estimation import (effet_minimal_detectable, holm, mco, p_permutation,
                        tirage_apparie)
from panneau import AMERICAINES, IndicesAbsents, construire, niveaux, purger

PRINCIPALES = {"GoC_2Y": "GoC 2 ans", "GoC_10Y": "GoC 10 ans", "USDCAD": "USD/CAD", "TSX": "S&P/TSX"}
TONS = {"lexique": "Lexique", "supervise": "Ton supervisé"}
TIRAGES_PLACEBO = 5000


def controles(evt: pd.DataFrame, ton: str, fenetre: str = "j1") -> list[str]:
    """Contrôles de la spécification principale."""
    return ([f"z_{ton}_prec", "decision_bp", "ecart_avant", f"BT_3M_{fenetre}"]
            + [f"{c}_{fenetre}" for c in AMERICAINES])


def estimer(evt: pd.DataFrame, y: str, x: str, ctrl: list[str], permuter: bool = True) -> dict:
    d = evt.dropna(subset=[y, x, *ctrl])
    Z = np.column_stack([np.ones(len(d)), d[ctrl]]) if ctrl else np.ones((len(d), 1))
    r = mco(d[y].to_numpy(), np.column_stack([Z, d[x]]))
    sans = mco(d[y].to_numpy(), Z).r2 if ctrl else 0.0
    bas, haut = r.ic(-1)
    return {
        "n": len(d), "b": r.b[-1], "et": r.et[-1], "ic_bas": bas, "ic_haut": haut,
        "p_hc3": r.p(-1),
        "p_perm": p_permutation(d[y].to_numpy(), d[x].to_numpy(), Z) if permuter else np.nan,
        "emd": effet_minimal_detectable(r.et[-1], r.ddl),
        "r2": r.r2, "r2_ajoute_ton": r.r2 - sans,
    }


def tests_principaux(evt: pd.DataFrame) -> pd.DataFrame:
    lignes = [
        {"ton": ton, "variable": var, **estimer(evt, f"{var}_j1", f"z_{ton}", controles(evt, ton))}
        for ton in TONS for var in PRINCIPALES
    ]
    out = pd.DataFrame(lignes)
    out["p_holm"] = holm(out["p_perm"].tolist())
    return out


def volatilite(evt: pd.DataFrame, jours: pd.DataFrame) -> pd.DataFrame:
    """Écart-type des variations, annonces contre fenêtres ordinaires de la même année."""
    purge = purger(jours, "j1")
    ordi = jours["ordinaire"] & purge.notna().all(axis=1)
    lignes = []
    groupes = {
        "toutes": evt["date"],
        "statu_quo": evt.loc[evt["decision_bp"] == 0, "date"],
        "changement": evt.loc[evt["decision_bp"].fillna(0) != 0, "date"],
    }
    for groupe, dates in groupes.items():
        dates = pd.DatetimeIndex(dates)
        tirs = tirage_apparie(dates.year.to_numpy(), purge.index[ordi].year.to_numpy(), TIRAGES_PLACEBO)
        for var in ["BT_3M", "GoC_2Y", "GoC_5Y", "GoC_10Y", "USDCAD", "TSX"]:
            obs = purge.loc[dates, f"{var}_j1"].to_numpy()
            ref = purge.loc[ordi, f"{var}_j1"].to_numpy()[tirs].std(axis=1, ddof=1)
            s = obs.std(ddof=1)
            lignes.append({
                "groupe": groupe, "variable": var, "n": len(obs), "et_annonces": s,
                "et_ordinaires": float(np.median(ref)), "rapport": s / float(np.median(ref)),
                "p": (1 + int((ref >= s).sum())) / (TIRAGES_PLACEBO + 1),
            })
    return pd.DataFrame(lignes)


def conditions(evt: pd.DataFrame) -> pd.DataFrame:
    """L'effet du ton change-t-il en cas de statu quo, ou avec le Rapport ?"""
    d = evt.copy()
    d["statu_quo"] = (d["decision_bp"] == 0).astype(float)
    d["avec_rpm"] = d["rpm"].astype(float)
    lignes = []
    for cond in ("statu_quo", "avec_rpm"):
        for ton in TONS:
            d["interaction"] = d[f"z_{ton}"] * d[cond]
            ctrl = controles(d, ton) + [f"z_{ton}", cond]
            for var in PRINCIPALES:
                lignes.append({"condition": cond, "ton": ton, "variable": var,
                               **estimer(d, f"{var}_j1", "interaction", ctrl)})
    out = pd.DataFrame(lignes)
    out["p_holm"] = holm(out["p_perm"].tolist())
    return out


def trajectoire(evt: pd.DataFrame, horizons=range(-5, 11)) -> pd.DataFrame:
    """Réponse cumulée depuis J-1. Avant l'annonce, elle devrait être nulle."""
    niv = niveaux()
    pos = niv.index.get_indexer(evt["date"])
    n = len(niv)
    v = pd.DataFrame({
        "GoC_2Y": niv["GoC_2Y"] * 100, "GoC_10Y": niv["GoC_10Y"] * 100,
        "UST_2Y": niv["UST_2Y"] * 100, "UST_10Y": niv["UST_10Y"] * 100,
        "SPX": np.log(niv["SPX"]) * 100,
    })
    lignes = []
    for h in horizons:
        if h == -1:
            lignes += [{"ton": t, "variable": y, "h": h, "b": 0.0, "ic_bas": 0.0, "ic_haut": 0.0}
                       for t in TONS for y in ("GoC_2Y", "GoC_10Y")]
            continue
        fin = pos + h
        ok = fin < n
        d = evt[ok].copy()
        for c in v:
            d[f"c_{c}"] = v[c].to_numpy()[fin[ok]] - v[c].to_numpy()[pos[ok] - 1]
        for ton in TONS:
            ctrl = [f"z_{ton}_prec", "decision_bp", "ecart_avant", "c_UST_2Y", "c_UST_10Y", "c_SPX"]
            ctrl += ["BT_3M_j1"] if h >= 0 else []
            for y in ("GoC_2Y", "GoC_10Y"):
                r = estimer(d, f"c_{y}", f"z_{ton}", ctrl, permuter=False)
                lignes.append({"ton": ton, "variable": y, "h": h,
                               "b": r["b"], "ic_bas": r["ic_bas"], "ic_haut": r["ic_haut"]})
    return pd.DataFrame(lignes)


def complements(evt: pd.DataFrame) -> dict:
    """Ce qui aide à lire un résultat nul.

    - Témoin positif : la même régression détecte-t-elle la surprise de taux ?
    - Accord des mesures : une fois retiré ce que la décision et le ton
      précédent laissaient prévoir, les deux tons voient-ils la même nouveauté ?
    - Anticipation : quelle part des décisions était dans les prix la veille ?
    """
    ctrl = controles(evt, "lexique")
    temoin = {}
    for var in PRINCIPALES:
        d = evt.dropna(subset=[f"{var}_j1", "z_lexique", *ctrl])
        r = mco(d[f"{var}_j1"].to_numpy(),
                np.column_stack([np.ones(len(d)), d[ctrl], d["z_lexique"]]))
        k = 1 + ctrl.index("BT_3M_j1")
        temoin[var] = {"b": float(r.b[k]), "et": float(r.et[k]), "p": r.p(k)}

    base = ["z_lexique_prec", "z_supervise_prec", "decision_bp", "ecart_avant"]
    d = evt.dropna(subset=["z_lexique", "z_supervise", *base])
    Z = np.column_stack([np.ones(len(d)), d[base]])
    nouveaute = [mco(d[c].to_numpy(), Z).residus for c in ("z_lexique", "z_supervise")]
    a = evt.dropna(subset=["ecart_avant", "decision_bp"])
    return {
        "temoin_surprise_3_mois": temoin,
        "accord_brut": float(d["z_lexique"].corr(d["z_supervise"])),
        "accord_sur_la_nouveaute": float(np.corrcoef(*nouveaute)[0, 1]),
        "decision_dans_les_prix_la_veille_r2": float(a["ecart_avant"].corr(a["decision_bp"]) ** 2),
        "n_annonces": len(a),
    }


def main() -> None:
    console_utf8()
    try:
        evt, jours = construire()
    except IndicesAbsents as e:
        print(f"::warning::{e}. Étude d'événement non recalculée, anciens résultats conservés.")
        return
    RESULTS.mkdir(exist_ok=True)
    cols = ["date", "decision_bp", "ecart_avant", "ecart_apres", "suite_bp", "rpm", "fomc_fenetre"]
    cols += [c for c in evt.columns if c.endswith(("_j1", "_j0"))]
    evt[cols].round(4).to_csv(PROCESSED / "fenetres_evenement.csv", index=False, encoding="utf-8")

    principal = tests_principaux(evt)
    principal.to_csv(RESULTS / "etude_evenement.csv", index=False, encoding="utf-8")
    pd.set_option("display.width", 200, "display.max_columns", 30)
    print("Tests principaux (effet d'un écart-type de ton, fenêtre J-1 à J+1)")
    print(principal.round(3).to_string(index=False))

    vol = volatilite(evt, jours)
    vol.to_csv(RESULTS / "volatilite.csv", index=False, encoding="utf-8")
    print("\nVolatilité")
    print(vol.round(3).to_string(index=False))

    cond = conditions(evt)
    cond.to_csv(RESULTS / "conditions.csv", index=False, encoding="utf-8")
    print("\nConditions (coefficient de l'interaction)")
    print(cond[["condition", "ton", "variable", "n", "b", "et", "p_perm", "p_holm"]].round(3).to_string(index=False))

    comp = complements(evt)
    (RESULTS / "complements.json").write_text(
        json.dumps(comp, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n" + json.dumps(comp, indent=2, ensure_ascii=False))

    trajectoire(evt).to_csv(RESULTS / "trajectoire.csv", index=False, encoding="utf-8")


if __name__ == "__main__":
    main()
