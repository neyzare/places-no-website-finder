# places-no-website-finder

CLI Python qui liste les restaurants de Paris (75001 à 75020) sans vrai site web, via l'API officielle
Google Places (New), et les exporte dans un fichier Excel de prospection.

Un restaurant est retenu si son site est :

| statut_site     | signification                                                          |
|-----------------|------------------------------------------------------------------------|
| `AUCUN`         | aucun `websiteUri` sur la fiche Google                                 |
| `RESEAU_SOCIAL` | Facebook, Instagram, TikTok, Linktree...                               |
| `PLATEFORME`    | TheFork, Zenchef, Uber Eats, Deliveroo, Just Eat, business.site...     |
| `SITE_MORT`     | vrai domaine mais injoignable ou en erreur (option `--check-sites`)    |

Les `SITE_OK` sont comptés dans les stats mais pas exportés. Les listes de domaines se modifient
dans `restaurants_sans_site/config.py` (`SOCIAL_DOMAINS`, `PLATFORM_DOMAINS`).

## Installation

Prérequis : [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/neyzare/places-no-website-finder.git
cd places-no-website-finder
uv sync
```

## Clé API

1. Dans Google Cloud Console, activer **Places API (New)** sur un projet avec facturation.
2. Créer une clé API, la restreindre à Places API (New).
3. `cp .env.example .env` puis renseigner `GOOGLE_PLACES_API_KEY=...`

`.env` est ignoré par git, ne jamais le commiter.

## Utilisation

```sh
# Estimer le coût sans aucun appel API
uv run restaurants-sans-site --dry-run --arrondissement 11

# Passe gratuite uniquement (SKU IDs Only) : explore la grille et donne le coût exact
uv run restaurants-sans-site --explore-only --arrondissement 11

# Run réel sur un arrondissement, avec plafond de budget
uv run restaurants-sans-site --arrondissement 11 --max-requests 300

# Tout Paris, avec vérification des sites (HEAD/GET, timeout 5 s)
uv run restaurants-sans-site --check-sites --max-requests 3000
```

Le fichier est écrit dans `output/restaurants-sans-site-AAAA-MM-JJ.xlsx` :

- onglet **Restaurants**, trié par arrondissement puis nombre d'avis décroissant (les mieux notés
  sont les meilleurs prospects), avec filtres et liens Google Maps cliquables ;
- onglet **Stats** : total, répartition par statut et par arrondissement.

Options : `--cache data/cache.db` (base SQLite), `-o fichier.xlsx`, `-v` (logs détaillés).

## Fonctionnement

1. Paris est découpé en cellules d'environ 500 m (740 cellules ; 36 pour le 11e).
2. **Passe 1, gratuite** : chaque cellule est interrogée avec le FieldMask `places.id,nextPageToken`
   (SKU Text Search Essentials IDs Only, sans plafond). Une cellule à 60 résultats (le maximum de
   l'API) est découpée en 4, récursivement, jusqu'à 60 m de côté.
3. **Passe 2, payante** : seules les cellules finales non vides sont interrogées avec les champs
   complets, dont `websiteUri` (SKU Text Search Enterprise).
4. Les lieux sont dédoublonnés par `place.id`, filtrés sur `OPERATIONAL` et le code postal, classés,
   puis exportés.

Tout est mis en cache dans SQLite : après un crash ou un Ctrl+C, relancer la même commande reprend
sans repayer les cellules déjà traitées.

## Coût

Un seul champ Enterprise dans le FieldMask (`websiteUri`, `nationalPhoneNumber`, `rating`,
`userRatingCount`) fait facturer toute la requête au tarif **Text Search Enterprise** :
1 000 requêtes offertes par mois, puis **35 $ / 1 000** (tarifs Google vérifiés en décembre 2026).
Chaque page de 20 résultats compte comme une requête.

| zone         | requêtes estimées | coût après quota gratuit |
|--------------|-------------------|--------------------------|
| 11e          | ~100 à 250        | 0 $                      |
| Paris entier | ~2 000 à 3 500    | ~35 à 90 $               |

`--dry-run` donne une estimation heuristique tant que la grille n'a pas été explorée, puis un
chiffre exact une fois `--explore-only` lancé. `--max-requests` est un plafond dur : une cellule
n'est lancée que si toutes ses pages tiennent dans le budget.

## RGPD et conditions d'utilisation

- Les fiches de restaurants contiennent parfois des données personnelles (nom d'un entrepreneur
  individuel, numéro de téléphone). La prospection B2B est permise sur la base de l'intérêt
  légitime, à condition que le message concerne l'activité professionnelle du destinataire,
  d'indiquer clairement qui vous êtes et de permettre de s'opposer facilement à toute nouvelle
  sollicitation. Tenez une liste d'opposition et respectez-la.
- Ne gardez pas ces données plus longtemps que nécessaire, et ne les revendez pas.
- Les conditions de Google Maps Platform limitent le stockage du contenu Places (seul le `place_id`
  peut être conservé sans limite). Videz `data/` et `output/` régulièrement.
- Aucun scraping : uniquement l'API officielle.

Ces points ne sont pas un avis juridique ; voir les recommandations de la CNIL sur la prospection
commerciale.

## Développement

```sh
uv run ruff check . && uv run ruff format --check . && uv run pytest
```

La CI GitHub Actions lance les mêmes commandes sur chaque PR.
