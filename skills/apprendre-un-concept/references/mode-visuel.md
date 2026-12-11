# Mode visuel : pages explicatives interactives

À lire quand le mode visuel est déclenché (`--visual`, « oui / visuel » à l'offre du tour 1, demande de schéma ou de page). Le noyau du skill s'applique : la page est un support de la séance, pas un cours à lire. Un lecteur qui fait défiler une belle page a l'impression de comprendre ; ce qui ancre, c'est prédire, manipuler, voir l'écart.

## Quel visuel pour quelle notion

| Nature | Ce que la page montre | Ce qu'il y fait |
|---|---|---|
| Concept | Grille de cas : typique, limite, contre-exemple proche qui diffère sur un seul critère. | Classe chaque cas avant de retourner la carte. |
| Procédure | Exécution pas à pas, étape courante surlignée, points de décision marqués. | Prédit l'étape suivante avant de cliquer « suivant ». |
| Processus | Chaîne cause → effet animée, un curseur sur le paramètre clé. | Prédit l'effet d'un changement, puis bouge le curseur. |
| Structure, architecture | Schéma cliquable : chaque nœud affiche son rôle et ses liens. | Retire un nœud (mentalement ou par un bouton) et dit ce qui casse. |
| Carte des concepts (`--carte`) | Graphe des concepts sous-jacents, chaque flèche étiquetée par ce qu'elle apporte (« fournit la pente », « transforme rotation en produit »). État de chaque nœud : acquis / vu ensemble / à revoir. | Explique un lien avant de le déplier. |

Un seul paramètre par simulateur : celui dont dépend l'idée fausse ciblée. Deux curseurs dès le départ, et il ne sait plus ce qu'il regarde.

## Anatomie d'une page

Dans cet ordre, en ne gardant que les blocs utiles :
1. **Titre et objectif** : ce qu'il saura *faire* après (« prédire si Gauss-Seidel lisse une erreur donnée »), pas « comprendre X ».
2. **Prédiction** : scénario concret et chiffré, une seule question, champ ou choix pour répondre, révélation **masquée** jusqu'à ce qu'il ait répondu.
3. **Visualisation interactive** : le cœur. Légendes dans le schéma, pas dans un paragraphe à côté. La grandeur qu'il a prédite est affichée, pour qu'il voie l'écart.
4. **Carte des concepts sous-jacents** si utile (toujours avec `--carte`).
5. **Notions** : le lexique de la séance (terme, terme du cours, définition en une ligne), consultable à tout moment, complété au fil de la séance.
6. **L'essentiel** : principe en une ou deux phrases, conditions de validité, contre-exemple proche, analogie avec sa limite.
7. **Questions de rappel** à réponse masquée (bouton « voir »), dont une sur la frontière de la notion.

## Brief à envoyer au sous-agent

Remplis chaque champ. Un champ vide se paie en page générique.

```
Construis une page HTML explicative interactive pour un apprenant.

Notion : <notion>
Objectif : <à quoi ça lui sert, ce qu'il devra savoir faire>
Niveau sur cette notion : <novice / intermédiaire / avancé, et ce qu'il a déjà montré>
Concepts sous-jacents : <nom — rôle dans la notion — acquis / vu ensemble / à revoir>, …
Idées fausses repérées ou probables : <…>
Langue de la page : <…> ; termes du cours à donner aussi dans la langue du cours : <terme (traduction)>, …
Notation et conventions du cours : <…>
Exercice en cours dans la conversation, à NE PAS résoudre ni dévoiler dans la page : <…>
Blocs souhaités : <voir « Anatomie d'une page »>, visualisation principale : <type, paramètre unique à faire varier>

Contraintes :
- Un seul fichier HTML autonome : CSS et JS en ligne, aucune ressource externe (pas de CDN, pas de police distante), fonctionne hors ligne.
- Lisible sur téléphone (largeur 375 px) et sur ordinateur : aucun texte sous 14 px, y compris dans les schémas SVG (le SVG se réduit avec l'écran : fixe la taille du texte en conséquence) ; contraste suffisant ; commandes utilisables au clavier.
- Toute révélation (réponse de prédiction, solution, réponse de rappel) est masquée jusqu'à une action de l'apprenant.
- Chaque analogie dit où elle casse ; chaque simplification est étiquetée.
- Calcule réellement chaque valeur affichée (exécute le code de la simulation) au lieu de l'écrire de tête.
- Pas de décoration : chaque élément sert une prédiction, une manipulation ou une vérification.

Enregistre la page à : <chemin absolu>.html
Réponds avec : le chemin, la liste des blocs, les valeurs numériques clés que la page affiche et comment tu les as vérifiées, et tout point dont tu n'es pas sûr.
```

## Vérifier puis corriger (avant de la montrer)

Le sous-agent tourne sur un modèle intermédiaire et n'a pas vu la conversation au-delà du brief : c'est toi, le tuteur frontier, qui réponds de l'exactitude. Une page fausse enseigne une erreur avec l'autorité d'un joli rendu. Contrôle :
- **Exactitude** : recalcule toi-même 2 ou 3 valeurs affichées (un petit script), relis chaque énoncé du bloc « essentiel ». Une seule erreur de fond invalide la page.
- **Pas de fuite** : rien ne dévoile la réponse de l'exercice en cours ni d'une prédiction avant l'action de l'apprenant (cherche aussi dans les légendes, les titres, les valeurs par défaut du curseur).
- **Fonctionnement** : ouvre la page si un navigateur est disponible (outil navigateur de l'environnement, ou Chrome/Chromium headless pour une capture) : pas d'erreur de console, chaque bouton et curseur fait ce qu'il annonce, rendu correct à 375 px, texte des schémas lisible (14 px au moins). Sans navigateur, relis le JS à la recherche d'identifiants mal reliés.
- **Pédagogie** : un seul paramètre par simulateur, légendes en place, termes du cours présents, analogie bornée.

Les petits défauts (une légende, une valeur, un libellé) : corrige-les toi-même. Une erreur de fond ou un bloc à refaire : renvoie le sous-agent avec le défaut précis, puis revérifie.

## Livrer

- Interface qui publie des artifacts : publie la page et donne le lien. Sinon, donne le chemin absolu du fichier.
- Accompagne-la d'**une** consigne de manipulation, comme toute tâche de la séance (règle 1).
- Mets-la à jour plutôt que d'en créer une nouvelle quand la séance avance (nœud de la carte passé à « vu ensemble », nouvelle question de rappel).
