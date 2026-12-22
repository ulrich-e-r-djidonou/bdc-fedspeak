"""
lexiques_variantes.py

Variantes du lexique qui servent uniquement aux tests de robustesse.

  - origine       : liste du commit e30e023 (30 avril 2026, 11 h 37), avant
                    l'enrichissement fait en regardant la corrélation avec les
                    décisions de taux. Seule version jamais ajustée aux données.
  - sans commerce : lexique courant moins les termes de guerre commerciale,
                    qui décrivent un sujet plutôt qu'une orientation.
  - publié        : lexique courant avec le comptage de mai 2026 (doubles
                    comptes compris), pour mesurer l'effet de la correction.
"""

from __future__ import annotations

import re

from lexicon_tone import DOVISH_FR, HAWKISH_FR, get_lexicons

HAWKISH_ORIGINE = {
    "raise rates", "increase rates", "hike", "tighten", "tightening",
    "remove accommodation", "reduce stimulus", "withdraw stimulus",
    "inflation pressure", "inflation pressures", "inflationary pressure",
    "inflationary pressures", "above target", "elevated inflation",
    "persistent inflation", "broad-based price increases",
    "overheating", "excess demand", "capacity pressures",
    "strong growth", "robust growth", "solid expansion",
    "tight labour market", "tight labor market", "wage pressures",
    "further increases", "additional tightening", "policy needs to be more restrictive",
    "rates need to rise", "monetary policy will need to tighten",
}

DOVISH_ORIGINE = {
    "cut rates", "lower rates", "reduce rates", "ease", "easing",
    "accommodative", "stimulative", "supportive policy",
    "weak growth", "subdued growth", "slowing economy", "economic slack",
    "downside risks", "elevated uncertainty", "weakness", "soft demand",
    "deteriorating", "contracting", "contraction", "recession",
    "below target", "subdued inflation", "weak price pressures",
    "easing inflation", "disinflation", "inflation moderating",
    "inflation expected to ease", "inflation has slowed",
    "further cuts", "additional easing", "policy needs to remain accommodative",
    "support the economy", "more easing may be required",
}

TERMES_COMMERCE = {"trade tensions", "trade conflict", "trade war", "tariff", "tariffs"}


def lexique_origine() -> tuple[set[str], set[str]]:
    return HAWKISH_ORIGINE | HAWKISH_FR, DOVISH_ORIGINE | DOVISH_FR


def lexique_sans_commerce() -> tuple[set[str], set[str]]:
    hawkish, dovish = get_lexicons()
    return hawkish, dovish - TERMES_COMMERCE


def compter_publie(texte: str, termes: set[str]) -> int:
    """Comptage de mai 2026 : chaque terme séparément, sous-chaînes comprises."""
    texte = texte.lower()
    return sum(
        texte.count(t) if " " in t else len(re.findall(rf"\b{re.escape(t)}\b", texte))
        for t in termes
    )
