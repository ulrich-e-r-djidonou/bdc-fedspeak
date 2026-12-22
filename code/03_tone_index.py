"""
03_tone_index.py

Construit l'indice de ton hawkish/dovish à partir des communiqués nettoyés.

  score net      = (n_hawkish - n_dovish) / (n_hawkish + n_dovish)
  score par 1000 = (n_hawkish - n_dovish) / n_mots * 1000

Chaque passage du texte est compté une seule fois, pour l'expression la plus
longue qui le couvre. Compter chaque terme séparément donnait deux points à
« downside risks » (aussi reconnu comme « downside risk »), et un point
hawkish à « weak price pressures », pourtant dans la liste dovish.

Entrée  : data/processed/boc_press_releases_clean.csv
Sorties : data/processed/tone_index.csv
          data/processed/tone_diagnostics.csv (termes reconnus, pour contrôle)
"""

from __future__ import annotations

import re
from collections import Counter

import pandas as pd

from commun import PROCESSED, console_utf8
from lexicon_tone import get_lexicons

INPUT = PROCESSED / "boc_press_releases_clean.csv"
OUT_INDEX = PROCESSED / "tone_index.csv"
OUT_DIAG = PROCESSED / "tone_diagnostics.csv"


def compiler(hawkish: set[str], dovish: set[str]) -> tuple[re.Pattern, dict[str, int]]:
    """Motif unique, termes les plus longs d'abord, et sens de chaque terme."""
    sens = {t: 1 for t in hawkish} | {t: -1 for t in dovish}
    termes = sorted(sens, key=len, reverse=True)
    motif = re.compile(r"\b(?:" + "|".join(map(re.escape, termes)) + r")\b")
    return motif, sens


def normaliser(texte: str) -> str:
    return re.sub(r"\s+", " ", texte.lower().replace("\u2019", "'"))


def compter(texte: str, motif: re.Pattern, sens: dict[str, int]) -> tuple[Counter, Counter]:
    """Occurrences (hawkish, dovish) par terme, sans double compte."""
    h, d = Counter(), Counter()
    for terme in motif.findall(normaliser(texte)):
        (h if sens[terme] > 0 else d)[terme] += 1
    return h, d


def score_net(n_h: int, n_d: int) -> float:
    return (n_h - n_d) / (n_h + n_d) if n_h + n_d else 0.0


def score_release(texte: str, motif: re.Pattern, sens: dict[str, int]) -> dict:
    texte = texte if isinstance(texte, str) else ""
    n_mots = len(re.findall(r"\b\w+\b", texte))
    h, d = compter(texte, motif, sens)
    n_h, n_d = sum(h.values()), sum(d.values())
    liste = lambda c: "; ".join(f"{t}({n})" for t, n in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:8])
    return {
        "n_words": n_mots,
        "n_hawkish": n_h,
        "n_dovish": n_d,
        "tone_score_net": score_net(n_h, n_d),
        "tone_score_per_kw": (n_h - n_d) / n_mots * 1000 if n_mots else 0.0,
        "hawkish_terms": liste(h),
        "dovish_terms": liste(d),
    }


def main() -> None:
    console_utf8()
    if not INPUT.exists():
        raise SystemExit(f"Fichier introuvable : {INPUT}. Lance 02_clean_text.py d'abord.")
    df = pd.read_csv(INPUT, parse_dates=["date"]).sort_values("date").reset_index(drop=True)
    hawkish, dovish = get_lexicons()
    motif, sens = compiler(hawkish, dovish)
    print(f"{len(df)} communiqués ; lexique : {len(hawkish)} hawkish, {len(dovish)} dovish")

    scores = pd.DataFrame([score_release(t, motif, sens) for t in df["body_clean"]])
    out = pd.concat([df[["date", "url", "title", "rate_pct", "rate_change_bp"]], scores], axis=1)

    out[["date", "title", "n_words", "n_hawkish", "n_dovish", "tone_score_net",
         "tone_score_per_kw", "hawkish_terms", "dovish_terms"]].to_csv(
        OUT_DIAG, index=False, encoding="utf-8")
    out[["date", "url", "title", "rate_pct", "rate_change_bp", "n_words", "n_hawkish",
         "n_dovish", "tone_score_net", "tone_score_per_kw"]].to_csv(
        OUT_INDEX, index=False, encoding="utf-8")

    corr = out["tone_score_net"].corr(out["rate_change_bp"])
    print(f"Corrélation entre le ton et la décision annoncée : {corr:.3f}")
    print(out.tail(8)[["date", "rate_pct", "rate_change_bp", "n_hawkish",
                       "n_dovish", "tone_score_net"]].to_string(index=False))


if __name__ == "__main__":
    main()
