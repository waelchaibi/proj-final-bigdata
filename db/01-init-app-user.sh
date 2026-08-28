#!/bin/bash
# Crée l'utilisateur applicatif au premier démarrage du volume.
# Identifiants via variables d'environnement — aucun mot de passe en dur.
set -euo pipefail

mongosh -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin --quiet <<EOF
const dbName = "$MONGO_APP_DB";
const username = "$MONGO_APP_USERNAME";
const password = "$MONGO_APP_PASSWORD";
const appDb = db.getSiblingDB(dbName);
appDb.createUser({
  user: username,
  pwd: password,
  roles: [{ role: "readWrite", db: dbName }],
});
print("Utilisateur applicatif '" + username + "' créé sur '" + dbName + "' (readWrite).");
EOF
