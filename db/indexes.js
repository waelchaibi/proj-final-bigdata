// Index justifiés par les requêtes réelles de l'API.
//
//   { code_commune: 1 }  → GET /mutations?code_commune=34172
//                         et $match / $group par commune dans /agg/*
//   { date_mutation: 1 } → GET /agg/price-evolution ($year / $month)
//
// Pas d'index 2dsphere en partie 1 : aucune requête géospatiale n'existe encore.
// Le champ location (GeoJSON) est déjà stocké pour le Leaflet du binôme.

db.mutations.createIndex(
  { code_commune: 1 },
  { name: "idx_code_commune" }
);

db.mutations.createIndex(
  { date_mutation: 1 },
  { name: "idx_date_mutation" }
);

printjson(db.mutations.getIndexes());
