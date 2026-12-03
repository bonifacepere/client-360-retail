# Client 360 : reconnaître le même client sur le site, en magasin et dans le CRM

Projet portfolio Data Engineer / Analytics Engineer sur GCP (BigQuery, dbt, Airflow, Power BI).

Une enseigne de beauté fictive a trois systèmes et trois identifiants clients. Ce projet construit une vue client unique, les segments RFM et le taux de réachat, avec des données personnelles traitées conformément au RGPD.

## Documentation

- [Note de cadrage](docs/01_note_de_cadrage.md)
- [Dictionnaire de données](docs/02_dictionnaire_donnees.md)
- [Générateur de données](data_generator/README.md)

## Arborescence

```
data_generator/   script Python de génération des données synthétiques
dbt/              modèles dbt (staging, rapprochement, marts) et tests
airflow/          DAG quotidien et Docker Compose
docs/             cadrage, dictionnaire de données, architecture
```

## Avancement

- [x] Phase 1 · Tâche 1.1 : note de cadrage
- [x] Phase 1 · Tâche 1.2 : environnement GCP et dbt
- [x] Phase 1 · Tâche 1.3 : dictionnaire et génération des données
- [ ] Phase 1 · Tâche 1.4 : schéma d'architecture
- [ ] Phase 2 : ingestion et modélisation
- [ ] Phase 3 : qualité, RGPD, automatisation
- [ ] Phase 4 : tableau de bord et présentation
