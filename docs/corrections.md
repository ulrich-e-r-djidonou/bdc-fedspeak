# Corrections apportées en décembre 2026

Relevées lors de l'audit qui a précédé l'étude d'événement. La note `article/note_descriptive_ton_bdc.docx` (mai 2026) est conservée telle quelle, avec ses erreurs.

1. **Décisions mal datées.** `V39079` donne le taux en vigueur, pas le taux annoncé ; depuis 2022, un changement prend effet le lendemain. 19 communiqués sur 132 portaient la variation d'une autre annonce, et celui du 2009-01-20 n'en avait aucune. Exemples : juillet 2022 affichait +50 pb (réel : +100), septembre 2022 +100 (réel : +75). La décision se mesure maintenant de part et d'autre de l'annonce, et `controler_sens` la compare au titre.
2. **Onze textes perdus.** L'extraction retenait l'avis de conférence de presse : 2013-04-17, 2013-07-17, 2013-10-23, 2015-01-21, 2015-04-15, 2015-07-15, 2015-10-21, 2016-01-20, 2016-04-13, 2016-07-13, 2016-10-19. L'extraction corrigée a tourné sur les vraies pages le 22 décembre 2026 : les 143 textes sont là, et les 132 déjà connus n'ont pas changé d'un caractère après nettoyage. `verifier_donnees.py` échoue désormais dès qu'un texte manque. L'effet sur les résultats est décrit à la fin de `docs/plan_analyse.md`.
3. **Figures arrêtées au 2026-06-01.** Les cinq dernières annonces n'y apparaissaient pas.
4. **Date de fin fixée au 2026-12-31** dans `02b` : la chaîne aurait échoué dès l'annonce du 2027-01-27.
5. **Mars 2020.** Les deux baisses hors calendrier (−100 pb) étaient attribuées au statu quo du 2020-04-15.
6. **Marchés incomplets.** USD/CAD ne commençait qu'en 2017 et le S&P/TSX n'était jamais collecté.
7. **Double comptage.** « downside risk » était compté dans « downside risks ». Corrélation entre ancien et nouvel indice : 0,963 ; 20 scores sur 143 bougent de plus de 0,2 et 3 changent de signe.
8. **Lexique réglé sur des décisions en partie fausses.** L'enrichissement d'avril 2026 s'appuyait sur le tri de `03b`. La liste reste gelée, pour garder les annonces suivantes comme test hors échantillon.
9. **Perte silencieuse.** Une page en erreur effaçait un communiqué déjà recueilli ; `01_scrape_boc.py` s'arrête maintenant sans toucher au fichier.
10. **Référence.** Apel et Blix Grimaldi (2014) s'intitule « How Informative Are Central Bank Minutes? ».

Affirmations de la note que les données ne soutiennent pas : le ton « anticipe systématiquement les retournements » (`results/prevision.json`), « 10 hausses consécutives » (8, deux statu quo, puis 2), « premier maintien à 2,25 % » en mars 2026 (10 décembre 2025), les cinq textes les plus accommodants tous de 2009 (49 communiqués sur 127 partageaient le score minimal).
