# Dictionnaire de données : Client 360

*Tâche 1.3 · décembre 2026*

Les données sont **entièrement synthétiques**, produites par [`data_generator/generate.py`](../data_generator/generate.py). Aucun jeu public n'est réutilisé : on évite ainsi toute question de licence, et on contrôle exactement les défauts injectés. La structure s'inspire d'un e-commerce de beauté classique.

## Vue d'ensemble des sources

| Source | Système d'origine | Identifiant client | Fréquence | Volume (6 mois, 3 000 personnes) |
| --- | --- | --- | --- | --- |
| `web_orders` | Site marchand | `web_account_id` (+ e-mail, téléphone) | 1 fichier par jour | ~8 800 lignes |
| `store_tickets` | Logiciel de caisse des 60 magasins | `loyalty_card_id` (vide si client anonyme) | 1 fichier par jour | ~16 400 lignes |
| `crm_customers` | CRM du programme de fidélité | `crm_customer_id` + `loyalty_card_id` | 1 fichier par jour (créations et mises à jour) | ~1 700 lignes |
| `web_sessions` | Outil d'analyse du site | `web_account_id` (si connecté), `anonymous_id` (cookie) | 1 fichier par jour | ~58 000 lignes |

**Arborescence des fichiers** (la même que dans Cloud Storage) :

```
data/output/<source>/date=AAAA-MM-JJ/<source>_AAAAMMJJ.csv
```

Tous les fichiers sont en CSV, UTF-8, séparateur virgule, avec une ligne d'en-tête. Une valeur vide signifie « non renseigné ».

**Comment les sources se relient.** Aucune clé commune n'existe entre les systèmes. Le site connaît l'e-mail et le téléphone, la caisse ne connaît que la carte de fidélité, et le CRM fait le pont entre la carte, l'e-mail et le téléphone. C'est ce pont qui permet le rapprochement des identités.

## `web_orders` : commandes en ligne

Une ligne par commande ou par retour.

| Colonne | Type | Description | Défaut possible |
| --- | --- | --- | --- |
| `order_id` | texte | Identifiant de la ligne (`WO-` vente, `WR-` retour) | Ligne en double |
| `transaction_type` | texte | `SALE` ou `RETURN` | |
| `original_order_id` | texte | Pour un retour, la commande d'origine | Retour arrivé 1 à 21 jours après |
| `web_account_id` | texte | Compte client sur le site | Deux comptes pour une même personne |
| `email` | texte | E-mail saisi à la commande | Majuscules, espaces, deuxième e-mail |
| `phone` | texte | Téléphone, format `+33612345678` | Change en cours de période |
| `first_name`, `last_name` | texte | Prénom et nom | |
| `shipping_postal_code` | texte | Code postal de livraison | Change avec l'adresse |
| `order_ts` | horodatage | Date et heure de la commande | |
| `items_count` | entier | Nombre d'articles | |
| `amount_eur` | décimal | Montant TTC en euros, négatif pour un retour | |

## `store_tickets` : tickets de caisse

Une ligne par ticket ou par retour.

| Colonne | Type | Description | Défaut possible |
| --- | --- | --- | --- |
| `ticket_id` | texte | Identifiant (`T-` vente, `R-` retour) | Ligne en double |
| `transaction_type` | texte | `SALE` ou `RETURN` | |
| `original_ticket_id` | texte | Pour un retour, le ticket d'origine | Retour arrivé 1 à 21 jours après |
| `store_id` | texte | Magasin, de `S01` à `S60` | |
| `loyalty_card_id` | texte | Carte de fidélité présentée, vide si client anonyme | Carte oubliée 15 % du temps |
| `ticket_ts` | horodatage | Date et heure du passage en caisse | |
| `items_count` | entier | Nombre d'articles | |
| `amount_eur` | décimal | Montant TTC en euros, négatif pour un retour | |
| `payment_method` | texte | `card`, `cash` ou `mobile` | |

## `crm_customers` : membres du programme de fidélité

Le premier fichier contient tous les membres existants. Les suivants ne contiennent que les créations et les mises à jour du jour : **la version la plus récente d'un membre est celle avec le `updated_at` le plus grand.**

| Colonne | Type | Description | Défaut possible |
| --- | --- | --- | --- |
| `crm_customer_id` | texte | Identifiant CRM | |
| `loyalty_card_id` | texte | Numéro de carte de fidélité | |
| `first_name`, `last_name` | texte | Prénom et nom | |
| `email` | texte | E-mail principal | |
| `phone` | texte | Téléphone, format `06 12 34 56 78` (différent du site) | Change en cours de période |
| `birth_date` | date | Date de naissance | |
| `address`, `postal_code`, `city` | texte | Adresse postale | Change en cours de période |
| `marketing_consent` | booléen | Accord pour recevoir des campagnes | |
| `created_at` | horodatage | Création de la fiche | |
| `updated_at` | horodatage | Dernière modification | |
| `erasure_requested_at` | horodatage | Date d'une demande d'effacement RGPD, vide sinon | Effacement à propager partout |

## `web_sessions` : navigation sur le site

Une ligne par visite.

| Colonne | Type | Description |
| --- | --- | --- |
| `session_id` | texte | Identifiant de la visite |
| `anonymous_id` | texte | Cookie du navigateur, présent même sans connexion |
| `web_account_id` | texte | Compte client si la personne est connectée, vide sinon |
| `session_start` | horodatage | Début de la visite |
| `device` | texte | `mobile`, `desktop` ou `tablet` |
| `pages_viewed` | entier | Nombre de pages vues |
| `order_id` | texte | Commande passée pendant la visite, vide sinon |

## Défauts injectés

| Défaut | Où le voir | Réglage | Valeur par défaut |
| --- | --- | --- | --- |
| 1a. E-mail en majuscules ou avec espaces | `web_orders.email` | `--email-variant-rate` | 15 % des commandes |
| 1b. Même client avec deux e-mails (et deux comptes web) | `web_orders` | `--second-email-rate` | 5 % des clients web |
| 2. Changement de téléphone et d'adresse | `crm_customers` (ligne de mise à jour), `web_orders` | `--contact-change-rate` | 5 % des personnes |
| 3. Retours arrivés plusieurs jours après la vente | `web_orders`, `store_tickets` | `--return-rate`, `--max-return-delay` | 8 % des achats, jusqu'à 21 jours |
| 4. Demande d'effacement RGPD | `crm_customers.erasure_requested_at` | `--erasure-count` | 5 demandes |
| Bonus. Lignes envoyées en double | toutes sauf le CRM | `--duplicate-rate` | 0,5 % des lignes |

Deux différences de format s'ajoutent sans être des défauts : le téléphone (`+33…` sur le site, `06 …` dans le CRM) et l'absence de carte pour les clients anonymes en magasin.

## Vérité terrain

Le dossier `data/truth/` n'est **jamais chargé dans BigQuery**. Il sert uniquement à évaluer le travail :

- `person_map.csv` : pour chaque identifiant (`web_account_id`, `loyalty_card_id`, `crm_customer_id`), la personne réelle `person_id`. On comparera le rapprochement de la phase 2 à ce fichier pour calculer le taux de bons rapprochements.
- `defects_log.csv` : la liste de chaque défaut injecté, avec la personne et la date concernées.
