// Pipelines d'agrégation métier — à exécuter dans mongosh après l'import.
//
//   docker compose exec mongo mongosh -u "$MONGO_APP_USERNAME" -p "$MONGO_APP_PASSWORD" \
//     --authenticationDatabase immo immo /db/aggregations.js
//
// Les mêmes pipelines sont dans api/pipelines.py (source utilisée par FastAPI).

const MATCH_VALID = {
  prix_m2: { $gte: 200, $lte: 15000 },
  surface_totale_bati: { $gt: 0 },
  valeur_fonciere: { $gt: 0 },
};

const LOOKUP_COMMUNE = {
  $lookup: {
    from: "communes",
    localField: "_id",
    foreignField: "_id",
    as: "commune",
  },
};

const PROJECT_COMMUNE = {
  $project: {
    _id: 0,
    code_commune: "$_id",
    nom_commune: "$commune.nom_commune",
    prix_m2_moyen: { $round: ["$prix_m2_moyen", 1] },
    nb_mutations: 1,
    centroid: "$commune.centroid",
  },
};

// Q1 — Quel est le prix moyen au m² par commune dans l'Hérault en 2024 ?
const pipelinePriceByCommune = [
  { $match: MATCH_VALID },
  {
    $group: {
      _id: "$code_commune",
      prix_m2_moyen: { $avg: "$prix_m2" },
      nb_mutations: { $sum: 1 },
    },
  },
  LOOKUP_COMMUNE,
  { $unwind: "$commune" },
  PROJECT_COMMUNE,
  { $sort: { nom_commune: 1 } },
];

// Q2 — Quelles sont les 10 communes les plus chères (volume >= 20 ventes) ?
const pipelineTopExpensive = [
  { $match: MATCH_VALID },
  {
    $group: {
      _id: "$code_commune",
      prix_m2_moyen: { $avg: "$prix_m2" },
      nb_mutations: { $sum: 1 },
    },
  },
  { $match: { nb_mutations: { $gte: 20 } } },
  LOOKUP_COMMUNE,
  { $unwind: "$commune" },
  PROJECT_COMMUNE,
  { $sort: { prix_m2_moyen: -1 } },
  { $limit: 10 },
];

// Q3 — Quelle est l'évolution mensuelle du prix moyen au m² dans l'Hérault ?
const pipelinePriceEvolution = [
  { $match: MATCH_VALID },
  {
    $group: {
      _id: {
        annee: { $year: "$date_mutation" },
        mois: { $month: "$date_mutation" },
      },
      prix_m2_moyen: { $avg: "$prix_m2" },
      nb_mutations: { $sum: 1 },
    },
  },
  {
    $project: {
      _id: 0,
      annee: "$_id.annee",
      mois: "$_id.mois",
      periode: {
        $concat: [
          { $toString: "$_id.annee" },
          "-",
          {
            $cond: [
              { $lt: ["$_id.mois", 10] },
              { $concat: ["0", { $toString: "$_id.mois" }] },
              { $toString: "$_id.mois" },
            ],
          },
        ],
      },
      prix_m2_moyen: { $round: ["$prix_m2_moyen", 1] },
      nb_mutations: 1,
    },
  },
  { $sort: { annee: 1, mois: 1 } },
];

print("=== Q1 prix moyen au m² par commune (5 premières) ===");
printjson(db.mutations.aggregate(pipelinePriceByCommune).toArray().slice(0, 5));

print("=== Q2 top 10 communes les plus chères ===");
printjson(db.mutations.aggregate(pipelineTopExpensive).toArray());

print("=== Q3 évolution mensuelle ===");
printjson(db.mutations.aggregate(pipelinePriceEvolution).toArray());
