# Note de cadrage : Client 360

*Projet portfolio Data Engineer · décembre 2026*

## 1. Contexte et problème

**Contexte.** Une enseigne de beauté fictive vend par trois canaux : un site marchand, 60 magasins et un programme de fidélité géré dans un CRM. Chaque système identifie le client à sa manière : un compte web, un ticket de caisse, une carte de fidélité.

**Problème.** L'enseigne ne sait pas qu'un acheteur en ligne et un porteur de carte sont la même personne. Conséquences :

- Les clients sont comptés plusieurs fois, et chaque équipe sort un nombre de clients différent.
- La segmentation est faussée : un client fidèle sur deux canaux apparaît comme deux clients occasionnels.
- Le réachat et la valeur d'un client sont sous-estimés, donc les campagnes sont mal ciblées.

**Objectif du projet.** Construire une vue client unique : chaque personne réelle apparaît une seule fois, avec tous ses achats, quel que soit le canal.

## 2. Utilisatrice et besoin

**Utilisatrice principale : la directrice de la relation client.** Elle veut une analyse complète de chaque client pour cibler ses campagnes et mesurer le réachat, avec un seul chiffre partagé par toutes les équipes.

**Utilisateurs secondaires :** l'équipe marketing (export des segments pour les campagnes) et le délégué à la protection des données (respect du consentement et des demandes d'effacement).

## 3. Questions métier et indicateurs de succès

**Questions métier**

1. Combien de clients uniques a-t-on réellement, une fois les doublons fusionnés ?
2. Quelle part des clients achète sur les deux canaux, et ces clients dépensent-ils plus ?
3. Quels segments ressortent selon la récence, la fréquence et le montant des achats (RFM) ?
4. Quel est le taux de réachat à 90 jours, par canal de premier achat ?

**Indicateurs de succès**

| Indicateur | Définition | Répond à |
| --- | --- | --- |
| Taux de rapprochement des identités | Part des enregistrements sources rattachés au bon client unique, mesurée contre une vérité terrain | Question 1 |
| Part de clients omnicanaux | Clients ayant acheté en ligne et en magasin / clients actifs | Question 2 |
| Taux de réachat à 90 jours | Clients ayant réacheté dans les 90 jours suivant leur premier achat / nouveaux clients | Question 4 |
| Nombre unique de clients actifs | Un seul chiffre, calculé une fois, utilisé par toutes les équipes | Questions 1 et 3 |

## 4. Périmètre

| Dans le périmètre | Hors périmètre |
| --- | --- |
| Génération de données synthétiques avec défauts volontaires | Machine learning (scoring, prédiction) |
| Ingestion quotidienne dans Cloud Storage puis BigQuery | Traitement en temps réel |
| Nettoyage et rapprochement des identités avec dbt | Calcul de la valeur vie client (LTV), prévu pour une version 2 |
| Segmentation RFM et taux de réachat | Envoi réel des campagnes marketing |
| Tests de qualité et conformité RGPD | Données réelles de clients |
| Automatisation avec Airflow et GitHub Actions | Application web ou API |
| Tableau de bord Power BI et table d'export campagnes | |

## 5. Risques et parades

| Risque | Conséquence | Parade |
| --- | --- | --- |
| Faux rapprochement : deux personnes différentes fusionnées | Chiffres faux, campagne envoyée à la mauvaise personne | Règles de la plus sûre à la moins sûre, mesure contre la vérité terrain, seuil d'erreur accepté fixé à l'avance |
| Fuite de données personnelles | Non-conformité RGPD | Pseudonymisation dans les couches d'analyse, accès restreint aux couches brutes |
| Demande d'effacement mal propagée | Client toujours présent dans un tableau ou un export | Procédure d'effacement automatisée et testée sur toutes les couches |
| Dépassement des coûts GCP | Facture inattendue | Alerte de budget, petits volumes, requêtes sur des tables partitionnées |
