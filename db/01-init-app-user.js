// Crée l'utilisateur applicatif au premier démarrage du volume MongoDB.
// Les identifiants viennent des variables d'environnement du conteneur
// (jamais de mot de passe en dur dans ce fichier).
// Rôle : readWrite sur la base du projet uniquement — pas root, pas admin.

const username = process.env.MONGO_APP_USERNAME;
const password = process.env.MONGO_APP_PASSWORD;
const dbName = process.env.MONGO_APP_DB;

if (!username || !password || !dbName) {
  throw new Error(
    "MONGO_APP_USERNAME, MONGO_APP_PASSWORD et MONGO_APP_DB sont requis"
  );
}

const appDb = db.getSiblingDB(dbName);

appDb.createUser({
  user: username,
  pwd: password,
  roles: [{ role: "readWrite", db: dbName }],
});

print(`Utilisateur applicatif '${username}' créé sur la base '${dbName}' (readWrite).`);
