# Soldeo

Soldeo est une webapp locale de budget personnel. L'objectif est simple: suivre les comptes, les transactions, les budgets prevus, les revenus, les sorties et les dashboards sans dependre d'un tableur.

Nom de branche conseille:

```bash
feature/soldeo-budget-app
```

## Fonctionnalites

- Accueil public avec presentation du produit, plans, dark mode et responsive mobile.
- Connexion et inscription utilisateur.
- Donnees separees par utilisateur.
- Dashboard mensuel avec revenus, depenses, solde du mois, taux d'epargne, scores, alertes et budget vs reel.
- Dashboard total avec revenus, sorties, categories, evolution annuelle et analyse cliquable des depenses par categorie.
- Transactions manuelles avec ajout rapide.
- Recurrences utilisees comme modeles a ajouter au mois choisi.
- Comptes avec solde initial, solde actuel calcule, virements internes, ajout, modification et suppression.
- Categories de depense et de revenu modifiables.
- Budgets prevus pour les depenses et pour les entrees.

## Lancement local

Depuis la racine du projet:

```powershell
python run_budget_webapp.py
```

Puis ouvrir:

```text
http://127.0.0.1:5055
```

## Installation

Installer les dependances:

```powershell
pip install -r requirements-webapp.txt
```

## Donnees privees

La base locale est creee ici:

```text
webapp/budget_app.sqlite3
```

Elle contient les vraies donnees budgetaires et ne doit pas etre publiee.

Le fichier `budget_config.py` peut aussi contenir des donnees personnelles si tu l'utilises pour generer le workbook Excel. Il est ignore par Git dans ce projet.

Pour initialiser un environnement partageable sans donnees privees:

```powershell
Copy-Item budget_config.example.py budget_config.py
```

## Base neuve

Sur une base neuve, l'app ne cree pas d'utilisateur en dur. Il faut passer par `Inscription`.

Pour repartir d'une base locale vide:

```powershell
python -m webapp.seed --reset
```

## Recurrences

Les recurrences sont des modeles. Elles ne se declenchent pas toutes seules. Depuis la page `Recurrences`, clique sur `Ajouter au mois` pour creer une vraie transaction.

## Postgres

Par defaut, l'app utilise SQLite. Pour passer plus tard a Postgres, renseigner `BUDGET_DATABASE_URL` avant le lancement.

Exemple:

```powershell
$env:BUDGET_DATABASE_URL="postgresql+psycopg://user:password@localhost:5432/soldeo"
python run_budget_webapp.py
```
