# Budget webapp locale

Lancer depuis la racine du projet:

```powershell
python run_budget_webapp.py
```

Puis ouvrir:

```text
http://127.0.0.1:5055
```

La base locale est creee dans `webapp/budget_app.sqlite3`. Elle contient tes donnees et ne doit pas etre publiee.

Aucun compte utilisateur n'est cree en dur dans le code. Sur une base neuve, passe par `Inscription`. Si une ancienne base contient deja des lignes budgetaires avec `user_id=1`, la premiere inscription locale les recuperera naturellement.

Les recurrences sont des modeles. Elles ne se declenchent pas seules: depuis la page Recurrences, clique sur `Ajouter au mois` pour creer une vraie transaction.

Pour repartir d'une base locale vide:

```powershell
python -m webapp.seed --reset
```

Pour passer plus tard a Postgres, renseigner `BUDGET_DATABASE_URL` avant le lancement.
