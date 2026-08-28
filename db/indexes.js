// Index justifiés par les requêtes réelles de l'API.
//
//   { code_commune: 1 }    → GET /mutations?code_commune=34172
//                            et $match / $group par commune dans /agg/*
//   { date_mutation: 1 }   → GET /agg/price-evolution ($year / $month)
//   { location: 2dsphere } → GET /mutations/near : $near de la carte Leaflet
//                            (obligatoire, $near échoue sans cet index)

db.mutations.createIndex(
  { code_commune: 1 },
  { name: "idx_code_commune" }
);

db.mutations.createIndex(
  { date_mutation: 1 },
  { name: "idx_date_mutation" }
);

db.mutations.createIndex(
  { location: "2dsphere" },
  { name: "idx_location_2dsphere" }
);

printjson(db.mutations.getIndexes());
