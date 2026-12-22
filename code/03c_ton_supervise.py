"""
03c_ton_supervise.py

Seconde mesure du ton, apprise sur des annotations humaines, et validation
des deux mesures sur des phrases de la Banque du Canada annotées à la main.

Données : Shah et coll. (2025), « Words That Unite The World », NeurIPS
Datasets and Benchmarks. 25 000 phrases de 25 banques centrales, 1 000 par
banque, classées hawkish, dovish, neutral ou irrelevant par des annotateurs.
Licence CC BY-NC-SA 4.0 : les phrases sont téléchargées à l'exécution et ne
sont pas republiées ici.

Le classifieur (TF-IDF de mots et de paires de mots, régression logistique,
réglages par défaut) est entraîné sur les 24 AUTRES banques centrales. Les
1 000 phrases canadiennes ne servent qu'à l'évaluer : ni leurs étiquettes, ni
les décisions de taux, ni les marchés n'entrent dans la mesure.

Sorties : data/processed/ton_supervise.csv
          results/validation_ton.json
"""

from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.pipeline import Pipeline, make_pipeline

from commun import EXTERNE, GEL_LEXIQUE, PROCESSED, RESULTS, console_utf8
from lexicon_tone import get_lexicons
from lexiques_variantes import lexique_origine

# Révision figée du jeu de données, pour que la mesure soit reproductible.
JEU = "gtfintechlab/all_annotated_sentences_25000"
REVISION = "4f0f2a418e336cac4cb3177a86765ad511ca38d5"
FICHIER = "https://huggingface.co/datasets/{}/resolve/{}/5768/{}-00000-of-00001.parquet"
BANQUE = "bank_of_canada"
CLASSES = ["dovish", "neutral", "hawkish"]


def charger_annotations() -> pd.DataFrame:
    cache = EXTERNE / "phrases_annotees.parquet"
    if not cache.exists():
        EXTERNE.mkdir(parents=True, exist_ok=True)
        morceaux = []
        for partie in ("train", "val", "test"):
            r = requests.get(FICHIER.format(JEU, REVISION, partie), timeout=120)
            r.raise_for_status()
            chemin = EXTERNE / f"annotees_{partie}.parquet"
            chemin.write_bytes(r.content)
            morceaux.append(pd.read_parquet(chemin))
            chemin.unlink()
        pd.concat(morceaux, ignore_index=True).to_parquet(cache)
    a = pd.read_parquet(cache)
    # « irrelevant » : aucune orientation, comme « neutral ».
    a["orientation"] = a["stance_label"].replace({"irrelevant": "neutral"})
    a["prospective"] = a["time_label"] == "forward looking"
    return a


def nouveau_classifieur() -> Pipeline:
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
        LogisticRegression(max_iter=1000, class_weight="balanced"),
    )


def phrases_de_fond(texte: str) -> list[str]:
    """Phrases du communiqué, sans l'énoncé de la décision ni la note finale.

    La première phrase annonce le taux et la suivante en déduit le taux
    d'escompte : les garder ferait du ton une copie de la décision.
    """
    corps = re.split(r"\bInformation notes?\b", texte)[0]
    phrases = re.split(r"(?<=[.!?])\s+(?=[A-Z\u201c\"])", corps)[1:]
    return [p.strip() for p in phrases
            if len(p.split()) >= 4 and not p.startswith("The Bank Rate is")]


def orientation_lexique(phrases: pd.Series, lexique: tuple[set[str], set[str]]) -> np.ndarray:
    """Classe une phrase selon le signe du décompte hawkish moins dovish."""
    from importlib import import_module
    indice = import_module("03_tone_index")
    motif, sens = indice.compiler(*lexique)
    signes = []
    for p in phrases:
        h, d = indice.compter(p, motif, sens)
        signes.append(np.sign(sum(h.values()) - sum(d.values())))
    return np.array([CLASSES[int(s) + 1] for s in signes])


def f1_macro(matrice: np.ndarray) -> float:
    diag = np.diag(matrice)
    denominateur = matrice.sum(0) + matrice.sum(1)
    return float(np.mean(np.divide(2 * diag, denominateur, out=np.zeros(3), where=denominateur > 0)))


def evaluer(vrai: np.ndarray, predit: np.ndarray) -> dict:
    m = confusion_matrix(vrai, predit, labels=CLASSES)
    rappel = np.diag(m) / m.sum(1)
    # None (et non NaN, que le JSON n'admet pas) pour une classe jamais prédite.
    precision = [round(float(m[k, k] / m[:, k].sum()), 4) if m[:, k].sum() else None for k in range(3)]
    # Sur les phrases orientées : combien la mesure en repère, et parmi elles
    # combien elle met du bon côté.
    orientees = m[0].sum() + m[2].sum()
    juste, inverse = m[0, 0] + m[2, 2], m[0, 2] + m[2, 0]
    return {
        "exactitude": float(np.diag(m).sum() / m.sum()),
        "f1_macro": f1_macro(m),
        "rappel": dict(zip(CLASSES, rappel.round(4).tolist())),
        "precision": dict(zip(CLASSES, precision)),
        "part_reperee": float((juste + inverse) / orientees),
        "part_bon_sens": float(juste / (juste + inverse)) if juste + inverse else None,
        "matrice": m.tolist(),
    }


def ecart_f1(vrai: np.ndarray, a: np.ndarray, b: np.ndarray, tirages: int = 2000) -> dict:
    """Écart de F1 macro entre deux mesures, intervalle bootstrap apparié."""
    rng = np.random.default_rng(20261221)
    code = {c: i for i, c in enumerate(CLASSES)}
    v, x, y = (np.array([code[c] for c in s]) for s in (vrai, a, b))
    ecarts = []
    for _ in range(tirages):
        k = rng.integers(0, len(v), len(v))
        ma = np.bincount(3 * v[k] + x[k], minlength=9).reshape(3, 3)
        mb = np.bincount(3 * v[k] + y[k], minlength=9).reshape(3, 3)
        ecarts.append(f1_macro(ma) - f1_macro(mb))
    bas, haut = np.percentile(ecarts, [2.5, 97.5])
    return {"bas": float(bas), "haut": float(haut)}


def main() -> None:
    console_utf8()
    annotations = charger_annotations()
    canada = annotations[annotations["bank_name"] == BANQUE]
    autres = annotations[annotations["bank_name"] != BANQUE]
    # Une phrase canadienne reprise mot pour mot ailleurs fausserait le test.
    autres = autres[~autres["sentences"].isin(canada["sentences"])]
    print(f"Entraînement : {len(autres)} phrases de {autres['bank_name'].nunique()} banques ; "
          f"évaluation : {len(canada)} phrases de la Banque du Canada")

    orientation = nouveau_classifieur().fit(autres["sentences"], autres["orientation"])
    temporalite = nouveau_classifieur().fit(autres["sentences"], autres["prospective"])

    vrai = canada["orientation"].to_numpy()
    predictions = {
        "supervise": orientation.predict(canada["sentences"]),
        "lexique": orientation_lexique(canada["sentences"], get_lexicons()),
        "lexique_origine": orientation_lexique(canada["sentences"], lexique_origine()),
        "toujours_neutre": np.full(len(canada), "neutral"),
    }
    validation = {nom: evaluer(vrai, p) for nom, p in predictions.items()}
    validation["ecart_f1_supervise_moins_lexique"] = ecart_f1(
        vrai, predictions["supervise"], predictions["lexique"])
    exact_temps = float((temporalite.predict(canada["sentences"]) == canada["prospective"]).mean())
    validation["temporalite_exactitude"] = exact_temps
    validation["n_phrases"] = len(canada)
    validation["annees"] = [int(canada["year"].min()), int(canada["year"].max())]

    # --- Application aux communiqués --------------------------------------
    clean = pd.read_csv(PROCESSED / "boc_press_releases_clean.csv", parse_dates=["date"])
    lignes = []
    i_h, i_d = (list(orientation.classes_).index(c) for c in ("hawkish", "dovish"))
    for _, c in clean.iterrows():
        phrases = phrases_de_fond(c["body_clean"])
        p = orientation.predict_proba(phrases)
        net = p[:, i_h] - p[:, i_d]
        prospectif = temporalite.predict(phrases)
        classe = p.argmax(1)
        lignes.append({
            "date": c["date"].date(), "n_phrases": len(phrases),
            "ton_supervise": net.mean(),
            "ton_prospectif": net[prospectif].mean() if prospectif.any() else np.nan,
            "part_hawkish": (classe == i_h).mean(), "part_dovish": (classe == i_d).mean(),
            "part_prospective": prospectif.mean(),
        })
    ton = pd.DataFrame(lignes)
    ton.round(6).to_csv(PROCESSED / "ton_supervise.csv", index=False, encoding="utf-8")

    lexique = pd.read_csv(PROCESSED / "tone_index.csv", parse_dates=["date"])
    joint = lexique.assign(sup=ton["ton_supervise"].to_numpy())
    apres = joint["date"] > GEL_LEXIQUE
    validation["correlation_lexique_supervise"] = {
        "jusqu_au_gel": float(joint.loc[~apres, "tone_score_net"].corr(joint.loc[~apres, "sup"])),
        "ensemble": float(joint["tone_score_net"].corr(joint["sup"])),
    }
    validation["correlation_avec_decision"] = {
        "lexique": float(joint["tone_score_net"].corr(joint["rate_change_bp"])),
        "supervise": float(joint["sup"].corr(joint["rate_change_bp"])),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "validation_ton.json").write_text(
        json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")

    for nom in predictions:
        v = validation[nom]
        print(f"  {nom:16s} F1 macro {v['f1_macro']:.3f}  exactitude {v['exactitude']:.3f}  "
              f"repérées {v['part_reperee']:.2f}  bon sens {v['part_bon_sens'] or float('nan'):.2f}")
    print("  écart de F1 (supervisé - lexique), IC 95 % :",
          validation["ecart_f1_supervise_moins_lexique"])
    print("  corrélations :", validation["correlation_lexique_supervise"],
          validation["correlation_avec_decision"])
    print(joint.assign(z=lambda d: (d["sup"] - d["sup"].mean()) / d["sup"].std())
          .tail(8)[["date", "rate_change_bp", "tone_score_net", "sup", "z"]].to_string(index=False))


if __name__ == "__main__":
    main()
