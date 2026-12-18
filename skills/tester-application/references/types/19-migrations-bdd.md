# Tests de migrations de base de données sans coupure (`--type migrations`)

> Vérifier que chaque évolution de schéma s'applique sans verrou bloquant, reste compatible avec la version précédente du code qui tourne encore, se teste sur une volumétrie réaliste et peut être annulée.

## Sommaire
1. Ce que ça prouve (et ne prouve pas)
2. Quand l'utiliser — signaux
3. Pourquoi : le pattern Expand & Contract
4. Outils par stack
5. Procédure d'implémentation par un agent
6. Exemples
7. Intégration CI
8. Définition de « fini »
9. Pièges
10. Dosage par profil

---

## 1. Ce que ça prouve (et ne prouve pas)

- **Prouve** : que les migrations s'appliquent sur le vrai moteur, depuis zéro et depuis la version de production ; qu'aucune instruction dangereuse (verrou long, réécriture de table) n'est introduite ; que l'ancienne et la nouvelle version du code fonctionnent sur le schéma intermédiaire ; que la durée est acceptable à volumétrie réelle.
- **Ne prouve pas** : la justesse des données métier migrées sans assertions dédiées ; le comportement sous la charge réelle de production.

## 2. Quand l'utiliser — signaux

- Dossiers `db/migration` (Flyway), `changelog` (Liquibase), `alembic/`, `prisma/migrations`, `migrations/` (Knex, Django, Rails, golang-migrate).
- Déploiement continu ou rolling update (deux versions du code cohabitent).
- Grosses tables ; renommage de colonnes ; changement de type ; ajout de `NOT NULL` ; création d'index.
- Incidents de coupure lors d'un déploiement.

## 3. Pourquoi : le pattern Expand & Contract

Les évolutions de schéma coupent le service quand deux versions du code partagent la base ou qu'un DDL pose un verrou bloquant. **Expand & Contract** (Parallel Change) découpe toute modification cassante en étapes réversibles :

1. **Expand** : ajouter la nouvelle colonne (nullable ou avec valeur par défaut constante) ou la nouvelle table sans toucher l'existante, avec un `lock_timeout` pour éviter l'empilement des requêtes.
2. **Migrate** : code qui écrit dans les deux structures ; backfill des lignes historiques par petits lots espacés (ménager la réplication) ; bascule des lectures (idéalement derrière un feature flag) ; arrêt des écritures dans l'ancienne.
3. **Contract** : supprimer l'ancienne structure dans une livraison **ultérieure**, une fois prouvé que pods, workers, crons, exports et tableaux BI ont migré — seule phase dont l'annulation impose une restauration.

Ordre de grandeur mesuré (PostgreSQL 16, table de 3 millions de lignes) : un `SET NOT NULL` direct a bloqué la table 340 ms (un changement `int` → `bigint` : 3,8 s) ; la séquence `CHECK … NOT VALID` (0,79 ms), `VALIDATE CONSTRAINT` non bloquant (188,5 ms, lectures/écritures autorisées), puis `SET NOT NULL` (0,55 ms) a réduit le blocage effectif à 1,3 ms. Une opération de 50 ms sur 1 000 lignes peut durer 40 minutes sur 400 millions.

## 4. Outils par stack

| Besoin | Outils |
|---|---|
| Versionnage et exécution | Flyway, Liquibase (Java), Alembic (Python), Prisma Migrate, Knex, Django, Rails, golang-migrate, Atlas |
| Linters SQL en CI | Squawk (PostgreSQL), Atlas lint, pganalyze, strong_migrations (Rails), django-migration-linter |
| Changements en ligne MySQL | gh-ost, pt-online-schema-change |
| Expand & Contract automatisé PostgreSQL | pgroll (Apache 2.0) : vues versionnées exposant l'ancien et le nouveau schéma, rollback instantané |
| Tests | Testcontainers (moteur réel), données synthétiques volumineuses (`types/18-donnees-de-test.md`) |

Flyway et Liquibase versionnent et exécutent les scripts mais **n'empêchent pas** les verrous dangereux : les coupler à un linter.

## 5. Procédure d'implémentation par un agent

1. **Test d'application des migrations** sur le vrai moteur (Testcontainers) : depuis une base vide, et depuis un schéma au niveau de la dernière version de production (tag Git) ; vérifier `flyway validate` / `alembic check`.
2. **Linter** chaque nouvelle migration en CI (Squawk, Atlas) avec règles : pas d'ajout de `NOT NULL` direct, index `CONCURRENTLY`, pas de changement de type sur grande table, `lock_timeout` défini.
3. **Test de compatibilité N-1** : lancer la suite d'intégration (ou un smoke) de la version précédente du code contre le schéma après Expand.
4. **Test des données migrées** : pour un backfill, assertions sur des cas représentatifs (valeurs nulles, limites, encodages).
5. **Répétition à volumétrie** : sur un environnement confié avec données synthétiques à volumétrie de production, mesurer durée et verrous (`pg_locks`, `pg_stat_activity`).
6. **Rollback** : pour chaque étape, procédure d'annulation écrite et testée (sauf Contract, qui demande une restauration).

## 6. Exemples

Java — migrations appliquées sur PostgreSQL réel :

```java
@Testcontainers
class MigrationsIT {
    @Container static PostgreSQLContainer<?> pg = new PostgreSQLContainer<>("postgres:16-alpine");

    @Test
    void toutes_les_migrations_s_appliquent_depuis_zero() {
        var flyway = Flyway.configure().dataSource(pg.getJdbcUrl(), pg.getUsername(), pg.getPassword()).load();
        assertThat(flyway.migrate().success).isTrue();
        assertThat(flyway.validateWithResult().validationSuccessful).isTrue();
    }
}
```

SQL — ajout de `NOT NULL` en trois temps (PostgreSQL) :

```sql
SET lock_timeout = '2s';
ALTER TABLE commandes ADD CONSTRAINT commandes_client_nn CHECK (client_id IS NOT NULL) NOT VALID;
ALTER TABLE commandes VALIDATE CONSTRAINT commandes_client_nn;   -- non bloquant pour lectures/écritures
ALTER TABLE commandes ALTER COLUMN client_id SET NOT NULL;       -- instantané grâce à la contrainte validée
ALTER TABLE commandes DROP CONSTRAINT commandes_client_nn;
```

CI — linter Squawk sur les nouvelles migrations :

```bash
git diff --name-only origin/main -- 'src/main/resources/db/migration/*.sql' | xargs -r squawk
```

## 7. Intégration CI

- PR : linter **bloquant** ; application depuis zéro et depuis la version de prod ; tests d'intégration.
- Avant release : répétition à volumétrie pour les migrations signalées comme lourdes.
- Déploiement : Expand avant le code, Contract dans une release ultérieure.

## 8. Définition de « fini »

- Chaque migration passe le linter et s'applique dans les deux scénarios.
- Les migrations cassantes sont découpées en Expand / Migrate / Contract.
- Durées mesurées à volumétrie pour les tables volumineuses.

## 9. Pièges

- Renommer une colonne en une seule migration pendant un rolling update.
- Créer un index sans `CONCURRENTLY` sur une grande table.
- Backfill en une seule transaction géante.
- Tester les migrations sur H2.
- Faire le Contract dans la même release que l'Expand.

## 10. Dosage par profil

- **Startup** : test d'application sur moteur réel + linter + discipline Expand & Contract.
- **Scale-up** : + pgroll ou outils en ligne, compatibilité N-1 automatisée, répétitions à volumétrie.
- **Régulé** : + procédures de rollback approuvées, preuves des répétitions.
