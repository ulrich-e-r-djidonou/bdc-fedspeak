"""Outils statistiques, vérifiés contre statsmodels ou des cas connus."""

import numpy as np
import pandas as pd
import pytest

from estimation import (clark_west, effet_minimal_detectable, holm, mco,
                        p_permutation, t_par_colonne, tirage_apparie)


@pytest.fixture
def donnees():
    rng = np.random.default_rng(1)
    Z = np.column_stack([np.ones(80), rng.normal(size=(80, 2))])
    x = 0.5 * Z[:, 1] + rng.normal(size=80)
    bruit = rng.standard_t(4, size=80)
    return Z, x, bruit


def test_hc3_identique_a_statsmodels(donnees):
    sm = pytest.importorskip("statsmodels.api")
    Z, x, bruit = donnees
    X = np.column_stack([Z, x])
    y = X @ [1, 2, 0, 0.3] + bruit
    r, ref = mco(y, X), sm.OLS(y, X).fit(cov_type="HC3", use_t=True)
    np.testing.assert_allclose(r.b, ref.params)
    np.testing.assert_allclose(r.et, ref.bse)
    assert r.p(-1) == pytest.approx(ref.pvalues[-1])
    np.testing.assert_allclose(r.ic(-1), ref.conf_int()[-1])
    assert r.r2 == pytest.approx(ref.rsquared)


def test_t_par_colonne_identique_a_la_regression(donnees):
    Z, x, bruit = donnees
    y = Z @ [1, 2, 0] + 0.3 * x + bruit
    r = mco(y, np.column_stack([Z, x]))
    residus = mco(y, Z).residus
    t = t_par_colonne(x, Z, np.column_stack([residus, -residus]))
    np.testing.assert_allclose(t, [r.b[-1] / r.et[-1], -r.b[-1] / r.et[-1]])


def test_permutation_detecte_un_effet_net(donnees):
    Z, x, bruit = donnees
    assert p_permutation(Z @ [1, 2, 0] + 2 * x + bruit, x, Z, 999) == pytest.approx(0.001)


def test_permutation_taille_correcte_sans_effet():
    # Sous l'hypothèse nulle, environ 10 % des tests rejettent au seuil de 10 %.
    rng = np.random.default_rng(3)
    rejets = 0
    for i in range(300):
        Z = np.column_stack([np.ones(40), rng.normal(size=40)])
        x = Z[:, 1] + rng.normal(size=40)
        rejets += p_permutation(Z @ [0, 1] + rng.standard_t(3, size=40), x, Z, 199, graine=i) <= 0.10
    assert 0.05 <= rejets / 300 <= 0.16


def test_regresseurs_colineaires_refuses():
    X = np.column_stack([np.ones(10), np.arange(10), 2 * np.arange(10)])
    with pytest.raises(ValueError):
        mco(np.arange(10.0), X)


def test_holm():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])


def test_effet_minimal_detectable():
    assert effet_minimal_detectable(1.0, 10_000) == pytest.approx(2.80, abs=0.01)


def test_clark_west():
    rng = np.random.default_rng(0)
    signal = rng.normal(size=200)
    y = signal + rng.normal(size=200)
    assert clark_west(y, np.zeros(200), signal)[1] < 0.001
    assert clark_west(y, np.zeros(200), rng.normal(size=200) * 0.5)[1] > 0.05


def test_tirage_apparie_respecte_les_annees():
    evt = np.array([2009, 2009, 2010])
    ordi = np.repeat([2009, 2010, 2011], 30)
    t = tirage_apparie(evt, ordi, 50)
    assert t.shape == (50, 3)
    for ligne in t:
        assert sorted(ordi[ligne]) == [2009, 2009, 2010] and len(set(ligne)) == 3


def test_purge_estimee_hors_annonces():
    from panneau import AMERICAINES, PRIX, TAUX, purger
    rng = np.random.default_rng(5)
    n = 400
    us = rng.normal(size=(n, 3))
    var = pd.DataFrame({f"{c}_j1": us[:, i] for i, c in enumerate(AMERICAINES)})
    for c in TAUX + PRIX:
        if c not in AMERICAINES:
            var[f"{c}_j1"] = us @ [0.5, 0.2, -0.1]
    var["ordinaire"] = np.arange(n) >= 20
    var.loc[:19, "GoC_2Y_j1"] += 7  # effet propre aux jours d'annonce
    res = purger(var, "j1")
    assert res["GoC_2Y_j1"].iloc[:20].to_numpy() == pytest.approx(np.full(20, 7.0))
    assert np.abs(res["GoC_2Y_j1"].iloc[20:]).max() < 1e-9


def test_rotation_mediane(script):
    m = script("05b_chocs_information")
    rng = np.random.default_rng(2)
    for lien in (-0.8, 0.0, 0.8):
        i = rng.normal(size=500)
        s = lien * i + rng.normal(size=500)
        r = m.rotation_mediane(i, s)
        np.testing.assert_allclose(r["mp"] + r["info"], i, atol=1e-9)
        assert abs(r["mp"] @ r["info"]) < 1e-8
        assert s @ r["mp"] < 0 < s @ r["info"]
        assert r["part_info"] == pytest.approx(r["info"] @ r["info"] / (i @ i))
        assert r["part_info_min"] <= r["part_info"] <= r["part_info_max"]


def test_rotation_retrouve_la_dominante(script):
    m = script("05b_chocs_information")
    rng = np.random.default_rng(4)
    mp, info = rng.normal(size=(2, 2000))
    # Chocs monétaires dominants, puis chocs d'information dominants.
    a = m.rotation_mediane(3 * mp + 0.5 * info, -3 * mp + 0.5 * info)["part_info"]
    b = m.rotation_mediane(0.5 * mp + 3 * info, -0.5 * mp + 3 * info)["part_info"]
    assert a < 0.35 < 0.65 < b


def test_specifications_attendues_par_hasard(script):
    m = script("05d_specifications")
    rng = np.random.default_rng(7)
    n = 60
    noms = ([f"{v}_{f}" for v in m.VARIABLES + m.AMERICAINES + ["BT_1M", "BT_3M"] for f in m.FENETRES]
            + [f"z_{t}{s}" for t in m.TONS for s in ("", "_prec")] + ["decision_bp", "ecart_avant"])
    evt = pd.DataFrame(rng.normal(size=(n, len(noms))), columns=noms)
    evt["date"] = pd.date_range("2019-01-01", periods=n, freq="45D")
    evt["fomc_fenetre"] = np.arange(n) % 10 == 0
    rien = m.attendu_sans_effet(evt, 99)
    # Le premier tirage est l'ordre observé : même décompte que les régressions.
    assert rien["toutes"]["sous_5_pct"] == (m.toutes_les_specifications(evt)["p"] < 0.05).sum()
    assert rien["toutes"]["p"] > 0.05
    for v in m.VARIABLES:
        evt[f"{v}_j1"] += 2 * m.SENS_ATTENDU[v] * evt["z_supervise"]
    effet = m.attendu_sans_effet(evt, 99)["ton_supervise"]
    assert effet["p"] == pytest.approx(0.01) and effet["dont_sens_attendu"] >= 75


def test_prevision_sans_regard_vers_le_futur(script):
    m = script("05c_prevision")
    rng = np.random.default_rng(6)
    d = pd.DataFrame({"suite_bp": rng.normal(size=80), "x": rng.normal(size=80)})
    avant = m.previsions(d, ["x"])
    d.loc[60:, "suite_bp"] += 1000
    apres = m.previsions(d, ["x"])
    np.testing.assert_allclose(avant[40:61], apres[40:61])
    assert not np.allclose(avant[61:], apres[61:])


def test_rigobon_sack_ignore_le_bruit_de_fond(script):
    # y réagit de -0,5 à la surprise ; un facteur commun pousse x et y ensemble tous les jours.
    m = script("05b_chocs_information")
    rng = np.random.default_rng(8)
    n = 20_000
    commun_a, commun_o, choc = rng.normal(size=(3, n))
    xa, ya = 2 * choc + commun_a, -1 * choc + commun_a
    xo, yo = commun_o, commun_o
    assert m.rigobon_sack(xa, ya, xo, yo) == pytest.approx(-0.5, abs=0.05)
    assert np.cov(xa, ya)[0, 1] / np.var(xa) > -0.3  # la pente naïve est biaisée


def test_distance_de_texte(script):
    m = script("05e_changement_de_texte")
    a, b = "inflation remains high today", "exports weak housing slows"
    d = m.distances([a, a, b, None, b, a, b])
    assert np.isnan(d[[0, 3, 4]]).all()
    assert d[1] == pytest.approx(0) and d[2] == pytest.approx(1)


def test_phrases_de_fond_sans_decision(script):
    m = script("03c_ton_supervise")
    t = ("The Bank of Canada today raised its target. The Bank Rate is correspondingly 2 per cent. "
         "Inflation is 3.1 per cent and rising. Growth will slow next year. "
         "Information notes The next scheduled date is soon.")
    assert m.phrases_de_fond(t) == ["Inflation is 3.1 per cent and rising.", "Growth will slow next year."]
