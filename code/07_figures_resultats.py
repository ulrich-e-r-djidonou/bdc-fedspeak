"""
07_figures_resultats.py

Figures des résultats, tracées uniquement à partir des fichiers de results/.

Sorties (article/figures/) : effet_du_ton.png, volatilite_annonces.png,
          taux_et_bourse.png, courbe_specifications.png
"""

from __future__ import annotations

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from commun import RESULTS, charger_annonces, console_utf8, nombre_fr
from style_figures import (ANNONCE, COULEUR_TON, ENCRE, GRIS, NOM_TON, SECOND, axe_fr, enregistrer)


def effet_du_ton():
    r = pd.read_csv(RESULTS / "etude_evenement.csv")
    cadres = [("Rendements (points de base)", {"GoC_2Y": "GoC 2 ans", "GoC_10Y": "GoC 10 ans"}, 3.2),
              ("Prix (%)", {"USDCAD": "USD/CAD", "TSX": "S&P/TSX"}, 0.42)]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 2.9), gridspec_kw={"wspace": 0.28})
    for ax, (titre, variables, borne) in zip(axes, cadres):
        for i, var in enumerate(variables):
            for decalage, ton in ((0.16, "lexique"), (-0.16, "supervise")):
                l = r[(r["variable"] == var) & (r["ton"] == ton)].iloc[0]
                y = -i + decalage
                ax.plot([l["ic_bas"], l["ic_haut"]], [y, y], color=COULEUR_TON[ton], linewidth=2)
                ax.plot(l["b"], y, "o", markersize=8, color=COULEUR_TON[ton], markeredgecolor="white",
                        markeredgewidth=1.2, label=NOM_TON[ton] if i == 0 else None)
        ax.axvline(0, color=SECOND, linewidth=1.2, linestyle=(0, (6, 4)))
        ax.set_yticks([0, -1], variables.values())
        ax.tick_params(axis="y", labelcolor=ENCRE)
        ax.set_ylim(-1.5, 0.5)
        ax.set_xlim(-borne, borne)
        ax.grid(axis="y", visible=False)
        ax.set_title(titre)
        axe_fr(ax.xaxis, 1, signe=True)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncols=2, bbox_to_anchor=(0.5, -0.12))
    return enregistrer(fig, "effet_du_ton.png")


def volatilite_annonces():
    v = pd.read_csv(RESULTS / "volatilite.csv")
    noms = {"BT_3M": "Bon du Trésor 3 mois", "GoC_2Y": "GoC 2 ans", "GoC_5Y": "GoC 5 ans",
            "GoC_10Y": "GoC 10 ans", "USDCAD": "USD/CAD", "TSX": "S&P/TSX"}
    fig, ax = plt.subplots(figsize=(8.5, 3.2))
    for i, var in enumerate(noms):
        sq, ch = (v[(v["variable"] == var) & (v["groupe"] == g)].iloc[0] for g in ("statu_quo", "changement"))
        ax.plot([sq["rapport"], ch["rapport"]], [-i, -i], color=GRIS, linewidth=1.5, zorder=1)
        ax.plot(ch["rapport"], -i, "o", markersize=9, color=ANNONCE, markeredgecolor="white",
                label="Taux modifié" if i == 0 else None)
        ax.plot(sq["rapport"], -i, "o", markersize=8, markerfacecolor="white", markeredgecolor=ANNONCE,
                markeredgewidth=2, label="Statu quo" if i == 0 else None)
        for l, dx in ((sq, -9), (ch, 9)):
            if l["p"] < 0.05:
                gauche = (l is sq) == (sq["rapport"] <= ch["rapport"])
                ax.annotate(nombre_fr(l["rapport"], 1), (l["rapport"], -i), xytext=(-9 if gauche else 9, 0),
                            textcoords="offset points", ha="right" if gauche else "left",
                            va="center", fontsize=8, color=ENCRE)
    ax.axvline(1, color=SECOND, linewidth=1.2, linestyle=(0, (6, 4)))
    ax.text(1, 0.62, "jour ordinaire", ha="center", fontsize=8, color=SECOND)
    ax.set_yticks([-i for i in range(len(noms))], noms.values())
    ax.tick_params(axis="y", labelcolor=ENCRE)
    ax.set_ylim(-5.5, 0.55)
    ax.set_xlim(0.6, 4)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Écart-type des variations, rapporté à celui de jours ordinaires de la même année")
    axe_fr(ax.xaxis, 1)
    ax.legend(loc="lower right")
    return enregistrer(fig, "volatilite_annonces.png")


def taux_et_bourse():
    c = pd.read_csv(RESULTS / "chocs_par_annonce.csv", parse_dates=["date"])
    c = c.merge(charger_annonces()[["date", "decision_bp"]], on="date")
    info = json.loads((RESULTS / "chocs_information.json").read_text(encoding="utf-8"))
    placebo = pd.read_csv(RESULTS / "placebo_correlations.csv")["correlation"]
    obs = info["statistiques"]["correlation"]["annonces"]

    fig, (g, d) = plt.subplots(1, 2, figsize=(9.5, 3.7), gridspec_kw={"wspace": 0.25})
    change = c["decision_bp"].fillna(0) != 0
    g.axhline(0, color=GRIS, linewidth=1)
    g.axvline(0, color=GRIS, linewidth=1)
    g.plot(c.loc[~change, "surprise_taux"], c.loc[~change, "surprise_bourse"], "o", markersize=5,
           markerfacecolor="white", markeredgecolor=GRIS, markeredgewidth=1.2, label="Statu quo")
    g.plot(c.loc[change, "surprise_taux"], c.loc[change, "surprise_bourse"], "o", markersize=7,
           color=ANNONCE, markeredgecolor="white", label="Taux modifié")
    g.set_xlabel("Surprise de taux (points de base)")
    g.set_ylabel("S&P/TSX (%)")
    g.set_title("Chaque annonce")
    axe_fr(g.xaxis, signe=True)
    axe_fr(g.yaxis, signe=True)
    g.legend(loc="lower left", fontsize=8.5, handletextpad=0.3)

    d.hist(placebo, bins=40, color=GRIS, rwidth=0.9)
    d.axvline(obs, color=ANNONCE, linewidth=2.5)
    haut = d.get_ylim()[1]
    d.annotate(f"annonces\n{nombre_fr(obs)}", (obs, haut * 0.95), xytext=(6, 0),
               textcoords="offset points", va="top", fontsize=8.5)
    d.text(placebo.median() + 0.13, haut * 0.93, "5 000 tirages de\njours ordinaires",
           va="top", fontsize=8.5, color=SECOND)
    d.set_yticks([])
    d.grid(visible=False)
    d.spines["left"].set_visible(False)
    d.set_xlabel("Corrélation entre surprise de taux et bourse")
    d.set_title("Annonces contre jours ordinaires")
    axe_fr(d.xaxis, 1, signe=True)
    return enregistrer(fig, "taux_et_bourse.png")


CHOIX = {
    "ton": ("Mesure", {"lexique": "lexique", "publie": "lexique, comptage de mai", "origine": "lexique avant ajustement",
                       "sans_commerce": "lexique sans commerce", "supervise": "supervisé",
                       "prospectif": "supervisé, prospectif"}),
    "controles": ("Contrôles", {"aucun": "aucun", "decision": "décision", "decision_us": "+ États-Unis",
                                "decision_us_bt1m": "+ surprise 1 mois", "decision_us_bt3m": "+ surprise 3 mois"}),
    "fenetre": ("Fenêtre", {"j1": "J\u22121 à J+1", "j0": "J\u22121 à J"}),
    "echantillon": ("Échantillon", {"complet": "complet", "sans_fomc": "sans jours de la Fed", "sans_2020": "sans 2020"}),
}


def courbe_specifications(variable: str = "GoC_2Y"):
    s = pd.read_csv(RESULTS / "specifications.csv")
    s = s[s["variable"] == variable].sort_values("b").reset_index(drop=True)
    x = np.arange(len(s))
    principale = (s["ton"].isin(["lexique", "supervise"]) & (s["controles"] == "decision_us_bt3m")
                  & (s["fenetre"] == "j1") & (s["echantillon"] == "complet"))
    lignes = [(col, k, nom) for col, (_, valeurs) in CHOIX.items() for k, nom in valeurs.items()]

    fig, (haut, bas) = plt.subplots(2, 1, figsize=(9.5, 6.4), sharex=True,
                                    gridspec_kw={"height_ratios": [1.15, 1.6], "hspace": 0.06})
    signif = s["p"] < 0.05
    haut.vlines(x, s["ic_bas"], s["ic_haut"], color=np.where(signif, ANNONCE, GRIS), linewidth=1.4, alpha=0.7)
    haut.plot(x, s["b"], ".", color=ENCRE, markersize=3)
    for ton, couleur in COULEUR_TON.items():
        k = np.flatnonzero(principale & (s["ton"] == ton))
        haut.plot(k, s.loc[k, "b"], "o", markersize=8, color=couleur, markeredgecolor="white",
                  label=f"Spécification principale, {'lexique' if ton == 'lexique' else 'ton supervisé'}")
    haut.axhline(0, color=SECOND, linewidth=1.2, linestyle=(0, (6, 4)))
    haut.set_ylabel("Effet sur le 2 ans (pb)")
    axe_fr(haut.yaxis, signe=True)
    haut.legend(loc="upper left", fontsize=8.5)
    haut.grid(axis="x", visible=False)

    y = 0.0
    positions, noms = [], []
    precedent = None
    for col, k, nom in lignes:
        y -= 1.6 if precedent not in (None, col) else 1.0
        precedent = col
        retenu = (s[col] == k).to_numpy()
        bas.plot(x[retenu], np.full(retenu.sum(), y), "|", color=ENCRE, markersize=6, markeredgewidth=1)
        positions.append(y)
        noms.append(nom)
    bas.set_yticks(positions, noms, fontsize=8)
    bas.grid(visible=False)
    bas.spines[["bottom", "left"]].set_visible(False)
    bas.set_xticks([])
    bas.set_xlim(-2, len(s) + 1)
    bas.set_xlabel(f"{len(s)} spécifications, de la plus négative à la plus positive")
    return enregistrer(fig, "courbe_specifications.png")


def main() -> None:
    console_utf8()
    effet_du_ton()
    volatilite_annonces()
    taux_et_bourse()
    courbe_specifications()


if __name__ == "__main__":
    main()
