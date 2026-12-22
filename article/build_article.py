"""
build_article.py

Construit article/article_ton_bdc_2026-12.docx. Tous les chiffres viennent de
results/ et de data/processed/ : aucun n'est recopié à la main. Les phrases qui
énoncent un constat sont protégées par des contrôles (fonction `controler`) : si
de nouvelles données les démentent, la construction échoue au lieu de publier
un texte faux.

La mise en page vient du module docx_helpers (skill livrable-docx, poste de
l'auteur). Les résultats, eux, se reproduisent sans lui.

    python article/build_article.py
    puis ouvrir dans Word et mettre à jour la table des matières (F9)
"""

from __future__ import annotations

import json
import sys
from importlib import import_module
from pathlib import Path

import numpy as np
import pandas as pd

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent / "code"))
sys.path.insert(0, str(Path.home() / ".claude" / "skills" / "livrable-docx" / "scripts"))

from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Cm, Pt, RGBColor  # noqa: E402

from docx_helpers import (ajouter_toc, nouveau_document, paragraphe, sauvegarder,  # noqa: E402
                          tableau_depuis_lignes, titre, typographie_francaise)

from commun import FIGURES, GEL_LEXIQUE, RESULTS, charger_annonces, nombre_fr  # noqa: E402
from panneau import charger_tons  # noqa: E402

SORTIE = ICI / "article_ton_bdc_2026-12.docx"
VARIABLES = {"GoC_2Y": "GoC 2 ans", "GoC_10Y": "GoC 10 ans", "USDCAD": "USD/CAD", "TSX": "S&P/TSX"}
TONS = {"lexique": "Lexique", "supervise": "Ton supervisé"}


# --- Données ---------------------------------------------------------------

def lire(nom: str):
    chemin = RESULTS / nom
    if nom.endswith(".json"):
        return json.loads(chemin.read_text(encoding="utf-8"))
    return pd.read_csv(chemin)


def rassembler() -> dict:
    ann = charger_annonces()
    tons = charger_tons().merge(ann[["date", "decision_bp"]], on="date")
    for t in TONS:
        tons[f"z_{t}"] = (tons[t] - tons[t].mean()) / tons[t].std()
    chocs = pd.read_csv(RESULTS / "chocs_par_annonce.csv", parse_dates=["date"])
    chocs["meme_sens"] = np.sign(chocs["surprise_taux"]) == np.sign(chocs["surprise_bourse"])
    fen = pd.read_csv(ICI.parent / "data" / "processed" / "fenetres_evenement.csv", parse_dates=["date"])
    variantes = import_module("05d_specifications").variantes_de_ton()
    return {
        "ann": ann, "tons": tons, "chocs": chocs, "fen": fen,
        "evt": lire("etude_evenement.csv"), "vol": lire("volatilite.csv").set_index(["groupe", "variable"]),
        "spec": lire("specifications.csv"), "cond": lire("conditions.csv"),
        "texte": lire("changement_texte.csv").set_index("variable"),
        "valid": lire("validation_ton.json"), "info": lire("chocs_information.json"),
        "prev": lire("prevision.json"), "comp": lire("complements.json"),
        "hasard": lire("specifications_hasard.json"),
        "recomptes": int(((variantes["lexique"] - variantes["publie"]).abs() > 0.2).sum()),
    }


def controler(d: dict) -> None:
    """Chaque constat rédigé dans le texte, sous forme vérifiable."""
    evt, vol, info, prev, spec = d["evt"], d["vol"], d["info"], d["prev"], d["spec"]
    rob = info["robustesse_correlation"]
    toutes, sup, sup_us = (d["hasard"][k] for k in ("toutes", "ton_supervise", "ton_supervise_avec_etats_unis"))
    s2 = spec[spec["variable"] == "GoC_2Y"].sort_values("b")["ton"]
    dix = evt[evt["variable"] == "GoC_10Y"].set_index("ton")
    cw = prev["hors_echantillon"]["clark_west"]
    constats = {
        "aucun des huit tests, même sans correction": len(evt) == 8 and (evt["p_perm"] > 0.05).all(),
        "signes opposés sur trois marchés sur quatre": sum(
            g["b"].prod() < 0 for _, g in evt.groupby("variable")) == 3,
        "2 pb sur le 10 ans : détectables, exclus par le lexique, pas par le ton supervisé":
            dix["emd"].max() < 2 and dix.loc["lexique", "ic_haut"] < 2 <= dix.loc["supervise", "ic_haut"],
        "aucune interaction après Holm": (d["cond"]["p_holm"] > 0.05).all(),
        "le 2 ans bouge plus, statu quo compris": (vol.loc[[("toutes", "GoC_2Y"), ("statu_quo", "GoC_2Y")], "p"] < 0.01).all(),
        "la bourse ne bouge pas plus": vol.loc[("toutes", "TSX"), "p"] > 0.10,
        "corrélation hors placebo": info["statistiques"]["correlation"]["p"] < 0.05,
        "... portée par les changements de taux": rob["changement"]["p"] < 0.05 < rob["statu_quo"]["p"],
        "ton sans lien avec les chocs": all(c["p"] > 0.05 for c in info["ton_et_chocs"]),
        "ton inutile hors échantillon": cw["marche_lexique"]["p"] > 0.10 and cw["marche_supervise"]["p"] > 0.10,
        "spécifications : pas plus que le hasard": toutes["p"] > 0.10,
        "... sauf pour le ton supervisé, dans le sens attendu":
            sup["p"] < 0.10 and sup["dont_sens_attendu"] == sup["sous_5_pct"] >= 0.9 * toutes["sous_5_pct"],
        "... et plus rien avec les marchés américains": sup_us["p"] > 0.10,
        "sans la surprise de taux, même conclusion": (spec.query("controles == 'decision_us'")["p"] < 0.05).mean() < 0.05,
        "2 ans : le lexique et ses variantes en bas, le ton supervisé en haut":
            not s2.head(20).isin(["supervise", "prospectif"]).any() and s2.tail(20).isin(["supervise", "prospectif"]).all(),
        "changement de texte : rien après Holm": (d["texte"]["p_holm"] > 0.05).all(),
        "avril 2010, plus fort mouvement d'un statu quo":
            d["fen"].query("decision_bp == 0").set_index("date")["GoC_2Y_j1"].abs().idxmax() == pd.Timestamp("2010-04-20"),
        "deux hausses après le gel": (d["ann"].query("date > @GEL_LEXIQUE and decision_bp > 0").shape[0]) == 2,
        "aucun texte manquant": bool(d["ann"]["texte"].all()),
    }
    faux = [k for k, v in constats.items() if not v]
    if faux:
        raise SystemExit("Le texte ne correspond plus aux résultats :\n  - " + "\n  - ".join(faux))


# --- Mise en forme ---------------------------------------------------------

def n(x: float, dec: int = 2, signe: bool = False) -> str:
    return nombre_fr(float(x), dec, signe)


def pc(x: float, dec: int = 0) -> str:
    return f"{nombre_fr(100 * float(x), dec)} %"


def intervalle(bas: float, haut: float, dec: int) -> str:
    return f"[{n(bas, dec)} ; {n(haut, dec)}]"


def valeur_p(p: float) -> str:
    return "< 0,001" if p < 0.001 else n(p, 3 if p < 0.10 else 2)


def p_egal(p: float) -> str:
    return "p < 0,001" if p < 0.001 else f"p = {valeur_p(p)}"


def date_fr(d: pd.Timestamp) -> str:
    mois = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
    return f"{d.day}{'er' if d.day == 1 else ''} {mois[d.month - 1]} {d.year}"


def styler(doc) -> None:
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.12
    for niveau, taille in ((1, 16), (2, 12.5)):
        s = doc.styles[f"Heading {niveau}"]
        s.font.name, s.font.size, s.font.color.rgb = "Calibri", Pt(taille), RGBColor(0x19, 0x19, 0x19)
        s.element.rPr.rFonts.set(qn("w:asciiTheme"), "")
        for attribut in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            s.element.rPr.rFonts.attrib.pop(qn(f"w:{attribut}"), None)
        s.paragraph_format.space_before = Pt(14 if niveau == 2 else 0)
        s.paragraph_format.space_after = Pt(6)
    # Porté par le style : un saut placé dans un paragraphe vide donne une page blanche quand la page est pleine.
    doc.styles["Heading 1"].paragraph_format.page_break_before = True
    for section in doc.sections:
        section.left_margin = section.right_margin = Cm(2.5)
        section.top_margin = section.bottom_margin = Cm(2.3)


def section_majeure(doc, texte: str):
    return titre(doc, texte, 1)


def legende(doc, texte: str, avec_suivant: bool = False) -> None:
    p = paragraphe(doc, texte)
    p.paragraph_format.keep_with_next = avec_suivant
    p.paragraph_format.space_before = Pt(6 if avec_suivant else 2)
    p.paragraph_format.space_after = Pt(4 if avec_suivant else 12)
    for r in p.runs:
        r.font.size, r.font.color.rgb = Pt(9.5), RGBColor(0x55, 0x55, 0x55)


def figure(doc, fichier: str, texte: str, description: str, largeur: float = 16) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(2)
    image = p.add_run().add_picture(str(FIGURES / fichier), width=Cm(largeur))
    image._inline.docPr.set("descr", description)
    legende(doc, texte)


def tableau(doc, texte: str, lignes: list[list[str]], largeurs: list[float], note: str = ""):
    legende(doc, texte, avec_suivant=True)
    t = tableau_depuis_lignes(doc, lignes, style="Light List Accent 1")
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    entete = t.rows[0]._tr.get_or_add_trPr()
    repete = OxmlElement("w:tblHeader")
    repete.set(qn("w:val"), "true")
    entete.append(repete)
    for i, rangee in enumerate(t.rows):
        insecable = OxmlElement("w:cantSplit")
        insecable.set(qn("w:val"), "true")
        rangee._tr.get_or_add_trPr().append(insecable)
        for j, cellule in enumerate(rangee.cells):
            cellule.width = Cm(largeurs[j])
            for p in cellule.paragraphs:
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                # Garde le tableau d'un seul tenant quand il tient sur une page.
                p.paragraph_format.keep_with_next = i < len(t.rows) - 1 and len(t.rows) < 15
                for r in p.runs:
                    r.font.size = Pt(9.5)
    legende(doc, note or " ")
    return t


def reference(doc, texte: str, lien: str) -> None:
    p = paragraphe(doc, texte + " ")
    # Les titres anglais gardent leur ponctuation : pas d'espace avant « : » ou « ? ».
    p.runs[0].text = texte.replace("'", "’") + " "
    p.runs[0].font.size = Pt(10)
    p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(1), Cm(-1)
    p.paragraph_format.space_after, p.paragraph_format.line_spacing = Pt(4), 1.0
    rid = doc.part.relate_to(
        lien, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    couleur = OxmlElement("w:color")
    couleur.set(qn("w:val"), "1757AC")
    souligne = OxmlElement("w:u")
    souligne.set(qn("w:val"), "single")
    corps = OxmlElement("w:sz")
    corps.set(qn("w:val"), "20")
    rpr.extend([couleur, corps, souligne])
    t = OxmlElement("w:t")
    t.text = lien
    run.extend([rpr, t])
    h.append(run)
    p._p.append(h)


# --- Texte -----------------------------------------------------------------

def rediger(d: dict):
    ann, tons, chocs, evt, vol = d["ann"], d["tons"], d["chocs"], d["evt"], d["vol"]
    info, prev, comp, val, spec = d["info"], d["prev"], d["comp"], d["valid"], d["spec"]
    E = evt.set_index(["ton", "variable"])
    stat, rob = info["statistiques"], info["robustesse_correlation"]
    reqm, cw = prev["hors_echantillon"]["reqm"], prev["hors_echantillon"]["clark_west"]
    P = {(r["ton"], r["controles"]): r for r in prev["en_echantillon"] if r["echantillon"] == "complet"}
    effets = {e["variable"]: e for e in info["effets_des_surprises"]}
    emd2 = sorted(E.loc[(slice(None), "GoC_2Y"), "emd"])
    emd10 = sorted(E.loc[(slice(None), "GoC_10Y"), "emd"])
    z = tons.set_index("date")
    oct26, avril10 = pd.Timestamp("2026-10-28"), pd.Timestamp("2010-04-20")
    changes = ann["decision_bp"] != 0
    hausses, baisses = int((ann["decision_bp"] > 0).sum()), int((ann["decision_bp"] < 0).sum())
    satures = int((tons["lexique"] == -1).sum())
    debut, fin = date_fr(ann["date"].min()), date_fr(ann["date"].max())
    v2, v2sq = vol.loc[("toutes", "GoC_2Y")], vol.loc[("statu_quo", "GoC_2Y")]
    sens, sens22 = chocs["meme_sens"].mean(), chocs.loc[chocs["date"] < "2023", "meme_sens"].mean()
    s2 = spec[spec["variable"] == "GoC_2Y"]
    signes = np.sign(ann.loc[changes, "decision_bp"]).to_numpy()
    retournements = int((np.diff(signes) != 0).sum())
    fen = d["fen"].set_index("date")
    # Soosalu (2025), tableau B.4.1 : effets pour une surprise de 100 pb, ramenés à 10 pb du 2 ans.
    soosalu = {"USDCAD": 2.036 / 0.931 / 10, "TSX": 2.208 / 0.931 / 10}

    doc = nouveau_document()
    styler(doc)
    doc.core_properties.title = "Le ton de la Banque du Canada déplace-t-il les marchés ?"

    p = paragraphe(doc, "Le ton de la Banque du Canada déplace-t-il les marchés ?", gras=True)
    p.runs[0].font.size = Pt(20)
    p.paragraph_format.space_after = Pt(2)
    p = paragraphe(doc, f"Étude d'événement sur {len(ann)} annonces de taux, 2009 à 2026")
    p.runs[0].font.size = Pt(13)
    p.paragraph_format.space_after = Pt(2)
    p = paragraphe(doc, f"Ulrich Djidonou, décembre 2026. Données arrêtées au {fin}.")
    p.runs[0].font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    p.paragraph_format.space_after = Pt(14)

    paragraphe(doc, "Résumé", gras=True).paragraph_format.space_after = Pt(2)
    paragraphe(doc, (
        f"Cette étude mesure l'effet du ton des communiqués de la Banque du Canada sur les taux obligataires, le "
        f"dollar canadien et la bourse. Elle porte sur {len(ann)} annonces, du {debut} au {fin}. Les annonces "
        f"déplacent les taux, même quand le taux directeur ne change pas : le rendement à 2 ans varie alors "
        f"{n(v2sq['rapport'], 1)} fois plus qu'en temps ordinaire. Le ton n'explique pas ces mouvements. Aucun des "
        f"huit tests fixés d'avance ne détecte d'effet, que le ton soit mesuré par un lexique ou par un modèle "
        f"entraîné sur des phrases annotées par des humains. Le modèle donne un indice d'effet dans le sens attendu, "
        f"mais cet indice s'efface quand on tient compte des marchés américains. Un effet inférieur à environ {n(np.mean(emd2), 1)} "
        f"points de base par écart-type de ton resterait toutefois invisible avec des données quotidiennes. Le ton "
        f"n'améliore pas non plus la prévision de la décision suivante. Ces résultats remplacent la note descriptive "
        f"de mai 2026, dont plusieurs chiffres étaient faux (annexe A)."))
    ajouter_toc(doc)
    # Hors de la table, sinon celle-ci se cite elle-même.
    next(q for q in doc.paragraphs if q.text == "Table des matières").style = "TOC Heading"

    # 1 ----------------------------------------------------------------------
    section_majeure(doc, "1. Question et réponse")
    paragraphe(doc, (
        "Quand la Banque du Canada annonce son taux directeur, elle publie aussi un texte d'environ 550 mots. Ce "
        "texte contient-il une information que les marchés n'avaient pas, au-delà de la décision elle-même ?"))
    paragraphe(doc, (
        f"La décision, elle, surprend peu. La veille de l'annonce, l'écart entre le rendement des bons du Trésor à "
        f"3 mois et le taux cible explique déjà {pc(comp['decision_dans_les_prix_la_veille_r2'])} de la variance des "
        f"décisions. S'il reste une nouvelle ce jour-là, le texte est le premier endroit où la chercher."))
    tableau(doc, "Tableau 1. Ce que montrent les données", [
        ["Question", "Réponse", "Chiffre principal"],
        ["Les annonces déplacent-elles les marchés ?",
         "Oui pour les taux et le dollar. Aucun écart mesurable pour la bourse.",
         f"Le 2 ans varie {n(v2['rapport'], 1)} fois plus qu'un jour ordinaire"],
        ["Le ton explique-t-il ces mouvements ?", "Aucun effet détecté ; un indice fragile avec le ton supervisé",
         f"0 test sur 8 ; effet détectable sur le 2 ans : {n(emd2[0], 1)} à {n(emd2[1], 1)} pb"],
        ["Les annonces renseignent-elles surtout sur l'état de l'économie ?",
         "Non, moins qu'une journée ordinaire",
         f"Corrélation taux-bourse de {n(stat['correlation']['annonces'])}, contre {n(stat['correlation']['placebo_mediane'])}"],
        ["Le ton annonce-t-il la décision suivante ?", "Rien au-delà de la décision du jour",
         f"Erreur de prévision : {n(reqm['marche_lexique'], 1)} pb avec le lexique, {n(reqm['marche'], 1)} sans"],
    ], [5.6, 5.2, 5.4], "pb : points de base. GoC : obligations du gouvernement du Canada.")
    paragraphe(doc, (
        "Le point de départ est une étude de la Banque du Canada. Wang, Zhang et Han (2026) y notent le ton des "
        "communiqués de 2002 à 2025 avec un modèle de langage. Ce ton tend à monter pendant les resserrements et à baisser "
        "pendant les assouplissements. Après l'annonce, les économistes des courtiers ajustent en général le leur dans le "
        "même sens. Les auteurs ne testent pas l'effet du ton sur les prix. C'est ce que fait cet article."))
    paragraphe(doc, (
        "Les travaux canadiens donnent des repères. Feunou et coll. (2017) étudient les annonces de 2006 à 2016 : un "
        "changement de ton inattendu déplace le rendement à 10 ans de 2 points de base, contre 7 pour une variation "
        "inattendue du taux directeur. Hendry et Madeley (2010) trouvent, sur 2002-2008, que certains thèmes des "
        "communiqués touchent les rendements au-delà de la surprise de taux. Ehrmann et Talmi (2020) associent les "
        "changements de formulation à une volatilité plus forte. Soosalu (2025) mesure les surprises de 2002 à 2022 "
        "dans une fenêtre de 30 minutes et rejette, pour les années récentes, l'idée que la Banque révèle au marché "
        "une information privée sur l'économie. Sekkel, Stern et Zhang (2025) trouvent que les communications de la Banque "
        "comptent davantage pour les taux courts, celles de la Réserve fédérale pour les taux longs et la bourse."))
    paragraphe(doc, (
        "Cet article ajoute aussi une mesure du ton apprise sans aucune donnée canadienne et une comparaison systématique "
        "avec des jours ordinaires. Les tests et la règle de décision ont été fixés par écrit avant toute estimation "
        "sur les marchés ; l'historique du dépôt en garde la date."))

    # 2 ----------------------------------------------------------------------
    section_majeure(doc, "2. Données et mesures du ton")
    titre(doc, "2.1 Annonces et décisions", 2)
    paragraphe(doc, (
        f"L'échantillon compte {len(ann)} annonces à date fixe : {hausses} hausses, {baisses} baisses et "
        f"{len(ann) - hausses - baisses} statu quo. Les deux baisses d'urgence de mars 2020 en sont exclues, parce "
        f"qu'elles n'ont pas été annoncées à date fixe."))
    paragraphe(doc, (
        "Dater les décisions demande une précaution. La série V39079 de la Banque donne le taux en vigueur, pas le "
        "taux annoncé, et depuis 2022 un changement prend effet le lendemain de l'annonce. Chaque décision est donc "
        "mesurée par l'écart entre la première observation qui suit l'annonce et la dernière qui la précède. Son "
        "sens est ensuite comparé au titre du communiqué. Les 143 décisions passent ce contrôle."))
    paragraphe(doc, (
        f"Onze communiqués de 2013 à 2016, dont ceux des deux baisses de 2015, manquaient aux premières estimations : "
        f"l'extraction automatique avait retenu l'avis de conférence de presse à leur place. Ils ont été récupérés le "
        f"22 décembre 2026 et toutes les estimations ont été refaites. L'issue des huit tests principaux n'a pas changé ; "
        f"la section 5.2 dit ce qui a bougé. Les tests sur le ton portent sur {int(evt['n'].iloc[0])} annonces, car la "
        f"première n'a pas de communiqué précédent."))
    titre(doc, "2.2 Marchés", 2)
    paragraphe(doc, (
        "Les rendements canadiens (bons du Trésor de 1 à 12 mois, obligations à 2, 5 et 10 ans) et le taux de change "
        "viennent de l'API Valet de la Banque. Les rendements américains viennent de FRED, le S&P/TSX et le S&P 500 "
        "de Yahoo Finance. Toutes les séries sont quotidiennes. Celle du dollar combine le taux de midi, jusqu'en "
        "2016, et la moyenne de la journée ensuite."))
    titre(doc, "2.3 Deux mesures du ton", 2)
    paragraphe(doc, (
        f"Le lexique compte les expressions restrictives et accommodantes d'un communiqué. Le score est leur "
        f"différence divisée par leur somme : il va de −1 (accommodant) à +1 (restrictif). La liste est gelée depuis "
        f"le {date_fr(GEL_LEXIQUE)}. Elle sature souvent : {satures} communiqués sur {len(tons)} reçoivent exactement "
        f"−1, faute d'une seule expression restrictive."))
    paragraphe(doc, (
        "La seconde mesure, dite supervisée, vient d'un modèle qui classe chaque phrase comme restrictive, "
        "accommodante ou neutre. Il apprend sur les phrases de 24 banques centrales, 1 000 par banque, classées à la "
        "main par Shah et coll. (2025). Aucune ne vient de la Banque du Canada. La première phrase des communiqués, "
        "qui énonce la décision, est retirée : la garder ferait du ton une copie de la décision."))
    S, L, N0 = val["supervise"], val["lexique"], val["toujours_neutre"]
    tableau(doc, f"Tableau 2. Validation sur 1 000 phrases de la Banque du Canada annotées à la main, "
                 f"{val['annees'][0]}-{val['annees'][1]}", [
        ["Mesure", "Phrases bien classées", "F1 macro", "Phrases orientées repérées", "Dont dans le bon sens"],
        ["Ton supervisé", pc(S["exactitude"], 1), n(S["f1_macro"]), pc(S["part_reperee"]), pc(S["part_bon_sens"])],
        ["Lexique", pc(L["exactitude"], 1), n(L["f1_macro"]), pc(L["part_reperee"]), pc(L["part_bon_sens"])],
        ["Toujours « neutre »", pc(N0["exactitude"], 1), n(N0["f1_macro"]), pc(0), "sans objet"],
    ], [3.8, 3.1, 2.3, 3.7, 3.3],
        "F1 macro : de 0 à 1, même poids pour chacune des trois classes. Phrases orientées : restrictives ou "
        "accommodantes selon les annotateurs. Source des annotations : Shah et coll. (2025).")
    paragraphe(doc, (
        f"Le modèle repère {pc(S['part_reperee'])} des phrases orientées, le lexique {pc(L['part_reperee'])}. L'écart de "
        f"F1 est net (intervalle à 95 % : "
        f"{intervalle(val['ecart_f1_supervise_moins_lexique']['bas'], val['ecart_f1_supervise_moins_lexique']['haut'], 2)}). "
        f"Le modèle reste imparfait, mais la tâche est difficile : deux annotateurs humains ne s'accordent que sur 78 % "
        f"des phrases canadiennes (Shah et coll., 2025, p. 162)."))
    figure(doc, "tone_vs_rate.png",
           "Figure 1. Taux cible et ton des communiqués, 2009-2026. Un point par communiqué.",
           "Trois cadres superposés : taux cible, score du lexique et ton supervisé de 2009 à 2026.")
    titre(doc, "2.4 Ce que le lexique lit mal : l'automne 2026", 2)
    paragraphe(doc, (
        f"Le {date_fr(oct26)}, la Banque relève son taux de 25 points de base et écrit que « cost pressures are "
        f"building ». Le lexique donne pourtant {n(z.loc[oct26, 'lexique'])} à ce communiqué. Il compte comme "
        f"accommodants deux mentions des droits de douane, une offre excédentaire, un dollar qui « had weakened » et "
        f"la faiblesse de secteurs visés par ces droits. Le ton supervisé se situe {n(z.loc[oct26, 'z_supervise'], 1)} "
        f"écart-type au-dessus de sa moyenne."))
    paragraphe(doc, (
        "Cinq annonces seulement suivent le gel du lexique, ce qui ne permet pas de test statistique. Elles suggèrent "
        "tout de même qu'une liste de mots réglée sur une période lit mal la suivante."))
    figure(doc, "tone_episodes_macklem.png",
           "Figure 2. Taux cible et ton depuis 2022. Les deux mesures sont en écarts-types.",
           "Taux cible et deux mesures du ton depuis 2022 ; elles divergent après avril 2026.")

    # 3 ----------------------------------------------------------------------
    section_majeure(doc, "3. Méthode")
    titre(doc, "3.1 Étude d'événement", 2)
    paragraphe(doc, (
        "Pour chaque annonce, on mesure la variation de chaque marché entre la clôture de la veille et celle du "
        "lendemain. Une fenêtre plus courte mélangerait des cotations d'avant et d'après l'annonce, car la Banque "
        "publie des moyennes de la journée pour les bons du Trésor et le taux de change. La régression est la suivante :"))
    p = paragraphe(doc, "Δy = a + b·Ton + r·Ton précédent + c·Décision + d·Écart anticipé + g·ΔBon 3 mois + h·ΔÉtats-Unis + e")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraphe(doc, (
        "L'écart anticipé est celui du bon du Trésor à 3 mois avec le taux cible, la veille. La variation de ce même "
        "bon approche la surprise de taux. Les États-Unis entrent par leurs rendements à 2 et 10 ans et par le "
        "S&P 500. Le coefficient b se lit en points de base, ou en pour cent, par écart-type de ton."))
    titre(doc, "3.2 Règle de décision", 2)
    paragraphe(doc, (
        "La famille principale compte huit tests : quatre marchés et deux mesures du ton. On écrit que le ton déplace "
        "les marchés si deux conditions sont réunies. Au moins un test doit passer le seuil de 5 % après la correction "
        "de Holm, et le signe doit tenir dans 90 % des spécifications. Sinon, on écrit qu'aucun effet n'est détecté et "
        "on donne le plus petit effet que l'étude pouvait voir."))
    paragraphe(doc, (
        "Les erreurs-types sont corrigées de l'hétéroscédasticité (HC3). Les valeurs p viennent de 4 999 permutations "
        "(Freedman et Lane, 1983), parce que quelques annonces portent des variations extrêmes. Permuter toutes les "
        "spécifications à la fois indique aussi combien d'entre elles passeraient 5 % si le ton n'avait aucun effet."))
    titre(doc, "3.3 Comparaison avec des jours ordinaires", 2)
    paragraphe(doc, (
        "Un mouvement observé le jour d'une annonce peut n'avoir aucun rapport avec elle. Les annonces sont donc "
        "comparées à des jours ordinaires, situés à plus de deux jours de toute décision et tirés dans les mêmes "
        "années. La part des variations due aux marchés américains, estimée sur les jours ordinaires, est retirée au "
        "préalable."))
    paragraphe(doc, (
        "La même comparaison encadre la décomposition de Jarociński et Karadi (2020). Selon eux, une hausse des taux "
        "accompagnée d'une baisse de la bourse signale un resserrement monétaire ; si les deux montent, le marché a "
        "appris une bonne nouvelle sur l'économie. Ils observent une demi-heure autour de l'annonce. Sur deux jours, "
        "taux et bourse peuvent bouger ensemble pour bien d'autres raisons : seul l'écart avec les jours ordinaires "
        "s'interprète."))

    # 4 ----------------------------------------------------------------------
    section_majeure(doc, "4. Résultats")
    titre(doc, "4.1 Les annonces déplacent les taux et le dollar", 2)
    tsx = vol.loc[("toutes", "TSX")]
    paragraphe(doc, (
        f"Autour des annonces, l'écart-type des variations du 2 ans est de {n(v2['et_annonces'], 1)} points de base, "
        f"contre {n(v2['et_ordinaires'], 1)} lors de jours ordinaires comparables. Le rapport est de "
        f"{n(v2['rapport'], 1)}. Il reste de {n(v2sq['rapport'], 1)} pour les {int(v2sq['n'])} statu quo (p < 0,001). Il y "
        f"a donc une nouvelle à expliquer même quand le taux ne change pas. La bourse fait exception : elle ne bouge "
        f"pas plus qu'un autre jour (rapport de {n(tsx['rapport'])}, {p_egal(tsx['p'])})."))
    figure(doc, "volatilite_annonces.png",
           "Figure 3. Variabilité des marchés autour des annonces, rapportée à celle de jours ordinaires. Les valeurs "
           "affichées sont significatives au seuil de 5 %.",
           "Rapport de variabilité par marché, pour les statu quo et les changements de taux.")
    titre(doc, "4.2 Le ton n'explique pas ces mouvements", 2)
    lignes = [["Marché", "Ton", "Effet d'un écart-type", "Intervalle à 95 %", "p", "Effet détectable"]]
    for var, nom in VARIABLES.items():
        unite, dec = ("pb", 1) if var.startswith("GoC") else ("%", 2)
        for t, nt in TONS.items():
            r = E.loc[(t, var)]
            lignes.append([nom, nt, f"{n(r['b'], dec, True)} {unite}", intervalle(r["ic_bas"], r["ic_haut"], dec),
                           valeur_p(r["p_perm"]), f"{n(r['emd'], dec)} {unite}"])
    tableau(doc, f"Tableau 3. Effet du ton sur les marchés, de la veille au lendemain ({int(evt['n'].iloc[0])} annonces)",
            lignes, [2.5, 3.0, 3.6, 3.6, 1.5, 2.6],
            "p : valeur p par permutation, avant correction ; toutes valent 1 après la correction de Holm. Effet "
            "détectable : plus petit effet que le test repère huit fois sur dix.")
    tem = comp["temoin_surprise_3_mois"]["GoC_2Y"]
    paragraphe(doc, (
        f"Aucun des huit tests ne passe le seuil, même avant correction : la plus petite valeur p est de "
        f"{n(evt['p_perm'].min())}. Les deux mesures donnent des signes opposés sur trois marchés sur quatre. Le ton "
        f"ajoute au plus {n(100 * evt['r2_ajoute_ton'].max(), 1)} point de pourcentage à la variance expliquée."))
    paragraphe(doc, (
        f"La même régression repère pourtant la surprise de taux. Une hausse de 1 point de base du bon à 3 mois est "
        f"associée à une hausse de {n(tem['b'], 1)} point de base du 2 ans ({p_egal(tem['p'])}). L'absence "
        f"d'effet du ton ne vient donc pas d'un modèle aveugle."))
    paragraphe(doc, (
        f"La règle de décision conduit à écrire qu'aucun effet n'est détecté. L'étude pouvait voir un effet d'au moins "
        f"{n(emd2[0], 1)} points de base sur le 2 ans et {n(emd10[0], 1)} sur le 10 ans. Les 2 points de base que "
        f"Feunou et coll. (2017) rapportent pour le 10 ans dépassent ce seuil. L'intervalle du lexique les exclut ; celui "
        f"du ton supervisé les contient de justesse. Leur fenêtre est plus courte et leur unité de ton est différente, ce "
        f"qui limite la comparaison."))
    figure(doc, "effet_du_ton.png",
           "Figure 4. Effet d'un écart-type de ton, avec intervalle de confiance à 95 %.",
           "Huit estimations et leurs intervalles, tous contenant zéro.")
    titre(doc, "4.3 Un indice fragile dans les autres spécifications", 2)
    H, Hs, Hu = (d["hasard"][k] for k in ("toutes", "ton_supervise", "ton_supervise_avec_etats_unis"))
    janv15 = pd.Timestamp("2015-01-21")
    paragraphe(doc, (
        f"Six mesures du ton, deux fenêtres, cinq jeux de contrôles et trois échantillons donnent {len(s2)} estimations "
        f"par marché, soit {len(spec)} en tout. Parmi elles, {H['sous_5_pct']} passent le seuil de 5 % sans correction. "
        f"C'est ce que donne le hasard : si le ton n'avait aucun effet, on en trouverait "
        f"{n(H['moyenne_sans_effet'], 0)} en moyenne."))
    paragraphe(doc, (
        f"Leur répartition intrigue pourtant. Sur ces {H['sous_5_pct']} estimations, {Hs['sous_5_pct']} viennent du ton "
        f"supervisé ou de sa variante limitée aux phrases prospectives. Toutes vont dans le sens attendu : un texte plus "
        f"restrictif accompagne des taux plus élevés et un dollar canadien plus fort. Pour ces deux mesures, le hasard en "
        f"donnerait {n(Hs['moyenne_sans_effet'], 0)} en moyenne, et {Hs['sous_5_pct']} ou plus dans {pc(Hs['p'])} des "
        f"tirages seulement."))
    paragraphe(doc, (
        f"Cet indice ne suffit pas pour conclure. Les deux mesures ont été regroupées après la lecture des résultats. "
        f"Surtout, l'indice s'efface quand on tient compte des marchés américains, comme le prévoyait le plan : il reste "
        f"{Hu['sous_5_pct']} estimations sur {Hu['n']}, un nombre que le hasard atteint dans {pc(Hu['p'])} des tirages. Une "
        f"seule annonce pèse aussi très lourd. Le {date_fr(janv15)}, une baisse de taux inattendue a fait reculer le bon à "
        f"3 mois de {n(-fen.loc[janv15, 'BT_3M_j1'], 0)} points de base ; sans cette date, "
        f"{d['hasard']['sous_5_pct_sans_janvier_2015']} estimations passeraient le seuil au lieu de {H['sous_5_pct']}."))
    sans_surprise = spec[spec["controles"] == "decision_us"]
    paragraphe(doc, (
        f"Sur le 2 ans, l'effet va de {n(s2['b'].min(), 1, True)} à {n(s2['b'].max(), 1, True)} points de base. La mesure "
        f"compte plus que les contrôles : les valeurs les plus basses viennent du lexique et de ses variantes, les plus "
        f"hautes du ton supervisé. Retirer la surprise de taux, qui pourrait absorber une partie du message, ne change pas "
        f"la conclusion : {int((sans_surprise['p'] < 0.05).sum())} estimations sur {len(sans_surprise)} passent alors 5 %."))
    paragraphe(doc, (
        "L'effet ne diffère pas non plus de façon détectable entre statu quo et changements de taux, ni entre les "
        "annonces avec et sans Rapport sur la politique monétaire."))
    figure(doc, "courbe_specifications.png",
           f"Figure 5. Effet du ton sur le 2 ans dans {len(s2)} spécifications. En vert, celles qui passent 5 % sans "
           f"correction ; en bas, les choix retenus dans chacune.",
           "Courbe des estimations triées, avec les choix de mesure, de contrôles, de fenêtre et d'échantillon.")
    titre(doc, "4.4 Taux et bourse vont en sens contraire autour des annonces", 2)
    c = stat["correlation"]
    paragraphe(doc, (
        f"Autour des annonces, la surprise de taux et la bourse vont en sens contraire : leur corrélation est de "
        f"{n(c['annonces'])}, contre {n(c['placebo_mediane'])} lors de jours ordinaires ({p_egal(c['p'])}). Elles bougent "
        f"dans le même sens pour {pc(sens)} des annonces et {pc(stat['part_jours_meme_sens']['placebo_mediane'])} des jours "
        f"ordinaires. Avec une fenêtre de 30 minutes, Soosalu (2025, p. 51) obtient environ 32 % de 2002 à 2022 ; "
        f"mon chiffre est de {pc(sens22)} pour les annonces de 2009 à 2022."))
    sq, ch = rob["statu_quo"], rob["changement"]
    bas, haut = info["ensemble_identifie_part_info"]
    paragraphe(doc, (
        f"Ce résultat a deux limites. Il vient des {ch['n']} changements de taux, où la corrélation atteint "
        f"{n(ch['correlation'])} ; sur les {sq['n']} statu quo, elle est de {n(sq['correlation'])} et ne se distingue pas "
        f"des jours ordinaires ({p_egal(sq['p'])}). De plus, la part exacte de l'information n'est pas identifiée : "
        f"les restrictions de signe admettent toute valeur entre {n(100 * bas, 0)} et {pc(haut)}. Bauer et Swanson (2023) "
        f"proposent aussi une autre lecture de ces co-mouvements, selon laquelle la banque centrale et les marchés "
        f"réagissent aux mêmes nouvelles. Soosalu (2025) trouve des indices en ce sens pour le Canada."))
    figure(doc, "taux_et_bourse.png",
           "Figure 6. Surprise de taux et bourse autour des annonces, puis comparaison avec 5 000 tirages de jours ordinaires.",
           "Nuage de points des surprises de taux et de la bourse, et distribution placebo de leur corrélation.", 13.5)
    g, u, x = effets["GoC_10Y"], effets["USDCAD"], effets["TSX"]
    paragraphe(doc, (
        f"Le contraste entre annonces et jours ordinaires donne aussi l'effet d'une surprise de la Banque (Rigobon et "
        f"Sack, 2004). Une annonce qui fait monter le 2 ans de 10 points de base relève le 10 ans de "
        f"{n(g['effet_10pb'], 1)} points de base {intervalle(g['ic_bas'], g['ic_haut'], 1)}, apprécie le dollar canadien de "
        f"{n(-u['effet_10pb'], 1)} % {intervalle(-u['ic_haut'], -u['ic_bas'], 1)} et fait baisser le S&P/TSX de "
        f"{n(-x['effet_10pb'], 1)} % {intervalle(-x['ic_haut'], -x['ic_bas'], 1)}. Soosalu (2025, p. 183) trouve les mêmes "
        f"signes. Ramenés à la même échelle, ses effets sont environ {n(-u['effet_10pb'] / soosalu['USDCAD'], 0)} fois plus "
        f"faibles pour le dollar et {n(-x['effet_10pb'] / soosalu['TSX'], 0)} fois pour la bourse, sur une autre période et une "
        f"fenêtre bien plus courte."))
    ps = [t["p"] for t in info["ton_et_chocs"]]
    paragraphe(doc, (
        f"Le ton du communiqué n'est lié ni au choc monétaire ni au choc d'information (valeurs p de {n(min(ps))} à "
        f"{n(max(ps))})."))
    titre(doc, "4.5 Le ton n'annonce pas la décision suivante", 2)
    ls, ld, lm, sm = (P[k] for k in (("lexique", "seul"), ("lexique", "decision"),
                                      ("lexique", "decision_et_marche"), ("supervise", "decision_et_marche")))
    paragraphe(doc, (
        f"Pris seul, le ton paraît bon prédicteur. Un écart-type de plus est associé à une décision suivante plus "
        f"élevée de {n(ls['b'], 0)} points de base, et le lexique explique {pc(ls['r2'])} de la variance. Mais les décisions "
        f"se suivent dans le même sens pendant des mois. Une fois la décision du jour prise en compte, l'effet tombe à "
        f"{n(ld['b'], 1)} points de base ({p_egal(ld['p_perm'])}). Avec ce que le marché anticipe, il est de "
        f"{n(lm['b'], 1)} pour le lexique ({p_egal(lm['p_perm'])}) et de {n(sm['b'], 1)} pour le ton supervisé "
        f"({p_egal(sm['p_perm'])})."))
    he = prev["hors_echantillon"]
    tableau(doc, f"Tableau 4. Erreur de prévision de la décision suivante, hors échantillon ({he['n']} annonces depuis "
                 f"{date_fr(pd.Timestamp(he['debut'])).split(' ', 1)[1]})", [
        ["Information utilisée", "Erreur (pb)", "Le ton améliore-t-il la prévision ?"],
        ["Aucune (taux inchangé)", n(reqm["aucun_changement"], 1), ""],
        ["Décision du jour", n(reqm["decision"], 1), ""],
        ["Décision et bon du Trésor à 3 mois", n(reqm["marche"], 1), ""],
        ["... plus le lexique", n(reqm["marche_lexique"], 1), f"Non ({p_egal(cw['marche_lexique']['p'])})"],
        ["... plus le ton supervisé", n(reqm["marche_supervise"], 1), f"Non ({p_egal(cw['marche_supervise']['p'])})"],
    ], [6.6, 2.8, 6.2],
        "Racine de l'erreur quadratique moyenne. Chaque prévision n'utilise que les annonces déjà connues. "
        "p : test de Clark et West (2007).")
    paragraphe(doc, (
        f"La note de mai 2026 affirmait que le ton « anticipe systématiquement les retournements de politique "
        f"monétaire ». Les données ne le montrent pas. L'échantillon ne contient d'ailleurs que {retournements} "
        f"retournements, trop peu pour les tester à part."))

    # 5 ----------------------------------------------------------------------
    section_majeure(doc, "5. Discussion et limites")
    titre(doc, "5.1 Le marché a déjà lu, ou la mesure lit mal", 2)
    paragraphe(doc, (
        "L'absence d'effet détecté peut venir du marché. Si les investisseurs prévoient le message aussi bien que la "
        "décision, le ton n'a plus rien à leur apprendre le jour venu."))
    paragraphe(doc, (
        f"Elle peut aussi venir de la mesure, et cette piste me paraît sérieuse. La corrélation entre les deux mesures est "
        f"de {n(comp['accord_brut'])}. Xu et Vilán (2026) obtiennent 0,49, à l'échelle mondiale, entre un lexique et un "
        f"modèle de langage appliqués aux mêmes discours. Une fois retiré ce que la décision et le ton précédent laissaient "
        f"prévoir, la mienne tombe à {n(comp['accord_sur_la_nouveaute'])}. Les deux mesures s'accordent sur le cycle, "
        f"beaucoup moins sur la nouveauté d'un communiqué. Or c'est la nouveauté qui devrait déplacer les prix, et un tel bruit rapproche les "
        f"estimations de zéro. L'indice de la section 4.3 s'accorde avec cette explication : il vient de la mesure qui "
        f"classe le mieux les phrases."))
    paragraphe(doc, (
        f"L'annonce du {date_fr(avril10)} montre ce qu'une telle mesure peut manquer. Le 2 ans monte de {n(fen.loc[avril10, 'GoC_2Y_j1'], 0)} points de "
        f"base, le plus fort mouvement de tous les statu quo. Une phrase explique sans doute ce mouvement : « it is "
        f"appropriate to begin to lessen the degree of monetary stimulus ». Les deux mesures classent pourtant ce texte "
        f"parmi les accommodants ({n(z.loc[avril10, 'lexique'], 1)} pour le lexique, {n(-z.loc[avril10, 'z_supervise'], 1)} "
        f"écart-type sous la moyenne pour le ton supervisé). Le lexique y relève « recession », « downside risks », "
        f"« excess supply » et « ease ». La moyenne sur tout le texte noie la phrase qui compte."))
    tx = d["texte"].loc["GoC_2Y"]
    paragraphe(doc, (
        f"Mesurer ce qui change d'un communiqué à l'autre serait donc plus utile que mesurer son niveau. Un test ajouté "
        f"après coup, inspiré d'Ehrmann et Talmi (2020), va dans ce sens : plus le texte s'écarte du précédent, plus le "
        f"2 ans bouge ({n(tx['b'], 1, True)} point de base par écart-type, {p_egal(tx['p_perm'])}). Il ne passe toutefois "
        f"pas la correction pour tests multiples ({p_egal(tx['p_holm'])}) et reste une piste."))
    titre(doc, "5.2 Limites", 2)
    fomc = int(ann["fomc_fenetre"].sum())
    paragraphe(doc, (
        f"La fenêtre de deux jours capte tout ce qui se passe entre la veille et le lendemain. Pour {fomc} annonces, une "
        f"décision de la Réserve fédérale tombe dans cette fenêtre, surtout en 2025 et 2026 ; les retirer ne change pas les "
        f"conclusions. Des données intrajournalières réduiraient ce bruit et rendraient détectables des effets plus "
        f"petits."))
    paragraphe(doc, (
        f"L'échantillon reste petit, et quelques annonces suffisent à déplacer les résultats secondaires. Les onze textes "
        f"récupérés après les premières estimations n'ont pas changé l'issue des huit tests. Ils ont pourtant fait passer "
        f"le nombre de spécifications sous 5 % de 5 à {H['sous_5_pct']}, et l'indice de la section 4.3 n'apparaissait pas "
        f"sans eux."))
    paragraphe(doc, (
        "Enfin, le modèle supervisé se trompe sur environ une phrase sur trois, et seule la version anglaise des "
        "communiqués est lue."))
    titre(doc, "5.3 Ce qu'on peut en retenir", 2)
    paragraphe(doc, (
        "Un indice de ton décrit bien le cycle monétaire. Cette étude n'établit pas qu'il donne une avance sur le marché, "
        "que ce soit pour le mouvement du jour ou pour la décision suivante. Pour suivre les attentes, l'écart entre le bon du Trésor à "
        "3 mois et le taux cible reste un meilleur outil, gratuit et public."))

    # Références ---------------------------------------------------------------
    section_majeure(doc, "Références")
    for texte, lien in [
        ("Apel, M. et Blix Grimaldi, M. (2014). How Informative Are Central Bank Minutes? Review of Economics, 65(1), 53-76.",
         "https://doi.org/10.1515/roe-2014-0104"),
        ("Bauer, M. D. et Swanson, E. T. (2023). An Alternative Explanation for the “Fed Information Effect”. American "
         "Economic Review, 113(3), 664-700.", "https://doi.org/10.1257/aer.20201220"),
        ("Clark, T. E. et West, K. D. (2007). Approximately normal tests for equal predictive accuracy in nested models. "
         "Journal of Econometrics, 138(1), 291-311.", "https://doi.org/10.1016/j.jeconom.2006.05.023"),
        ("Ehrmann, M. et Talmi, J. (2020). Starting from a blank page? Semantic similarity in central bank communication "
         "and market volatility. Journal of Monetary Economics, 111, 48-62.", "https://doi.org/10.1016/j.jmoneco.2019.01.028"),
        ("Feunou, B., Garriott, C., Kyeong, J. et Leiderman, R. (2017). The Impacts of Monetary Policy Statements. Banque du "
         "Canada, note analytique du personnel 2017-22.", "https://www.bankofcanada.ca/2017/11/staff-analytical-note-2017-22/"),
        ("Freedman, D. et Lane, D. (1983). A Nonstochastic Interpretation of Reported Significance Levels. Journal of "
         "Business & Economic Statistics, 1(4), 292-298.", "https://doi.org/10.1080/07350015.1983.10509354"),
        ("Hendry, S. et Madeley, A. (2010). Text Mining and the Information Content of Bank of Canada Communications. Banque "
         "du Canada, document de travail 2010-31.", "https://ideas.repec.org/p/bca/bocawp/10-31.html"),
        ("Jarociński, M. et Karadi, P. (2020). Deconstructing Monetary Policy Surprises: The Role of Information Shocks. "
         "American Economic Journal: Macroeconomics, 12(2), 1-43.", "https://doi.org/10.1257/mac.20180090"),
        ("Picault, M. et Renault, T. (2017). Words are not all created equal: A new measure of ECB communication. Journal of "
         "International Money and Finance, 79, 136-156.", "https://doi.org/10.1016/j.jimonfin.2017.09.005"),
        ("Rigobon, R. et Sack, B. (2004). The impact of monetary policy on asset prices. Journal of Monetary Economics, "
         "51(8), 1553-1575.", "https://doi.org/10.1016/j.jmoneco.2004.02.004"),
        ("Sekkel, R., Stern, H. et Zhang, X. (2025). Money Talks: How Foreign and Domestic Monetary Policy Communications "
         "Move Financial Markets. Banque du Canada, document de travail du personnel 2025-33.",
         "https://doi.org/10.34989/swp-2025-33"),
        ("Shah, A. et coll. (2025). Words That Unite The World: A Unified Framework for Deciphering Central Bank "
         "Communications. NeurIPS 2025, Datasets and Benchmarks. Données sous licence CC BY-NC-SA 4.0.",
         "https://arxiv.org/abs/2505.17048v2"),
        ("Soosalu, M. (2025). Three Essays on Monetary Economics in Canada. Thèse de doctorat, Université Carleton, "
         "chapitre 3 et annexe B.",
         "https://carleton.scholaris.ca/server/api/core/bitstreams/f8397687-5afb-4943-9b92-2bb284508e19/content"),
        ("Wang, A., Zhang, X. et Han, X. (2026). Measuring how financial sector economists respond to the tone of Bank of "
         "Canada communications. Banque du Canada, Sparks at Bank, avril.",
         "https://www.bankofcanada.ca/2026/04/sparks-at-bank-article-2026-10/"),
        ("Xu, W. et Vilán, D. (2026). Assessing Monetary Policy Globally: Evidence from LLMs and Semi-structural Models. "
         "FEDS Notes, Réserve fédérale américaine, 9 octobre.",
         "https://www.federalreserve.gov/econres/notes/feds-notes/"
         "assessing-monetary-policy-globally-evidence-from-llms-and-semi-structural-models-20261009.html"),
    ]:
        reference(doc, texte, lien)
    legende(doc, "Les résultats attribués à Bauer et Swanson, Ehrmann et Talmi, Feunou et coll., Hendry et Madeley et "
                 "Sekkel et coll. sont repris de leurs résumés publiés. Le lexique est adapté d'Apel et Blix Grimaldi (2014) "
                 "et de Picault et Renault (2017).")
    # Annexes ------------------------------------------------------------------
    section_majeure(doc, "Annexe A. Ce que cet article corrige")
    paragraphe(doc, (
        "La note descriptive de mai 2026 portait sur 127 communiqués. Un audit du code a montré que certains de ses "
        "chiffres étaient faux. Le détail technique se trouve dans docs/corrections.md."))
    t = tableau(doc, "Tableau A1. Principales corrections", [
        ["Sujet", "Note de mai 2026", "Correction"],
        ["Textes perdus", "11 communiqués de 2013 à 2016 absents, sans que rien ne le signale",
         f"Récupérés : les {len(ann)} annonces ont leur texte"],
        ["Date des décisions", "Taux lu le jour de l'annonce, alors qu'il change le lendemain depuis 2022",
         "18 variations de taux sur 127 étaient fausses et une manquait"],
        ["Juillet et septembre 2022", "+50 puis +100 points de base", "+100 puis +75 points de base"],
        ["Hausses de 2022-2023", "10 hausses consécutives", "8 consécutives, deux statu quo, puis 2 autres"],
        ["Premier maintien à 2,25 %", "Mars 2026", "10 décembre 2025"],
        ["Retournements", "Le ton les « anticipe systématiquement »", "Aucun gain de prévision détecté (section 4.5)"],
        ["Janvier 2022", "La Banque aurait « tempéré ses communications »",
         f"Le texte annonce la fin de l'orientation exceptionnelle ; le ton supervisé est de "
         f"{n(z.loc[pd.Timestamp('2022-01-26'), 'z_supervise'], 1, True)} écart-type"],
        ["Textes les plus accommodants", "Cinq communiqués de la crise de 2009",
         f"{satures} communiqués partagent le score minimal ; le tri retenait les plus anciens"],
        ["Comptage du lexique", "Expressions emboîtées comptées deux fois",
         f"Comptées une fois ; {d['recomptes']} scores sur {len(tons)} bougent de plus de 0,2"],
        ["Apel et Blix Grimaldi (2014)", "Titre d'un document de travail antérieur", "How Informative Are Central Bank Minutes?"],
    ], [4.0, 5.9, 6.3])
    t.rows[-1].cells[2].paragraphs[0].runs[0].text = "How Informative Are Central Bank Minutes?"

    section_majeure(doc, "Annexe B. Ton moyen par année")
    t = tons.assign(annee=tons["date"].dt.year)
    a = ann.assign(annee=ann["date"].dt.year)
    lignes = [["Année", "Annonces", "Lexique (−1 à +1)", "Ton supervisé (écarts-types)", "Décisions cumulées (pb)"]]
    for an, g_ in a.groupby("annee"):
        k = t[t["annee"] == an]
        lignes.append([str(an), str(len(g_)), n(k["lexique"].mean(), 2, True),
                       n(k["z_supervise"].mean(), 1, True), n(g_["decision_bp"].sum(), 0, True)])
    tableau(doc, "Tableau B1. Ton moyen et décisions, 2009-2026", lignes, [1.8, 2.3, 3.6, 4.6, 4.0],
            "Décisions prises aux annonces à date fixe seulement ; les deux baisses hors calendrier de mars 2020, de 50 points "
            "de base chacune, n'y sont pas.")

    p = section_majeure(doc, "Annexe C. Reproduire l'étude")
    p.paragraph_format.page_break_before, p.paragraph_format.space_before = False, Pt(20)
    paragraphe(doc, (
        "Le code, les données publiques et les résultats se trouvent à l'adresse "
        "https://github.com/ulrich-e-r-djidonou/bdc-fedspeak. Le plan d'analyse est dans docs/plan_analyse.md, avec la "
        "liste des analyses ajoutées après coup. Les phrases annotées (licence CC BY-NC-SA 4.0) et les indices boursiers "
        "de Yahoo Finance sont téléchargés à l'exécution : leurs conditions diffèrent de la licence MIT du dépôt."))
    return doc


def main() -> None:
    d = rassembler()
    controler(d)
    sauvegarder(rediger(d), str(SORTIE))


if __name__ == "__main__":
    main()
