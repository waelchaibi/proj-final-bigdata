// Démo orale explain() — équivalent mongosh de explain_indexes.py
//
// AVANT l'index (COLLSCAN) puis APRÈS (IXSCAN).
// Préférer le script Python qui écrit rapport/captures/*.json.

const filtre = { code_commune: "34172" };

print("=== AVANT (supprimer l'index si présent) ===");
try {
  db.mutations.dropIndex("idx_code_commune");
} catch (e) {
  print(e);
}
printjson(db.mutations.find(filtre).explain("executionStats").executionStats);

print("=== CRÉATION INDEX ===");
db.mutations.createIndex({ code_commune: 1 }, { name: "idx_code_commune" });

print("=== APRÈS ===");
printjson(db.mutations.find(filtre).explain("executionStats").executionStats);
