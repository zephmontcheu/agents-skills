# Tests d'utilisabilité et tests exploratoires (`--type utilisabilite`)

> Deux pratiques humaines que l'automatisation ne remplace pas : l'**utilisabilité** mesure si de vrais utilisateurs accomplissent leurs tâches ; l'**exploratoire** cherche des défauts imprévus par des sessions guidées par une charte.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi
4. Outils
5. Procédure pour un agent (préparer, assister, exploiter)
6. Exemples
7. Intégration au cycle
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Utilisabilité — prouve** : que les utilisateurs comprennent l'interface, accomplissent leurs tâches, et où ils bloquent (validation, au sens ISO 25010 « capacité d'interaction »).
- **Exploratoire — prouve** : l'existence de défauts que personne n'avait prévus (combinaisons, états étranges, messages incohérents).
- **Ne prouvent pas** : l'absence de régression (non reproductibles en continu) ; leurs trouvailles doivent devenir des tests automatisés.

## 2. Quand l'utiliser — signaux

- Nouvelle fonctionnalité ou refonte d'un parcours ; taux d'abandon élevé ; tickets support « je ne trouve pas ».
- Zone neuve, spec floue, intégration complexe, fonctionnalité IA aux sorties variables.
- Avant un lancement public.

## 3. Pourquoi

- Les travaux de Jakob Nielsen et Tom Landauer montrent qu'un cycle qualitatif avec **5 utilisateurs** découvre typiquement environ 85 % des problèmes majeurs d'utilisabilité : plusieurs petits cycles valent mieux qu'une grande étude.
- Les défauts de spécification s'échappent environ cinq fois plus que les bugs de code : l'exploration et l'observation d'utilisateurs les attrapent.
- L'efficacité de l'exploratoire dépend fortement de l'expérience du testeur : les chartes et le débrief la rendent plus régulière.

## 4. Outils

- Utilisabilité : prototypes (Figma), sessions modérées en visio, outils de tests non modérés, enregistrements de session (avec consentement), questionnaires SUS.
- Exploratoire : chartes SBTM, prise de notes horodatées, enregistrement d'écran, outils de capture de bugs ; agents QA IA pour une exploration complémentaire supervisée (voir `types/25-eval-ia.md` §QA agentique).

## 5. Procédure pour un agent (préparer, assister, exploiter)

Un agent ne remplace pas les participants humains, mais il peut :
1. **Préparer un test d'utilisabilité** : objectifs, profils de participants, 3 à 5 tâches réalistes formulées sans indice (« Vous voulez changer l'adresse de livraison de votre dernière commande »), critères de réussite, script d'animation, questionnaire SUS.
2. **Rédiger des chartes exploratoires** à partir du scan : « Explorer <zone> avec <ressources/données> pour découvrir <type de risque> », durée 60–90 min.
3. **Mener lui-même une exploration** quand il a accès à un environnement confié (navigateur) : suivre la charte, noter chaque anomalie avec étapes de reproduction, capture et gravité.
4. **Exploiter les résultats** : regrouper les problèmes par gravité (bloquant, majeur, mineur), proposer les corrections, et transformer chaque bug reproductible en test automatisé au plus bas niveau.

## 6. Exemples

Charte exploratoire :

```markdown
**Charte** : explorer le changement d'abonnement avec des cartes de test refusées, expirées et 3-D Secure
pour découvrir les états incohérents entre facturation et droits d'accès.
**Durée** : 75 min · **Données** : comptes test Free, Pro mensuel, Pro annuel · **Environnement** : préprod
**Notes** (horodatées) · **Bugs** · **Questions** · **Zones non couvertes**
```

Tâche d'utilisabilité :

```markdown
T3 — « Votre collègue vient d'arriver. Donnez-lui accès au projet Marketing en lecture seule. »
Succès : invitation envoyée avec le rôle Lecteur en moins de 2 minutes, sans aide.
Observer : où le participant cherche d'abord, hésitations, vocabulaire employé.
```

## 7. Intégration au cycle

- Utilisabilité : avant le développement (sur prototype) et avant le lancement ; cycles courts de 5 participants.
- Exploratoire : à chaque fonctionnalité significative, en complément des tests automatisés ; débrief de 15 min.
- Les bugs trouvés entrent dans le backlog avec un test automatisé associé.

## 8. Définition de « fini »

- Pour chaque parcours clé : au moins un cycle de 5 utilisateurs, problèmes priorisés.
- Pour chaque fonctionnalité majeure : au moins une session exploratoire chartée, avec rapport.

## 9. Pièges

- Tester avec des collègues de l'équipe produit.
- Donner la réponse dans la consigne de tâche.
- Explorer sans charte ni notes (impossible à exploiter).
- Ne pas automatiser les bugs trouvés : ils reviendront.

## 10. Dosage par profil

- **Startup** : cycles de 5 utilisateurs sur les parcours d'activation ; exploration avant chaque lancement.
- **Scale-up** : programme régulier, chartes par équipe.
- **Régulé** : + tests d'utilisabilité formels là où la norme l'exige (dispositifs médicaux : ingénierie de l'aptitude à l'utilisation).
