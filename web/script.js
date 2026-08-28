const API = "http://localhost:8000";
const $ = (id) => document.getElementById(id);

async function chargerTop() {
  const res = await fetch(API + "/agg/top-expensive-communes?limit=10");
  const communes = (await res.json()).results;

  $("tbodyTop").innerHTML = communes
    .map((c, i) => `<tr><td>${i + 1}</td><td>${c.nom_commune}</td>
                    <td>${c.prix_m2_moyen}</td><td>${c.nb_mutations}</td></tr>`)
    .join("");

  new Chart($("chartTop"), {
    type: "bar",
    data: {
      labels: communes.map((c) => c.nom_commune),
      datasets: [{ label: "€/m²", data: communes.map((c) => c.prix_m2_moyen), backgroundColor: "#0b6" }],
    },
    options: { plugins: { legend: { display: false } } },
  });
}

async function chargerEvolution() {
  const res = await fetch(API + "/agg/price-evolution");
  const mois = (await res.json()).results;

  new Chart($("chartEvo"), {
    type: "line",
    data: {
      labels: mois.map((m) => m.periode),
      datasets: [{ label: "Prix moyen €/m²", data: mois.map((m) => m.prix_m2_moyen), borderColor: "#0b6" }],
    },
  });
}

const carte = L.map("carte").setView([43.61, 3.87], 9);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap" }).addTo(carte);
const ventesProches = L.layerGroup().addTo(carte);

async function chargerCarte() {
  const res = await fetch(API + "/agg/price-by-commune");
  const communes = (await res.json()).results;

  communes.forEach((c) => {
    if (!c.centroid) return;
    // GeoJSON stocke [lng, lat], Leaflet attend [lat, lng].
    L.circleMarker([c.centroid.coordinates[1], c.centroid.coordinates[0]], { radius: 5, color: "#0b6" })
      .bindPopup(`<b>${c.nom_commune}</b><br>${c.prix_m2_moyen} €/m²<br>${c.nb_mutations} ventes`)
      .addTo(carte);
  });
}

carte.on("click", async (e) => {
  ventesProches.clearLayers();
  const url = `${API}/mutations/near?lng=${e.latlng.lng}&lat=${e.latlng.lat}&rayon_m=${$("rayon").value}`;
  const data = await (await fetch(url)).json();

  L.circle(e.latlng, { radius: data.rayon_m, color: "#c00", fill: false }).addTo(ventesProches);
  data.items.forEach((m) => {
    L.circleMarker([m.location.coordinates[1], m.location.coordinates[0]], { radius: 4, color: "#c00" })
      .bindPopup(`${m.nom_commune} — ${m.type_principal}<br>${m.prix_m2} €/m²`)
      .addTo(ventesProches);
  });
  $("nearInfo").textContent = `${data.count} vente(s) dans un rayon de ${data.rayon_m} m.`;
});

async function envoyer(methode, url, corps) {
  const res = await fetch(url, {
    method: methode,
    headers: { "Content-Type": "application/json" },
    body: corps ? JSON.stringify(corps) : null,
  });
  const retour = res.status === 204 ? null : await res.json();
  $("msg").textContent = res.ok
    ? `${methode} → ${res.status} OK` + (retour ? ` — prix_m2 = ${retour.prix_m2} €/m²` : "")
    : `${methode} → erreur ${res.status} : ${retour.detail}`;
  chargerMutations();
}

function creer() {
  envoyer("POST", API + "/mutations", {
    id_mutation: $("f_id").value,
    date_mutation: $("f_date").value + "T00:00:00Z",
    valeur_fonciere: Number($("f_valeur").value),
    surface_totale_bati: Number($("f_surface").value),
    code_commune: $("f_code").value,
    nom_commune: $("f_nom").value,
    type_principal: $("f_type").value,
    location: { type: "Point", coordinates: [Number($("f_lng").value), Number($("f_lat").value)] },
  });
}

function modifier() {
  envoyer("PUT", API + "/mutations/" + $("f_id").value, {
    valeur_fonciere: Number($("f_valeur").value),
    surface_totale_bati: Number($("f_surface").value),
  });
}

function supprimer() {
  envoyer("DELETE", API + "/mutations/" + $("f_id").value);
}

async function chargerMutations() {
  const res = await fetch(API + "/mutations?limit=10");
  const mutations = (await res.json()).items;

  $("tbodyMut").innerHTML = mutations
    .map((m) => `<tr><td>${m._id}</td><td>${m.nom_commune}</td><td>${m.valeur_fonciere}</td>
                 <td>${m.surface_totale_bati}</td><td>${m.prix_m2}</td></tr>`)
    .join("");
}

fetch(API + "/health")
  .then((r) => r.json())
  .then((h) => ($("health").textContent = `API ok — ${h.mutations} mutations, ${h.communes} communes.`))
  .catch(() => ($("health").textContent = "API injoignable — le back-end est-il démarré ?"));

chargerTop();
chargerEvolution();
chargerCarte();
chargerMutations();
