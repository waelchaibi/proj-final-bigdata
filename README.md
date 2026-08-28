# Prix de l'immobilier au m² dans l'Hérault

Projet final IPSSI — Mastère Dév, Data & IA 4ᵉ année, module MIA4 (MongoDB).

Back-end FastAPI adossé à MongoDB, alimenté par les Demandes de Valeurs Foncières (DVF) du département 34.

Le dépôt contient tout le projet : base + import, API REST (CRUD et agrégations),
front minimal (tableau, graphiques, carte Leaflet).

## Sujet

Combien coûte un mètre carré dans l'Hérault, commune par commune, et comment ce prix évolue-t-il dans le temps ?

Les trois questions métier (formulées **avant** les pipelines) :

1. Quel est le prix moyen au m² par commune dans l'Hérault en 2024 ?
2. Quelles sont les 10 communes les plus chères de l'Hérault en prix moyen au m² (avec un volume minimal de ventes) ?
3. Quelle est l'évolution mensuelle du prix moyen au m² dans l'Hérault ?

## Source des données

| | |
| --- | --- |
| Jeu | Demandes de Valeurs Foncières géolocalisées (Étalab / data.gouv.fr) |
| Fichier | Département 34, millésime 2024 |
| URL | https://files.data.gouv.fr/geo-dvf/latest/csv/2024/departements/34.csv.gz |
| Licence | Licence Ouverte / Open Licence v2.0 |
| Volume brut | 69 651 lignes CSV — 29 565 `id_mutation` distincts — **19 013** ventes résidentielles conservées, 329 communes |

Le CSV **n'est pas** versionné dans Git. L'import le télécharge dans `data/` (gitignored).

## Démarrage

Prérequis : Docker Desktop.

```bash
cp .env.example .env
docker compose up -d --build
```

Attendre que MongoDB soit healthy, puis importer :

```bash
docker compose run --rm api python /db/import_dvf.py
```

Mesurer les index (écrit `rapport/captures/explain_*.json`) :

```bash
docker compose run --rm api python /db/explain_indexes.py
```

Vérifications :

```bash
curl http://localhost:8000/health
curl http://localhost:8000/agg/price-by-commune
curl http://localhost:8000/agg/top-expensive-communes
curl http://localhost:8000/agg/price-evolution
```

- Front : http://localhost:3000
- API / OpenAPI : http://localhost:8000/docs
- MongoDB (hôte) : `localhost:27019` — le port 27017 est souvent déjà pris par le MongoDB des TP du cours. L'API parle à Mongo via le réseau Docker (`mongo:27017`), pas via ce port.

Pour tout reconstruire depuis zéro (volume Mongo vidé) :

```bash
docker compose down -v
docker compose up -d --build
docker compose run --rm api python /db/import_dvf.py
docker compose run --rm api python /db/explain_indexes.py
```

## Variables d'environnement

Copier `.env.example` → `.env`. Le fichier `.env` est dans `.gitignore` et ne doit jamais être commité.

| Variable | Rôle |
| --- | --- |
| `MONGO_ROOT_USERNAME` / `MONGO_ROOT_PASSWORD` | Compte root du conteneur (init uniquement) |
| `MONGO_APP_USERNAME` / `MONGO_APP_PASSWORD` | Utilisateur applicatif `readWrite` sur `immo` seulement |
| `MONGO_APP_DB` | Nom de la base (`immo`) |
| `MONGO_URI` | URI FastAPI — **utilisateur applicatif, pas root** |
| `CORS_ORIGINS` | Origines autorisées (frontend sur `:3000`) |
| `API_PORT` / `WEB_PORT` | Ports publiés |

`.env.example` contient uniquement le placeholder `changeme`.

## Procédure d'import

Script : [`db/import_dvf.py`](db/import_dvf.py)

1. Télécharge le `.csv.gz` officiel dans `data/` s'il est absent.
2. Parse le CSV, inspecte la répétition de `id_mutation`.
3. Regroupe les lignes par `id_mutation` (une vente = un document).
4. Filtre : `nature_mutation = Vente`, au moins un local Maison/Appartement, surfaces et prix cohérents, `prix_m2` entre 200 et 15 000 € (élargissement automatique si le volume passe sous 10 000 documents).
5. Insère les collections `mutations` et `communes`.
6. Écrit [`rapport/captures/import_stats.json`](rapport/captures/import_stats.json) (inspection `id_mutation` + écart naïf vs correct).

## Problème `id_mutation`

Dans DVF, **une mutation (une vente notariale) s'étale sur plusieurs lignes** dès qu'elle porte sur plusieurs lots, parcelles ou locaux. Le champ `valeur_fonciere` est en général **le prix total de la vente, répété sur chaque ligne**.

Conséquence : une moyenne naïve

```text
prix_m2_ligne = valeur_fonciere / surface_reelle_bati
moyenne sur toutes les lignes Maison/Appartement
```

est fausse pour deux raisons :

- la même vente est comptée plusieurs fois ;
- le prix **total** est divisé par la surface **d'un seul** lot, ce qui gonfle le €/m².

**Traitement retenu** : 1 document MongoDB = 1 `id_mutation`.

- `valeur_fonciere` prise **une seule fois** ;
- `surface_totale_bati` = somme des surfaces des locaux `Maison` et `Appartement` ;
- `prix_m2 = valeur_fonciere / surface_totale_bati`.

Les chiffres mesurés sur l'import 2024 (voir aussi `rapport/captures/import_stats.json`) :

| | |
| --- | --- |
| Lignes CSV | 69 651 |
| Mutations distinctes | 29 565 |
| Mutations sur plusieurs lignes | 17 698 (**59,9 %**) |
| Maximum de lignes pour une même vente | 329 |
| Moyenne naïve (par ligne) | **3 589,9 €/m²** (21 431 lignes) |
| Moyenne correcte (par mutation) | **3 207,7 €/m²** (19 013 ventes) |
| Écart | **+11,9 %** si on ne groupe pas |

C'est le piège de comptage du brief (bonus B1) : le pipeline naïf et le pipeline correct sont tous les deux calculés à l'import.

## Collections et modélisation

### `mutations` — 1 document = 1 vente réelle

`_id` = `id_mutation`.

| Champ | Rôle |
| --- | --- |
| `date_mutation` | Date de l'acte (ISODate) |
| `valeur_fonciere` | Prix total, une seule fois |
| `code_commune` / `nom_commune` | INSEE + libellé (nom dénormalisé pour l'affichage) |
| `surface_totale_bati`, `prix_m2`, `type_principal` | Pré-calculés après groupement |
| `locaux[]` | Lots/parcelles **embarqués** |
| `location` | GeoJSON `Point` — indexé en `2dsphere` pour le `$near` de la carte |

**Pourquoi embarquer `locaux` ?** Cardinalité faible (quelques lots par vente), toujours lus avec la mutation, pas de cycle de vie indépendant. Limite BSON 16 Mo largement hors de portée.

### `communes` — référentiel

`_id` = code INSEE. Contient `nom_commune`, `code_departement`, `nb_mutations`, `centroid` (moyenne des points des ventes, pour une future carte agrégée).

**Pourquoi référencer plutôt que tout embarquer ?** ~300 communes vs des dizaines de milliers de mutations. Le centroïde communal n'appartient pas à une vente. Sans cette collection, un `$lookup` serait artificiel.

**`$lookup` :** agrégation « prix par commune » joint `mutations.code_commune` → `communes._id` pour récupérer le nom officiel et le `centroid`. C'est une vraie jointure métier (carte choroplèthe), pas une jointure de démonstration.

Ce qui ferait changer d'avis : extraire `locaux` si on les interrogeait isolément ; fusionner `communes` dans chaque mutation si le référentiel n'avait aucun attribut propre.

## Agrégations

Pipelines Python : [`api/pipelines.py`](api/pipelines.py) (utilisés par l'API).
Copie mongosh : [`db/aggregations.js`](db/aggregations.js).

| Question | Route | Étapes clés |
| --- | --- | --- |
| Prix moyen au m² par commune | `GET /agg/price-by-commune` | `$match` → `$group` → **`$lookup` communes** → `$project` |
| Top 10 communes les plus chères | `GET /agg/top-expensive-communes` | idem + `$match` volume ≥ 20 + `$sort` + `$limit` |
| Évolution mensuelle | `GET /agg/price-evolution` | `$match` → `$group` par année/mois → `$sort` |

Le volume minimal de 20 ventes (question 2) évite de classer une commune « la plus chère » sur deux transactions atypiques. Paramétrable : `?min_mutations=20&limit=10`.

Réponse JSON stable pour le frontend :

```json
{
  "question": "…",
  "unite": "EUR/m2",
  "count": 12,
  "results": [
    {
      "code_commune": "34172",
      "nom_commune": "Montpellier",
      "prix_m2_moyen": 3210.5,
      "nb_mutations": 1200,
      "centroid": { "type": "Point", "coordinates": [3.87, 43.61] }
    }
  ]
}
```

## Indexes

Un index = une requête réelle. Pas d'index « au cas où ».

| Index | Requête servie |
| --- | --- |
| `{ code_commune: 1 }` (`idx_code_commune`) | `GET /mutations?code_commune=34172` et filtres par commune |
| `{ date_mutation: 1 }` (`idx_date_mutation`) | `GET /agg/price-evolution` |
| `{ location: "2dsphere" }` (`idx_location_2dsphere`) | `GET /mutations/near` — la carte Leaflet. **Obligatoire** : sans lui, `$near` renvoie une erreur, ce n'est pas un index « au cas où » |

### explain() avant / après

Requête mesurée : `db.mutations.find({ code_commune: "34172" })` (Montpellier).

Les captures brutes sont dans `rapport/captures/` après exécution de `db/explain_indexes.py` :

| Fichier | Contenu |
| --- | --- |
| `explain_before.json` | COLLSCAN, `totalDocsExamined` élevé |
| `explain_after.json` | IXSCAN, `totalDocsExamined` réduit |
| `explain_comparison.json` | Synthèse avant/après |

Chiffres mesurés (Montpellier, 4 109 ventes) :

| | Stage | nReturned | totalDocsExamined | totalKeysExamined | temps |
| --- | --- | --- | --- | --- | --- |
| **Avant** | COLLSCAN | 4 109 | **19 013** | 0 | 5 ms |
| **Après** | FETCH → IXSCAN | 4 109 | **4 109** | 4 109 | 3 ms |

L'index évite d'examiner 14 904 documents inutiles. Captures brutes : `rapport/captures/explain_*.json`.

## Sécurité

- Authentification MongoDB activée (compte root du conteneur).
- Utilisateur applicatif créé au premier boot par [`db/01-init-app-user.sh`](db/01-init-app-user.sh) (version mongosh documentaire : [`db/01-init-app-user.js`](db/01-init-app-user.js)) : rôle `readWrite` **uniquement** sur la base `immo`. Identifiants lus depuis l'environnement, pas depuis Git.
- FastAPI se connecte avec `MONGO_URI` (user `immo_app`), **pas** avec root.
- `.env` ignoré ; `.env.example` commité.
- Contrôle : `git log -p | grep -i "mongodb://"` ne doit renvoyer aucun identifiant réel.

Le script d'init ne s'exécute **que** si le volume `mongo-data` est vide. Après un changement d'utilisateur : `docker compose down -v`.

## Routes API

| Méthode | Route | Rôle |
| --- | --- | --- |
| GET | `/health` | Ping Mongo + volumétrie |
| GET | `/agg/price-by-commune` | Q1 — alimente la carte |
| GET | `/agg/top-expensive-communes` | Q2 — alimente le tableau et l'histogramme |
| GET | `/agg/price-evolution` | Q3 — alimente la courbe |
| GET | `/mutations` | Liste paginée, filtre `code_commune` |
| GET | `/mutations/near` | `$near` : ventes autour d'un point (`lng`, `lat`, `rayon_m`) |
| GET | `/mutations/{id}` | Détail d'une vente |
| POST | `/mutations` | Création — `201`, `409` si `id_mutation` existe déjà |
| PUT | `/mutations/{id}` | Mise à jour partielle — `200`, `404` sinon |
| DELETE | `/mutations/{id}` | Suppression — `204`, `404` sinon |
| GET | `/communes` · `/communes/{code}` | Référentiel commune |

Écriture : le corps est validé par Pydantic (`MutationCreate` / `MutationUpdate`) et
`prix_m2` est **recalculé côté serveur** à chaque POST/PUT — le front ne peut pas
envoyer un prix au m² incohérent avec la valeur et la surface.

CORS est ouvert sur `http://localhost:3000` (variable `CORS_ORIGINS`).

## Frontend

Trois fichiers servis par nginx, sans framework ni build :
[`web/index.html`](web/index.html) (structure), [`web/style.css`](web/style.css) (mise en forme),
[`web/script.js`](web/script.js) (appels API, graphiques, carte, CRUD). Leaflet et Chart.js
viennent d'un CDN.

| Bloc | Route consommée |
| --- | --- |
| Tableau + histogramme des 10 communes les plus chères | `GET /agg/top-expensive-communes` |
| Courbe d'évolution mensuelle | `GET /agg/price-evolution` |
| Carte Leaflet — un cercle par commune (centroïde du `$lookup`) | `GET /agg/price-by-commune` |
| **Clic sur la carte** → ventes dans le rayon choisi | `GET /mutations/near` (`$near` + `2dsphere`) |
| Formulaire CRUD + table des 10 dernières mutations | `POST` / `PUT` / `DELETE /mutations` |

## Répartition du travail

| Membre 1 — données & back-end | Membre 2 — API d'écriture & front |
| --- | --- |
| Dataset DVF, import reproductible | Frontend `web/index.html` (tableau, graphiques, carte Leaflet) |
| Modélisation `mutations` / `communes`, `$lookup` | Intégration des routes `/agg/*` dans l'UI |
| Problème `id_mutation` et nettoyage | CRUD d'écriture POST / PUT / DELETE |
| 3 agrégations métier | Route `/mutations/near` + index `2dsphere` |
| Indexes `code_commune` / `date_mutation` + captures `explain()` | README « démo » et rapport PDF |
| Auth MongoDB, secrets hors Git | |

Chaque membre présente son périmètre au passage de validation.

## Rapport

[`rapport/RAPPORT.pdf`](rapport/RAPPORT.pdf) — 4 pages, les cinq chapitres du modèle.
Source : [`rapport/rapport.html`](rapport/rapport.html), régénéré par

```bash
cd rapport && google-chrome --headless --no-pdf-header-footer --print-to-pdf=RAPPORT.pdf rapport.html
```

## Structure

```
docker-compose.yml          mongo + api + web
.env.example
db/
  01-init-app-user.sh       user applicatif (exécuté au 1er boot)
  01-init-app-user.js       même logique, version mongosh documentaire
  import_dvf.py             download + groupement + insert
  aggregations.js           pipelines mongosh
  indexes.js
  explain_indexes.py        captures before/after
api/                        FastAPI
web/index.html              front : structure de la page
web/style.css               front : mise en forme
web/script.js               front : appels API, graphiques, carte, CRUD
rapport/RAPPORT.pdf         rapport final (source : rapport.html)
rapport/captures/           import_stats + explain() + captures du front
```
