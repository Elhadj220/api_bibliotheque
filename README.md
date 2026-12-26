# API Bibliothèque

API REST de gestion de bibliothèque : catalogue (auteurs, livres, tags), emprunts, profils lecteurs et authentification JWT. Construite avec Django 5.2 et Django REST Framework, documentée en OpenAPI.

![CI](https://github.com/Elhadj220/api_bibliotheque/actions/workflows/ci.yml/badge.svg)

## Points techniques

- **Emprunts sans double réservation.** La disponibilité est réservée par un `UPDATE` conditionnel dans une transaction : deux requêtes simultanées ne peuvent pas emprunter le même livre. Toute la règle est isolée dans [`api/services.py`](api/services.py).
- **Droits par propriétaire.** Lecture publique ; seuls le créateur d'une fiche ou un administrateur peuvent la modifier. Chacun ne voit que ses propres emprunts.
- **Authentification JWT** avec rotation et liste noire des jetons de rafraîchissement, et limite de 10 tentatives de connexion par minute.
- **Recherche, filtres, tri et pagination** sur les listes.
- **33 tests automatisés**, exécutés en CI sur SQLite et PostgreSQL.

## Démarrage

Prérequis : Python 3.13.

```bash
git clone https://github.com/Elhadj220/api_bibliotheque.git
cd api_bibliotheque
python -m venv venv
source venv/bin/activate        # Windows : venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_data      # données de démonstration
python manage.py runserver
```

| Adresse | Contenu |
|---|---|
| http://127.0.0.1:8000/api/docs/ | Documentation Swagger interactive |
| http://127.0.0.1:8000/api/redoc/ | Documentation ReDoc |
| http://127.0.0.1:8000/admin/ | Administration Django |

En développement, `seed_data` crée les comptes `admin` / `Admin1234!` et `lecteur` / `Lecteur1234!`. Avec `DEBUG=False`, ces mots de passe publics ne sont jamais utilisés : il faut fournir `DEMO_ADMIN_PASSWORD` et `DEMO_LECTEUR_PASSWORD`.

## Exemple

```bash
# Obtenir un jeton
curl -X POST http://127.0.0.1:8000/api/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "lecteur", "password": "Lecteur1234!"}'

# Emprunter le livre 1 (14 jours par défaut)
curl -X POST http://127.0.0.1:8000/api/livres/1/emprunter/ \
  -H "Authorization: Bearer <access>"
```

## Endpoints

| Méthode | URL | Description | Accès |
|---|---|---|---|
| POST | `/api/auth/register/` | Créer un compte | Public |
| POST | `/api/auth/token/` | Obtenir les jetons | Public |
| POST | `/api/auth/token/refresh/` | Rafraîchir le jeton d'accès | Public |
| POST | `/api/auth/token/blacklist/` | Révoquer un jeton de rafraîchissement | Public |
| GET, PUT, PATCH | `/api/auth/me/` | Mon compte | Connecté |
| GET, POST | `/api/auteurs/`, `/api/livres/` | Lister, créer | Lecture publique, création connectée |
| GET, PUT, PATCH, DELETE | `/api/auteurs/{id}/`, `/api/livres/{id}/` | Consulter, modifier, supprimer | Écriture : créateur ou admin |
| GET | `/api/auteurs/{id}/livres/` | Livres d'un auteur | Public |
| GET | `/api/auteurs/stats/` | Statistiques du catalogue | Public |
| GET | `/api/livres/disponibles/` | Livres disponibles | Public |
| POST | `/api/livres/{id}/emprunter/` | Emprunter (`date_retour_prevue` facultative) | Connecté |
| POST | `/api/livres/{id}/rendre/` | Rendre | Emprunteur |
| GET, POST | `/api/emprunts/` | Mes emprunts (admin : tous) | Connecté |
| GET, POST | `/api/tags/` | Tags | Écriture : admin |
| GET, PUT, PATCH | `/api/profil/` | Mon profil lecteur | Connecté |
| POST, DELETE | `/api/profil/favoris/{livre_id}/` | Ajouter, retirer un favori | Connecté |

Filtres des livres : `categorie`, `disponible`, `annee_min`, `annee_max`, `titre`, `auteur_nom`, `tag`, `search`, `ordering`, `page`, `size`.

## Architecture

```
api/
├── models.py        Auteur, Tag, Livre, Emprunt, ProfilLecteur
├── services.py      Règles d'emprunt et de restitution (transactions)
├── serializers.py   Validation (ISBN, dates, mots de passe)
├── views.py         ViewSets et vues
├── permissions.py   Droits par propriétaire
├── filters.py       Filtres
├── tests.py
└── management/commands/seed_data.py
bibliotheque_project/   Configuration Django
```

## Tests

```bash
python manage.py test api
```

## Configuration et déploiement

| Variable | Rôle | Défaut |
|---|---|---|
| `SECRET_KEY` | Clé Django, obligatoire si `DEBUG=False` | clé de développement |
| `DEBUG` | Mode debug | `True` en local, `False` sur Render |
| `ALLOWED_HOSTS` | Domaines autorisés, séparés par des virgules | `localhost,127.0.0.1` |
| `DATABASE_URL` | URL PostgreSQL | SQLite local |
| `SEED_DEMO_DATA` | Charger les données de démonstration au build | `false` |

Sur Render : *Build Command* `./build.sh`, *Start Command* `gunicorn bibliotheque_project.wsgi`, et une base PostgreSQL reliée par `DATABASE_URL`.

## Licence

[MIT](LICENSE)
