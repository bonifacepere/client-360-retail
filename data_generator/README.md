# Générateur de données

Produit les fichiers sources quotidiens du projet, avec les défauts du cahier des charges. Le détail des colonnes est dans le [dictionnaire de données](../docs/02_dictionnaire_donnees.md).

## Lancer le générateur

Depuis la racine du repo, dans l'environnement conda du projet :

```
conda activate client360
pip install -r data_generator/requirements.txt
python data_generator/generate.py
```

Résultat : environ 730 fichiers CSV dans `data/output/` (6 mois, 4 sources), et la vérité terrain dans `data/truth/`. Le dossier `data/` est ignoré par git : on ne versionne pas les données, seulement le script qui les produit.

## Options utiles

```
python data_generator/generate.py --help
python data_generator/generate.py --days 30 --n-persons 500
python data_generator/generate.py --email-variant-rate 0.3 --erasure-count 10
```

**Même graine (`--seed`), mêmes données.** C'est indispensable pour que deux exécutions donnent exactement le même résultat, et donc pour pouvoir comparer.

**Pourquoi 6 mois par défaut ?** La question métier 4 mesure le réachat à 90 jours. Avec seulement 30 jours de données, on ne pourrait pas la calculer.
