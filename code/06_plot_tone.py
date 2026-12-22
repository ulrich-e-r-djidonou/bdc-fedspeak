"""
06_plot_tone.py

Trace le ton des communiqués et le taux cible, sur toute la période puis
depuis 2022. Le taux et le ton ont chacun leur cadre : deux échelles sur un
même cadre feraient apparaître une corrélation choisie par le dessinateur.

Les bornes de l'axe suivent les données. Figées à juin 2026, elles cachaient
les cinq dernières annonces, dont les deux hausses de l'automne.

Sorties : article/figures/tone_vs_rate.png
          article/figures/tone_episodes_macklem.png
"""

from __future__ import annotations

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from commun import (DECISIONS_AVANT_V39079, GEL_LEXIQUE, charger_annonces, charger_marche,
                    console_utf8, nombre_fr)
from estimation import centrer_reduire
from panneau import charger_tons
from style_figures import (COULEUR_TON, ENCRE, GRIS, NOM_TON, SECOND, axe_fr, enregistrer)

MARGE = pd.DateOffset(days=60)


def taux_cible() -> pd.Series:
    """Taux cible quotidien, prolongé avant avril 2009 par les trois premières décisions."""
    debut = pd.Series({pd.Timestamp(d): apres for d, (_, apres) in DECISIONS_AVANT_V39079.items()})
    s = charger_marche()["OvernightTarget"].dropna()
    return pd.concat([debut[debut.index < s.index[0]], s])


def cadre_taux(ax, taux: pd.Series) -> None:
    ax.step(taux.index, taux, where="post", color=ENCRE, linewidth=1.6)
    ax.set_title("Taux cible du financement à un jour (%)")
    ax.set_ylim(0, 5.5)
    axe_fr(ax.yaxis)


def tracer_ensemble(tons: pd.DataFrame, taux: pd.Series):
    fig, axes = plt.subplots(3, 1, figsize=(9.5, 7), sharex=True,
                             gridspec_kw={"height_ratios": [1, 1.1, 1.1], "hspace": 0.32})
    cadre_taux(axes[0], taux)
    for ax, ton in zip(axes[1:], COULEUR_TON):
        ax.axhline(0, color=GRIS, linewidth=1)
        ax.vlines(tons["date"], 0, tons[ton], color=COULEUR_TON[ton], linewidth=1.1, alpha=0.45)
        ax.plot(tons["date"], tons[ton], "o", markersize=3.6, color=COULEUR_TON[ton],
                markeredgecolor="white", markeredgewidth=0.5)
        ax.set_title(NOM_TON[ton] + " : positif = restrictif, négatif = accommodant")
        axe_fr(ax.yaxis, 1, signe=True)
    axes[1].set_ylim(-1.12, 1.12)
    axes[2].set_xlim(tons["date"].min() - MARGE, max(tons["date"].max(), taux.index[-1]) + MARGE)
    axes[2].xaxis.set_major_locator(mdates.YearLocator(2))
    axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    return enregistrer(fig, "tone_vs_rate.png")


def tracer_depuis_2022(tons: pd.DataFrame, taux: pd.Series, annonces: pd.DataFrame):
    debut = pd.Timestamp("2022-01-01")
    fig, (haut, bas) = plt.subplots(2, 1, figsize=(9.5, 6), sharex=True,
                                    gridspec_kw={"height_ratios": [1, 1.6], "hspace": 0.2})
    cadre_taux(haut, taux[taux.index >= debut])

    # Écarts-types calculés sur toute la période : les deux mesures deviennent comparables.
    z = tons.assign(**{t: centrer_reduire(tons[t]) for t in COULEUR_TON})
    z = z[z["date"] >= debut]
    bas.axhline(0, color=GRIS, linewidth=1)
    for ton, couleur in COULEUR_TON.items():
        bas.plot(z["date"], z[ton], "-o", color=couleur, linewidth=1.6, markersize=5,
                 markeredgecolor="white", markeredgewidth=0.8, label=NOM_TON[ton])
    bas.axvline(GEL_LEXIQUE, color=SECOND, linewidth=1.2, linestyle=(0, (6, 4)))
    bornes = z[list(COULEUR_TON)].to_numpy()
    bas.set_ylim(np.nanmin(bornes) - 0.35, np.nanmax(bornes) + 0.35)
    bas.annotate("dernier ajustement\ndu lexique", xy=(GEL_LEXIQUE, np.nanmax(bornes)), xytext=(-6, 0),
                 textcoords="offset points", ha="right", va="top", fontsize=8, color=SECOND)
    bas.set_title("Ton des communiqués, en écarts-types de la période 2009 à aujourd'hui")
    axe_fr(bas.yaxis, signe=True)
    bas.legend(loc="lower left", ncols=2, fontsize=8.5, bbox_to_anchor=(0, -0.24))

    dernier = annonces.dropna(subset=["taux_apres"]).iloc[-1]
    haut.annotate(f"{nombre_fr(dernier['taux_apres'])} %", xy=(taux.index[-1], dernier["taux_apres"]),
                  xytext=(0, 6), textcoords="offset points", ha="right", fontsize=8.5, color=ENCRE)
    bas.set_xlim(debut - pd.DateOffset(days=15), max(tons["date"].max(), taux.index[-1]) + MARGE)
    bas.xaxis.set_major_locator(mdates.YearLocator())
    bas.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    return enregistrer(fig, "tone_episodes_macklem.png")


def main() -> None:
    console_utf8()
    tons, taux, annonces = charger_tons(), taux_cible(), charger_annonces()
    print(f"Ton : {len(tons)} communiqués, jusqu'au {tons['date'].max().date()}")
    tracer_ensemble(tons, taux)
    tracer_depuis_2022(tons, taux, annonces)


if __name__ == "__main__":
    main()
