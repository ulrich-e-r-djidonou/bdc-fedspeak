"""
estimation.py

Outils statistiques communs aux scripts 05 : moindres carrés avec
erreurs-types HC3, test par permutation, correction de Holm, effet minimal
détectable, et test de Clark et West.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats

GRAINE = 20261221


@dataclass
class Regression:
    b: np.ndarray
    et: np.ndarray       # erreurs-types HC3
    residus: np.ndarray
    ddl: int
    r2: float

    def p(self, j: int) -> float:
        return float(2 * stats.t.sf(abs(self.b[j] / self.et[j]), self.ddl))

    def ic(self, j: int, niveau: float = 0.95) -> tuple[float, float]:
        q = stats.t.ppf(0.5 + niveau / 2, self.ddl)
        return float(self.b[j] - q * self.et[j]), float(self.b[j] + q * self.et[j])


def mco(y: np.ndarray, X: np.ndarray) -> Regression:
    """Moindres carrés, variance HC3. X contient déjà la constante."""
    n, k = X.shape
    if np.linalg.matrix_rank(X) < k:
        raise ValueError("Régresseurs colinéaires")
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    levier = np.einsum("ij,jk,ik->i", X, XtX_inv, X)
    u = e / (1 - levier)
    V = XtX_inv @ (X.T * u**2) @ X @ XtX_inv
    r2 = 1 - e @ e / np.sum((y - y.mean()) ** 2)
    return Regression(b, np.sqrt(np.diag(V)), e, n - k, float(r2))


def p_permutation(y: np.ndarray, x: np.ndarray, Z: np.ndarray, tirages: int = 4999,
                  graine: int = GRAINE) -> float:
    """Test bilatéral de Freedman et Lane sur le coefficient de x, sachant Z.

    Les résidus du modèle sans x sont permutés, puis le t (HC3) est recalculé
    à chaque tirage. Valide sans normalité, ce qui compte ici : quelques
    annonces, 2020 et 2022 surtout, portent des variations extrêmes.
    """
    rng = np.random.default_rng(graine)
    ez = y - Z @ np.linalg.pinv(Z) @ y
    tirees = np.column_stack([ez] + [rng.permutation(ez) for _ in range(tirages)])
    t = np.abs(t_par_colonne(x, Z, tirees))
    return float((1 + np.sum(t[1:] >= t[0] * (1 - 1e-12))) / (tirages + 1))


def t_par_colonne(x: np.ndarray, Z: np.ndarray, residus_y: np.ndarray) -> np.ndarray:
    """Statistique t (HC3) du coefficient de x, sachant Z, pour chaque colonne de résidus."""
    X = np.column_stack([Z, x])
    PX = X @ np.linalg.pinv(X)
    x_t = x - Z @ np.linalg.pinv(Z) @ x
    poids = (x_t / (1 - np.diag(PX))) ** 2
    return x_t @ residus_y / np.sqrt(poids @ (residus_y - PX @ residus_y) ** 2)


def holm(p: list[float]) -> list[float]:
    """Valeurs p ajustées de Holm, dans l'ordre d'entrée."""
    p = np.asarray(p, float)
    ordre = np.argsort(p)
    ajustees = np.minimum(1, np.maximum.accumulate((len(p) - np.arange(len(p))) * p[ordre]))
    out = np.empty_like(ajustees)
    out[ordre] = ajustees
    return out.tolist()


def effet_minimal_detectable(et: float, ddl: int, seuil: float = 0.05,
                             puissance: float = 0.80) -> float:
    return float((stats.t.ppf(1 - seuil / 2, ddl) + stats.t.ppf(puissance, ddl)) * et)


def clark_west(y: np.ndarray, petit: np.ndarray, grand: np.ndarray) -> tuple[float, float]:
    """Clark et West (2007) : le modèle élargi prévoit-il mieux que le modèle emboîté ?

    Retourne la statistique et la valeur p unilatérale.
    """
    f = (y - petit) ** 2 - ((y - grand) ** 2 - (petit - grand) ** 2)
    t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f)))
    return float(t), float(stats.norm.sf(t))


def centrer_reduire(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, float)
    return (x - np.nanmean(x)) / np.nanstd(x, ddof=1)


def tirage_apparie(annees_evt: np.ndarray, annees_ord: np.ndarray, tirages: int,
                   graine: int = GRAINE) -> np.ndarray:
    """Indices de fenêtres ordinaires, autant par année que d'annonces.

    Retourne un tableau (tirages, nombre d'annonces), sans remise dans un tirage.
    """
    rng = np.random.default_rng(graine)
    blocs = []
    for an in np.unique(annees_evt):
        candidats = np.flatnonzero(annees_ord == an)
        n = int(np.sum(annees_evt == an))
        rang = rng.random((tirages, len(candidats))).argpartition(n - 1, axis=1)[:, :n]
        blocs.append(candidats[rang])
    return np.concatenate(blocs, axis=1)
