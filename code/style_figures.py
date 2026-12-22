"""
style_figures.py

Style commun des figures : une couleur par objet, toujours la même (bleu pour
le lexique, orange pour le ton supervisé, vert pour les jours d'annonce, gris
pour les jours ordinaires), grilles discrètes, un seul axe vertical par cadre.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from commun import FIGURES, nombre_fr

LEXIQUE = "#257de0"
SUPERVISE = "#f47230"
ANNONCE = "#00a888"
ENCRE = "#191919"
SECOND = "#666666"
GRIS = "#b5b5b5"
GRILLE = "#e6e6e6"

COULEUR_TON = {"lexique": LEXIQUE, "supervise": SUPERVISE}
NOM_TON = {"lexique": "Lexique (gelé en avril 2026)",
           "supervise": "Ton supervisé (annotations humaines)"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9, "text.color": ENCRE,
    "axes.labelcolor": SECOND, "axes.edgecolor": GRIS, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.grid": True, "axes.axisbelow": True, "grid.color": GRILLE, "grid.linewidth": 0.8,
    "xtick.color": SECOND, "ytick.color": SECOND, "xtick.major.size": 0, "ytick.major.size": 0,
    "legend.frameon": False, "figure.facecolor": "white", "savefig.facecolor": "white",
})


def axe_fr(axe, dec: int = 0, signe: bool = False) -> None:
    """Virgule décimale et vrai signe moins sur les graduations."""
    axe.set_major_formatter(FuncFormatter(lambda v, _: nombre_fr(v, dec, signe)))


def enregistrer(fig, nom: str):
    FIGURES.mkdir(parents=True, exist_ok=True)
    chemin = FIGURES / nom
    fig.savefig(chemin, dpi=170, bbox_inches="tight")
    plt.close(fig)
    print(f"  {nom}")
    return chemin
