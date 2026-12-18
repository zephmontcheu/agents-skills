# Conformité — PCI DSS v4.0.1 (données de cartes de paiement)

> Rôle de ce fichier : traduire PCI DSS en tâches techniques pour une application qui accepte, traite, stocke ou transmet des données de carte, et surtout montrer comment **réduire le périmètre**. PCI DSS est une norme contractuelle imposée par les réseaux de cartes via l'acquéreur, pas une loi ; la validation (SAQ ou audit QSA) dépend du niveau du marchand ou du prestataire. Toutes les exigences « datées » de la v4.0 sont **obligatoires depuis le 31 mars 2025**.

## Sommaire
1. Périmètre : ce qui est « dans le CDE »
2. Réduire le périmètre d'abord
3. Les 12 exigences → axes du skill
4. Exigences récentes à fort impact technique
5. Pages de paiement : 6.4.3 et 11.6.1 en détail
6. Tests imposés
7. Preuves que l'agent peut produire
8. Checklist PCI DSS

---

## 1. Périmètre : ce qui est « dans le CDE »

- **Données de titulaire** (CHD) : PAN (numéro de carte), nom, date d'expiration, code service.
- **Données d'authentification sensibles** (SAD) : piste magnétique complète, CVV/CVC, PIN — **interdites de stockage après autorisation**, même chiffrées.
- **Environnement des données de carte (CDE)** : tout système qui stocke, traite ou transmet CHD/SAD, **plus** les systèmes connectés ou qui peuvent affecter sa sécurité (IdP, CI/CD qui déploie, systèmes d'administration, journalisation…).

## 2. Réduire le périmètre d'abord

La mesure la plus efficace est de **ne jamais voir les numéros de carte** :
- **Champs de paiement hébergés** (iFrame / champs du prestataire) ou **page de paiement hébergée** (redirection) : le PAN est saisi directement chez le prestataire ; éligibilité possible au SAQ A — mais la page hôte reste une cible (§5).
- **Tokenisation** par le prestataire : l'application ne manipule que des jetons pour les paiements récurrents.
- **P2PE** pour les terminaux physiques.
- Segmentation réseau stricte entre le CDE et le reste, testée.
- Ne jamais journaliser de PAN ; détection de PAN dans les journaux et les stockages (exigence 12.10.7 : réagir à toute découverte de PAN hors des emplacements autorisés).

## 3. Les 12 exigences → axes du skill

| Exigence | Résumé | Axe / fichier |
|---|---|---|
| 1 | Contrôles de sécurité réseau (pare-feux, segmentation) | Axe 1 |
| 2 | Configurations sécurisées (pas de valeurs par défaut) | Axes 2 §2, 5 §2 |
| 3 | Protéger les données de compte stockées (minimisation, PAN illisible, gestion des clés) | Axe 6 |
| 4 | Chiffrement fort en transit sur les réseaux ouverts | Axe 6 §2 |
| 5 | Protection contre les logiciels malveillants (dont anti-phishing 5.4.1) | Axes 5, 7 |
| 6 | Développement et maintenance sécurisés (dont 6.4.2 WAF, 6.4.3 scripts) | Axes 2, 4, `cibles/web.md` |
| 7 | Restreindre l'accès au besoin d'en connaître | Axe 3 §8 |
| 8 | Identifier et authentifier (MFA pour tout accès au CDE) | Axe 3 |
| 9 | Accès physique | Hébergeur / hors skill |
| 10 | Journaliser et surveiller tous les accès | Axe 7 §2–§4 |
| 11 | Tester régulièrement (scans, pentests, détection de changement) | Axe 7, `methodes/tests-offensifs.md` |
| 12 | Politiques, gestion des risques, prestataires, réponse à incident | Axe 7 §8, §11 |

## 4. Exigences récentes à fort impact technique

(Exigences introduites par la v4.0 et obligatoires depuis le 31 mars 2025 ; vérifier l'intitulé exact dans la norme.)
- **3.5.1.1** : si des hachages servent à rendre le PAN illisible, ce sont des **hachages à clé** (HMAC) avec gestion de clés associée.
- **3.5.1.2** : le chiffrement au niveau disque seul ne suffit pas pour rendre le PAN illisible sur un support non amovible.
- **4.2.1.1** : inventaire des clés et certificats de confiance utilisés pour protéger le PAN en transit.
- **5.4.1** : mécanismes de détection et de protection contre le phishing.
- **6.3.2** : inventaire des logiciels sur mesure et des **composants tiers** qu'ils intègrent (SBOM).
- **6.4.2** : solution technique automatisée (WAF) devant les applications web publiques, en mode blocage ou alerte investiguée.
- **6.4.3** et **11.6.1** : scripts et en-têtes des pages de paiement (§5).
- **8.3.6** : mots de passe d'au moins 12 caractères (8 si le système ne le permet pas).
- **8.4.2** : **MFA pour tout accès au CDE** (pas seulement les accès distants).
- **8.5.1** : systèmes MFA configurés contre le rejeu et le contournement.
- **10.4.1.1** : revue **automatisée** des journaux.
- **11.3.1.1** et **11.3.1.2** : gestion de toutes les vulnérabilités (y compris non critiques) et scans internes **authentifiés**.
- **12.5.2** (+ **12.5.2.1** prestataires) : confirmation documentée du périmètre (annuelle ; semestrielle pour les prestataires).

## 5. Pages de paiement : 6.4.3 et 11.6.1 en détail

Les attaques par script (de type Magecart) compromettent un script exécuté dans le navigateur de l'acheteur et volent la saisie, invisibles pour les défenses serveur.

**6.4.3 — Scripts de la page de paiement** chargés et exécutés dans le navigateur :
- une méthode confirme que chaque script est **autorisé** ;
- une méthode garantit l'**intégrité** de chaque script ;
- un **inventaire** de tous les scripts est tenu, avec une **justification écrite** de leur nécessité.

Mise en œuvre : CSP stricte à nonces/hash qui n'autorise que les scripts inventoriés ; SRI pour les scripts statiques versionnés (SRI n'est pas adapté aux scripts tiers que l'éditeur modifie dynamiquement : auto-héberger une version figée ou surveiller) ; suppression de tout script non indispensable sur la page de paiement (analytics, chat, A/B testing) ; voir `cibles/web.md` §3 et §8.

**11.6.1 — Détection des modifications et altérations** :
- un mécanisme **détecte et alerte** le personnel en cas de modification non autorisée des **en-têtes HTTP de sécurité** et du **contenu des scripts** de la page de paiement **tels que reçus par le navigateur du consommateur** ;
- exécuté au moins **une fois par semaine** (ou à la fréquence définie par l'analyse de risque ciblée), idéalement en continu.

Mise en œuvre : rapports CSP + outil de surveillance côté client, ou contrôle synthétique (navigateur sans tête qui charge la page de paiement, calcule les empreintes des scripts et compare les en-têtes à une référence signée), alertes vers le SOC.

Précisions : ces exigences imposent l'inventaire, la justification, l'intégrité et l'alerte ; le **blocage actif** est un renforcement recommandé, pas une obligation. Pour les marchands en **SAQ A** (paiement entièrement externalisé via iFrame ou redirection), la mise à jour de début 2025 a retiré 6.4.3/11.6.1 du questionnaire mais exige de **confirmer que le site n'est pas vulnérable aux attaques par script** pouvant affecter le système e-commerce — en pratique, appliquer quand même CSP et surveillance sur la page qui héberge l'iFrame.

## 6. Tests imposés

| Test | Fréquence |
|---|---|
| Scans de vulnérabilités internes (authentifiés) | Au moins trimestriels et après changement significatif |
| Scans externes par un ASV approuvé | Au moins trimestriels et après changement significatif |
| Tests d'intrusion internes et externes (méthodologie documentée, couche applicative et réseau) | Au moins annuels et après changement significatif |
| Tests de segmentation | Annuels (marchands), tous les 6 mois (prestataires) |
| Détection de changement des pages de paiement (11.6.1) | Au moins hebdomadaire |
| Revue des journaux | Quotidienne, automatisée |

## 7. Preuves que l'agent peut produire

- Diagramme du CDE et des flux de données de carte, justification du périmètre.
- Inventaire des scripts de la page de paiement avec justification et méthode d'intégrité ; configuration CSP ; preuves d'alerte 11.6.1.
- Inventaire des composants (SBOM) des logiciels sur mesure.
- Preuve de MFA pour tout accès au CDE, politique de mots de passe.
- Rapports de scans (internes authentifiés, ASV) et de pentests, avec correctifs.
- Configuration du WAF (6.4.2) et de la journalisation/revue automatisée.

## 8. Checklist PCI DSS

- [ ] Périmètre minimisé : champs/page de paiement hébergés, tokenisation, aucun PAN ni SAD dans les systèmes de l'application
- [ ] Recherche automatique de PAN dans les journaux, bases et stockages
- [ ] Page de paiement : inventaire et justification des scripts, CSP stricte, intégrité (6.4.3)
- [ ] Détection hebdomadaire (ou continue) des modifications de scripts et d'en-têtes avec alerte (11.6.1)
- [ ] WAF devant les applications web publiques (6.4.2)
- [ ] MFA résistante au rejeu pour tout accès au CDE ; mots de passe ≥ 12 caractères
- [ ] Si PAN stocké : rendu illisible (chiffrement champ ou HMAC à clé), clés gérées en KMS/HSM, disque seul insuffisant
- [ ] Scans trimestriels (internes authentifiés + ASV), pentest annuel, tests de segmentation
- [ ] Journalisation de tous les accès au CDE et revue automatisée
