# Plan d'analyse

Écrit et commité le 21 décembre 2026, **avant** toute estimation sur les données de marché. L'historique Git en fait foi : ce fichier précède les scripts `05_*.py`. Les écarts ultérieurs sont consignés dans la dernière section, jamais fondus dans le texte.

## Ce qui était déjà connu au moment de l'écrire

La corrélation entre l'indice de ton et les décisions de taux (contemporaine 0,50, décision suivante 0,45, décision précédente 0,49, après correction de la datation) a été calculée pendant l'audit du pipeline. Aucune réaction de marché n'a été regardée.

## Question

Le ton des communiqués de la Banque du Canada contient-il une information que les marchés n'avaient pas, au-delà de la décision de taux, et dans quelles conditions ?

## Échantillon

Annonces à date fixe du 20 janvier 2009 au 9 décembre 2026 (143). Les deux baisses hors calendrier de mars 2020 sont exclues : elles n'ont pas été annoncées à date fixe. Les analyses qui exigent le texte portent sur les communiqués disponibles (132 à cette date, voir `docs/corrections.md`).

## Mesures du ton

1. **Lexique** : l'indice du projet, formule inchangée, liste de termes gelée depuis le 30 avril 2026.
2. **Ton supervisé** : classifieur de phrases (TF-IDF et régression logistique) entraîné sur des phrases de banques centrales annotées à la main (Shah et coll., 2025), donc jamais ajusté sur les décisions ni sur les marchés canadiens.

Les deux sont évalués sur des phrases annotées de la Banque du Canada avant d'être utilisés.

## Fenêtre

Principale : clôture J-1 à J+1. Les rendements des bons du Trésor et le taux de change publiés par la Banque sont des moyennes de la journée ; une fenêtre J-1 à J mélangerait des cotations d'avant et d'après l'annonce. Secondaire : J-1 à J.

## Tests principaux (famille de 8)

Quatre variables de marché (rendements 2 ans et 10 ans, USD/CAD, S&P/TSX) croisées avec deux mesures du ton :

    dy = a + b*Ton(t) + r*Ton(t-1) + c*Decision(t) + d*EcartAnticipe(J-1)
           + g*dBonTresor3m + h'*dEtatsUnis + e

- `EcartAnticipe` : bon du Trésor 3 mois à J-1 moins le taux cible en vigueur.
- `dBonTresor3m` : approximation de la surprise de taux. Elle absorbe aussi une partie du sentier attendu, ce qui rend le test de `b` conservateur. Le bon 1 mois sert de variante.
- `dEtatsUnis` : variations des rendements américains 2 ans et 10 ans et du S&P 500.
- Le ton est centré réduit ; `b` se lit en points de base ou en pour cent par écart-type.

Inférence : erreurs-types HC3 et valeurs p par permutation (Freedman et Lane), correction de Holm sur les huit tests. L'effet minimal détectable (puissance 80 %, seuil 5 %) est publié avec chaque estimation.

**Règle de décision.** On écrit que le ton déplace les marchés si au moins un test passe Holm à 5 % et si le signe tient dans au moins 90 % des spécifications de robustesse. Sinon, on écrit qu'aucun effet n'est détecté et on donne l'effet minimal détectable.

## Tests secondaires

- **Volatilité** : les jours d'annonce bougent-ils plus que des fenêtres ordinaires tirées dans la même année ? Même question pour les seuls statu quo.
- **Prévision** : le ton annonce-t-il la décision suivante au-delà de la décision courante et de ce que le marché anticipe déjà ? En échantillon, puis hors échantillon (fenêtre croissante, test de Clark et West).
- **Hors échantillon strict** : comportement du lexique gelé sur les annonces postérieures au 30 avril 2026. Descriptif, vu l'effectif.
- **Décomposition de Jarociński et Karadi (2020)** : surprise de taux (première composante des variations 3 mois, 6 mois, 1 an, 2 ans) et surprise boursière, purgées de la composante américaine estimée hors annonces ; restrictions de signe simples puis rotation médiane. **Placebo obligatoire** : la même décomposition sur des fenêtres ordinaires. Sans différence avec le placebo, on ne parle pas d'effet d'information.
- **Conditions** : interaction du ton avec le statu quo et avec la publication du Rapport sur la politique monétaire.

## Robustesse

Courbe de spécifications : mesures du ton (lexique publié, lexique d'origine avant ajustement, lexique sans termes commerciaux, ton supervisé, ton supervisé des phrases prospectives), fenêtres, jeux de contrôles, échantillons (complet, sans les jours où la Réserve fédérale décide aussi, sans 2020).

## Écarts au plan

Les huit tests principaux, la fenêtre, les contrôles et la règle de décision n'ont pas changé. Ajouts faits **après** avoir vu les premiers résultats, donc exploratoires :

- effet d'une surprise par hétéroscédasticité (Rigobon et Sack, 2004) et sous-échantillons de la corrélation taux-bourse (`05b`) ;
- ampleur des mouvements et distance au communiqué précédent (`05e`), d'après Ehrmann et Talmi (2020) ;
- témoin positif et accord des deux mesures sur la nouveauté (`complements.json`) ;
- nombre de spécifications attendu sous 5 % si le ton n'avait aucun effet (`05d`, `results/specifications_hasard.json`) ; le ton supervisé et sa variante prospective y ont été regroupés après lecture des résultats.

La courbe de spécifications ajoute une sixième mesure (lexique avec le comptage de mai 2026) et le rendement à 5 ans.

**Échantillon complété le 22 décembre 2026.** Les premières estimations portaient sur 132 communiqués (131 dans les tests). Les onze textes manquants ont ensuite été récupérés et tout a été réestimé sur 143 (142 dans les tests), sans rien changer aux tests ni aux contrôles.

| | 132 textes | 143 textes |
|---|---|---|
| Tests principaux significatifs | 0 sur 8 | 0 sur 8 |
| Plus petite valeur p, avant correction | 0,27 | 0,11 |
| Effet détectable sur le 2 ans (points de base) | 2,3 à 2,7 | 2,2 à 2,4 |
| Spécifications sous 5 % | 5 sur 900 | 40 sur 900 |
| dont ton supervisé | 2 | 39 |

Les premiers résultats restent dans l'historique de la demande de fusion 1 (commit `19cae92`).

