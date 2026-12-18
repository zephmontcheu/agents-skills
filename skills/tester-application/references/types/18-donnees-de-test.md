# Gestion des données de test (TDM) et conformité RGPD (`--type donnees`)

> Des tests fiables demandent des données réalistes ; des tests conformes demandent qu'elles ne soient pas des données personnelles réelles. Ce fichier dit comment fabriquer, masquer et contrôler les données de test.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi : la frontière juridique
4. Outils par stack
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : que les environnements hors production ne contiennent pas de données personnelles réelles, que les jeux de test sont cohérents (intégrité référentielle) et reproductibles, et que les cas limites et la volumétrie peuvent être testés.
- **Ne prouve pas** : qu'une anonymisation résiste à toutes les attaques de réidentification (à évaluer au cas par cas).

## 2. Quand l'utiliser — signaux

- Dumps de production dans le dépôt ou des scripts de restauration en recette (`pg_dump` de prod, `.sql` volumineux).
- Fixtures avec de vrais noms, emails, téléphones, IBAN ; captures d'écran de vraies données.
- Colonnes sensibles dans les entités (email, adresse, date de naissance, santé, paiement).
- Tests de charge qui ont besoin de volumétrie ; UAT qui « a besoin de vraies données ».

## 3. Pourquoi : la frontière juridique

- Répliquer une base de production brute en recette ou staging est une non-conformité RGPD majeure : ces environnements ont presque toujours des contrôles plus faibles.
- **Pseudonymisation** (art. 4(5) : tokenisation avec table de correspondance, chiffrement à clé, HMAC) : réversible avec des informations complémentaires → **reste une donnée personnelle** (droits, sécurité art. 32, notification sous 72 h).
- **Anonymisation** véritable (irréversible, résistante à l'individualisation, à la corrélation et à l'inférence, avis G29 05/2014) et **données synthétiques** : hors périmètre RGPD, recommandées par les autorités (BfDI, AEPD). Lignes directrices EDPB de janvier 2025 et considérant 26.
- Remplacer seulement nom et prénom en gardant date de naissance, code postal et profession **n'est pas** une anonymisation.

## 4. Outils par stack

| Besoin | Outils |
|---|---|
| Données synthétiques en code | Java : Instancio, Datafaker ; JS/TS : @faker-js/faker, fishery ; Python : Faker, factory_boy, Polyfactory ; Go : gofakeit |
| Fabriques / builders | Test Data Builders (Java), fabriques par test (`factory_boy`, `fishery`) |
| Masquage et subsetting de bases | Tonic.ai (Structural), Neosync, Greenmask, pgAnonymizer / PostgreSQL Anonymizer, Delphix |
| Génération statistique | SDV (Synthetic Data Vault), Gretel |
| Détection de données personnelles | Presidio (Microsoft), règles de détection dans la CI (regex email/IBAN/téléphone) |

## 5. Procédure d'implémentation par un agent

1. **Inventorier** : quelles données les tests utilisent, d'où elles viennent, où elles sont stockées (fixtures, dumps, environnements).
2. **Par défaut, synthétique** : remplacer les fixtures par des fabriques qui génèrent des données réalistes et valides pour le domaine (formats, contraintes, relations), avec une graine fixe pour la reproductibilité.
3. **Cas limites** générés explicitement (Unicode, valeurs extrêmes, données incomplètes).
4. **Si une copie de production est vraiment nécessaire** (performance, migration, bug non reproductible) : masquage **statique** avant toute sortie de la zone production (substitution préservant le format, généralisation, bruitage, anonymisation déterministe sans table de correspondance pour garder les jointures), **subsetting** à intégrité référentielle, puis audit post-masquage des champs libres (« notes », commentaires) et des logs. Cette opération touche des données réelles : elle se décide avec l'équipe et le DPO, l'agent prépare les scripts et les contrôles.
5. **Contrôle automatique** en CI : aucun email hors domaines de test (`@exemple.test`), aucun IBAN ou numéro de carte hors numéros de test des fournisseurs.
6. Documenter la provenance de chaque jeu de données.

## 6. Exemples

Java — Instancio et Datafaker :

```java
Client client = Instancio.of(Client.class)
    .withSeed(42)
    .set(field(Client::email), "alice+" + UUID.randomUUID() + "@exemple.test")
    .generate(field(Client::dateNaissance), gen -> gen.temporal().localDate().past())
    .create();

var faker = new Faker(Locale.FRANCE, new Random(42));
var adresse = new Adresse(faker.address().streetAddress(), faker.address().zipCode(), faker.address().city());
```

Python — factory_boy :

```python
class ClientFactory(factory.Factory):
    class Meta:
        model = Client
    nom = factory.Faker("last_name", locale="fr_FR")
    email = factory.Sequence(lambda n: f"client{n}@exemple.test")
```

Contrôle CI — pas d'email réel dans les fixtures :

```bash
! grep -rEho "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}" src/test tests fixtures 2>/dev/null \
  | grep -vE "@(exemple|example)\.(test|com|org)$"
```

## 7. Intégration CI

- Fabriques utilisées par tous les niveaux de tests.
- Contrôle « pas de données réelles » à chaque PR, **bloquant**.
- Jeux volumineux synthétiques générés à la demande pour la performance et les migrations.

## 8. Définition de « fini »

- Aucune donnée personnelle réelle dans le dépôt ni les environnements de test.
- Fabriques reproductibles pour les entités principales.
- Procédure écrite et validée si une copie masquée de production existe.

## 9. Pièges

- « On anonymise en remplaçant les noms » : réidentification facile.
- Oublier les champs libres, les pièces jointes et les logs.
- Données synthétiques trop régulières : les bugs de données réelles n'apparaissent pas (ajouter des cas sales).
- Graines non fixées : tests non reproductibles.

## 10. Dosage par profil

- **Startup** : 100 % synthétique, contrôle CI.
- **Scale-up** : + jeux volumineux synthétiques, subsetting masqué pour les cas difficiles.
- **Régulé** : + procédure de masquage auditée, registre de traitement, preuves de contrôle.
