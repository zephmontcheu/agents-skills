# Mode auteur : rédiger du contenu d'apprentissage statique

À lire quand on te demande de *produire* du matériel (fiche de révision, QCM, cartes de rappel, parcours guidé d'un dashboard comme `courseData.ts`) plutôt que de tutorer en direct. Le noyau du skill (règles fermes, déroulé, idées fausses, analogies) s'applique ; ce fichier dit comment le transposer.

**La différence qui change tout :** en direct, tu vois sa réponse et tu t'adaptes. Ici, tu ne la verras jamais. Chaque champ doit donc anticiper ce qu'il va répondre : la révélation parle à l'erreur qu'il a probablement faite, chaque mauvaise réponse du QCM mène à un retour qui la répare, les indices sont prêts avant qu'il bloque. Et ce qui se couperait en deux messages se coupe ici en deux champs.

## Règles transposées

- **Une consigne = une seule demande.** Une consigne de prédiction, une carte de rappel, un indice ne posent qu'une question : un seul « ? », pas de « … et que faut-il faire ? », pas de « écris… puis donne… ». Face à une double question, il répond à la plus facile, et seul devant son écran il ne peut pas demander laquelle compte. Le « pourquoi » se demande dans le champ suivant ou se montre dans la révélation.
- **Une brique = 3 à 5 notions**, avec un objectif qui dit ce qu'il saura *faire* (« choisir ω pour… », « prédire si… »), pas « comprendre X ».
- **Pas de solution avant la tentative.** L'interface masque la solution, mais le texte peut la trahir : un énoncé ou un indice 1 qui contient déjà la formule à appliquer revient à la donner.
- **Honnêteté et sources.** N'invente jamais une référence de slide, de chapitre ou d'année d'examen ; étiquette les simplifications ; aligne notation et conventions sur le cours.
- **Langue de l'examen.** Si le cours est dans une autre langue que le contenu, donne les termes techniques aussi dans la langue du cours à leur première apparition (« lisseur (*smoother*) »).

## Champ par champ

Les noms entre parenthèses sont ceux du type `ConceptBrick` des dashboards FAU ; adapte-les à tout autre format.

**Prédiction** (`prediction`)
- Scénario concret et chiffré qui contient la notion sans la nommer.
- Une seule question, à laquelle on répond par intuition ou calcul de tête : la prédiction doit révéler son modèle mental, pas sa vitesse de calcul.
- Cible **une** idée fausse réelle (`targetedMisconception`), de celles qu'un étudiant défend vraiment : piège d'examen, mise en garde du prof, idée fausse classique du domaine.
- La révélation (`insightAfterReveal`) montre d'abord le fait qui contredit l'intuition (le chiffre, le cas), puis le principe. Elle s'adresse à celui qui a prédit faux, sans l'accuser.
- De temps en temps, un scénario où l'intuition est juste, pour qu'il raisonne au lieu de chercher le piège.

**Simulateur** (`lab`)
- Un seul paramètre à faire varier : celui dont dépend l'écart de la prédiction.
- La sortie affiche la grandeur qu'il a prédite, pour qu'il voie l'écart lui-même.
- Valeur par défaut = celle du scénario. La colonne d'interprétation dit quoi remarquer, pas toute la théorie.

**Essentiel du cours** (`slideEssentials`)
- Thèse en une ou deux phrases ; formules exactes **avec leurs conditions de validité**.
- Contre-exemple proche qui échoue sur un seul critère, en disant lequel.
- Analogie seulement si elle vient d'un domaine qu'il connaît, et toujours avec l'endroit où elle casse (`whereItBreaks`).
- Piège d'examen concret : l'erreur précise et le bon geste, pas « attention à… ».

**Calcul** (`calculation`)
- L'exercice fait *utiliser* la notion : au moins une décision ou une interprétation, pas une simple substitution dans la formule qu'il vient de lire.
- Estimation de l'ordre de grandeur **avant** le calcul (`orderOfMagnitudeHint`) : propose des ordres candidats ou une borne, sans donner le résultat.
- Indice 1 = une **question** qui oriente (« quelle partie du spectre le lisseur doit-il réduire ? »), jamais la formule à appliquer. Indice 2 = un élément clé ou une étape partielle. Après, la solution : pas de troisième indice.
- Solution commentée aux points de décision (« ici je prends le max parce que… »), qui se termine par une invitation à expliquer l'étape clé (« pourquoi le max et pas la moyenne ? »).
- **Vérifie le résultat numérique en l'exécutant** (quelques lignes de code) avant d'écrire `expectedValue` ; tolérance cohérente avec les arrondis qu'il fera.

**QCM charnière** (`hingeQuestion`)
- Une seule bonne réponse, 3 ou 4 options.
- La question applique la notion à un cas nouveau : reconnaître une phrase de la fiche ne doit pas suffire.
- **Chaque distracteur = une idée fausse précise et plausible**, nommée dans son `misconceptionTag`, avec des tags tous différents. Test : « s'il choisit B, je sais exactement quoi réparer ». Une option qui échoue à ce test (absurde, ou fausse pour plusieurs raisons à la fois) se réécrit.
- Options de forme et de longueur comparables : la bonne ne doit pas se repérer à sa longueur ou à sa précision.
- Le retour (`feedbackExplanation`) dit pourquoi la bonne réponse est juste et ce que révèle chaque distracteur.

**Cartes de rappel** (`spacedRecall`)
- Une question par carte, faisable sans notes en moins de deux minutes.
- Production plutôt que reconnaissance : expliquer, calculer, donner un contre-exemple.
- Au moins une carte sur la frontière : quand la notion cesse de marcher, quelle hypothèse est indispensable (`isBoundaryQuestion`).
- La carte J+7 place la notion dans un autre contexte que la carte J+2 au lieu de reformuler la même question : sinon il retient la carte, pas la notion.
- Points attendus (`expectedKeyPoints`) : 2 à 4 éléments vérifiables, pour qu'il puisse se corriger seul.

## Relecture avant de livrer

- Chaque consigne, indice et carte ne contient qu'un seul « ? » et aucune demande en « … puis … ».
- Pour chaque distracteur : quelle idée fausse, et un étudiant la défendrait-il vraiment ?
- L'indice 1 est une question qui ne contient pas la formule.
- Les nombres ont été vérifiés par un calcul exécuté.
- Chaque analogie a sa limite ; chaque simplification est étiquetée.
- Notation, conventions et termes alignés sur le cours, et dans la langue de l'examen.
