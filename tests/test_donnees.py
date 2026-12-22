"""Datation des décisions, extraction du texte et comptage des termes.

Chaque test correspond à une erreur réellement trouvée dans la version de
mai 2026 (docs/corrections.md) ou à une propriété dont dépend l'analyse.
"""

import numpy as np
import pandas as pd
import pytest
from bs4 import BeautifulSoup

from commun import action_du_titre, nombre_fr, taux_autour, variation_fenetre


def serie(valeurs: dict) -> pd.Series:
    return pd.Series({pd.Timestamp(k): v for k, v in valeurs.items()}, dtype=float)


# --- Datation ---------------------------------------------------------------

def test_decision_effective_le_lendemain():
    # Juillet 2022 : hausse de 100 pb annoncée le 13, en vigueur le 14.
    cible = serie({"2022-07-12": 1.5, "2022-07-13": 1.5, "2022-07-14": 2.5})
    assert taux_autour(cible, pd.Timestamp("2022-07-13")) == (1.5, 2.5)


def test_decision_effective_le_jour_meme():
    # Régime d'avant : la hausse du 17 janvier 2018 vaut dès le 17.
    cible = serie({"2018-01-16": 1.0, "2018-01-17": 1.25, "2018-01-18": 1.25})
    assert taux_autour(cible, pd.Timestamp("2018-01-17")) == (1.0, 1.25)


def test_decision_du_jour_reste_inconnue():
    cible = serie({"2022-07-12": 1.5, "2022-07-13": 1.5})
    avant, apres = taux_autour(cible, pd.Timestamp("2022-07-13"))
    assert avant == 1.5 and np.isnan(apres)


def test_baisses_hors_calendrier_non_attribuees_au_statu_quo_suivant(script):
    # Mars 2020 : deux baisses hors calendrier, puis statu quo le 15 avril.
    m = script("02b_merge_rates")
    cible = serie({"2020-03-03": 1.75, "2020-03-04": 1.25, "2020-03-05": 1.25,
                   "2020-03-16": 0.75, "2020-03-27": 0.25, "2020-04-14": 0.25,
                   "2020-04-15": 0.25, "2020-04-16": 0.25})
    a = pd.DataFrame({"date": pd.to_datetime(["2020-03-04", "2020-04-15"])})
    assert m.dater_decisions(a, cible)["decision_bp"].tolist() == [-50, 0]


def test_titre_et_decision_contradictoires_arretent_tout(script):
    m = script("02b_merge_rates")
    a = pd.DataFrame({"date": pd.to_datetime(["2022-07-13", "2022-09-07"]),
                      "title": ["increases", "increases"],
                      "action_titre": [1, 1], "decision_bp": [0.0, 75.0]})
    with pytest.raises(SystemExit, match="contredisent"):
        m.controler_sens(a)


@pytest.mark.parametrize("titre, sens", [
    ("Bank of Canada lowers policy rate to 2¼%", -1),
    ("Bank of Canada reduces policy rate by 25 basis points", -1),
    ("Bank of Canada raises the policy rate by 25 basis points to 2¾%", 1),
    ("Bank of Canada increases policy interest rate by 50 basis points, begins quantitative tightening", 1),
    ("Bank of Canada maintains policy rate, continues quantitative tightening", 0),
    ("Bank of Canada holds policy rate at 2¾%", 0),
])
def test_action_du_titre(titre, sens):
    assert action_du_titre(titre) == sens


def test_donnees_publiees_concordent_avec_les_titres():
    from commun import charger_annonces
    a = charger_annonces().dropna(subset=["decision_bp"])
    assert (np.sign(a["decision_bp"]) == a["action_titre"]).all()
    par_date = a.set_index("date")["decision_bp"]
    assert par_date["2022-07-13"] == 100 and par_date["2022-09-07"] == 75
    assert par_date["2015-01-21"] == -25 and par_date["2020-04-15"] == 0


# --- Fenêtres ---------------------------------------------------------------

def test_fenetres():
    s = serie({"2024-06-04": 4.0, "2024-06-05": 3.9, "2024-06-06": 3.7})
    j = pd.Timestamp("2024-06-05")
    assert variation_fenetre(s, j) == pytest.approx(-0.3)
    assert variation_fenetre(s, j, apres=0) == pytest.approx(-0.1)
    assert variation_fenetre(s, j, log=True) == pytest.approx(100 * np.log(3.7 / 4.0))
    assert np.isnan(variation_fenetre(s, pd.Timestamp("2024-06-06")))


def test_fenetre_serie_non_cotee_le_jour_j():
    s = serie({"2024-06-04": 4.0, "2024-06-06": 3.7})
    j = pd.Timestamp("2024-06-05")
    assert variation_fenetre(s, j) == pytest.approx(-0.3)
    assert variation_fenetre(s, j, apres=0) == 0


# --- Extraction du communiqué -------------------------------------------------

COMMUNIQUE = "The Bank of Canada today announced that it is lowering its target. " + "Inflation is low. " * 80
ENCART = "Opening statement Stephen S. Poloz Press conference following the release."


def test_encart_place_avant_le_communique(script):
    m = script("01_scrape_boc")
    page = f"""<html><body><nav>Menu</nav><main>
        <article class="media">{ENCART}</article>
        <div><h1>Bank of Canada lowers overnight rate target</h1><p>{COMMUNIQUE}</p></div>
    </main></body></html>"""
    texte = m.extraire_corps(BeautifulSoup(page, "html.parser"))
    assert "lowering its target" in texte and "Menu" not in texte


def test_page_ordinaire_prend_le_plus_petit_conteneur(script):
    m = script("01_scrape_boc")
    page = f"""<html><body><main><article><p>{COMMUNIQUE}</p></article>
        <article>{ENCART}</article></main></body></html>"""
    texte = m.extraire_corps(BeautifulSoup(page, "html.parser"))
    assert texte.startswith("The Bank of Canada today") and "Poloz" not in texte


def test_formule_de_2017_reconnue(script):
    texte = "FOR IMMEDIATE RELEASE PDF The Bank of Canada is raising its target for the overnight rate."
    assert script("02_clean_text").clean_one(texte).startswith("The Bank of Canada is raising")


# --- Indice de ton ------------------------------------------------------------

def test_une_expression_compte_une_fois(script):
    m = script("03_tone_index")
    motif, sens = m.compiler({"price pressures"}, {"downside risk", "downside risks", "weak price pressures"})
    h, d = m.compter("Downside risks remain; weak price pressures persist.", motif, sens)
    assert sum(h.values()) == 0 and dict(d) == {"downside risks": 1, "weak price pressures": 1}


def test_mots_entiers_et_apostrophe_typographique(script):
    m = script("03_tone_index")
    motif, sens = m.compiler({"hike"}, {"ease", "soutien à l'économie"})
    h, d = m.compter("Rate increases, hikers, soutien à l\u2019économie.", motif, sens)
    assert not h and dict(d) == {"soutien à l'économie": 1}


def test_score_net_sans_terme(script):
    assert script("03_tone_index").score_net(0, 0) == 0


def test_nombre_fr():
    assert nombre_fr(-1.234) == "\u22121,23"
    assert nombre_fr(0.5, 1, signe=True) == "+0,5"
    assert nombre_fr(-0.001) == "0,00"
    assert nombre_fr(float("nan")) == "n. d."


def test_controle_des_donnees_publiees(script):
    from commun import MARKET, PROCESSED, charger_annonces
    m = script("verifier_donnees")
    a = charger_annonces()
    tons = [pd.read_csv(PROCESSED / f, parse_dates=["date"]) for f in ("tone_index.csv", "ton_supervise.csv")]
    tons.append(pd.read_csv(MARKET / "dates_fomc.csv", parse_dates=["date"])["date"])
    assert m.controler(a, *tons) == []
    # Calendrier américain trop court, texte récent disparu, décision décalée d'une annonce.
    court = tons[2][tons[2] < "2026-01-01"]
    assert any("Fed" in p for p in m.controler(a, *tons[:2], court))
    perdu = a.assign(texte=a["texte"] & (a["date"] != "2024-06-05"))
    assert any("2024-06-05" in p for p in m.controler(perdu, *tons))
    decale = a.assign(decision_bp=a["decision_bp"].shift(1))
    assert any("contraire" in p for p in m.controler(decale, *tons))


def test_scraper_refuse_de_perdre_des_communiques(script, tmp_path, monkeypatch):
    m = script("01_scrape_boc")
    url = "https://www.bankofcanada.ca/2024/06/fad-press-release-2024-06-05/"
    autre = url.replace("06-05", "07-24").replace("/06/", "/07/")
    ligne = lambda u: {"url": u, "date": u[-11:-1], "title": "t", "rate_pct": "", "body": "b", "body_len": 1}
    monkeypatch.setattr(m, "DATA_RAW", tmp_path)
    monkeypatch.setattr(m, "SLEEP_BETWEEN", 0)
    monkeypatch.setattr(m, "fetch_all_fad_urls", lambda: [url, autre])
    monkeypatch.setattr(m, "parse_release", ligne)
    monkeypatch.setattr("sys.argv", ["x", "--mode", "full"])
    m.main()
    avant = (tmp_path / "boc_press_releases.csv").read_bytes()

    def panne(u):
        if u == autre:
            raise RuntimeError("503")
        return ligne(u)
    monkeypatch.setattr(m, "parse_release", panne)
    with pytest.raises(SystemExit, match="manquent"):
        m.main()
    assert (tmp_path / "boc_press_releases.csv").read_bytes() == avant
