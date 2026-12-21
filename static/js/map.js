// Farmer's Paradise - farms on the map 

const map = L.map("map", { scrollWheelZoom: false }).setView([37.98, 23.73], 10);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
}).addTo(map);

const list = document.getElementById("farm-list");
const countText = document.getElementById("farm-count");
const filterSelect = document.getElementById("farm-filter");
const sortSelect = document.getElementById("farm-sort");

let farms = [];
let markers = {};
let myPosition = null;   // set if the user allows location

// distance in km between two points (Haversine formula)
function distanceKm(lat1, lng1, lat2, lng2) {
  const R = 6371;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLng = (lng2 - lng1) * Math.PI / 180;
  const a = Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * Math.sin(dLng / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// a farm name "pill" as the map marker like the Figma design
function makeMarker(farm) {
  const label = document.createElement("span");
  label.className = "map-label";
  label.textContent = farm.name;
  const icon = L.divIcon({ html: label.outerHTML, className: "", iconSize: null });
  const marker = L.marker([farm.lat, farm.lng], { icon: icon, title: farm.name, keyboard: true });
  marker.on("click", function () { highlight(farm.id, true); });
  return marker;
}

function highlight(id, scroll) {
  document.querySelectorAll(".farm-card").forEach(function (card) {
    card.classList.toggle("is-active", card.dataset.id == id);
  });
  Object.keys(markers).forEach(function (key) {
    const el = markers[key].getElement();
    if (el) el.querySelector(".map-label").classList.toggle("active", key == id);
  });
  if (scroll) {
    const card = document.querySelector('.farm-card[data-id="' + id + '"]');
    if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

function farmCard(farm) {
  const li = document.createElement("li");
  li.className = "farm-card";
  li.dataset.id = farm.id;

  const img = document.createElement("img");
  img.src = farm.image;
  img.alt = "";
  const h2 = document.createElement("h2");
  h2.textContent = farm.name;
  const specialty = document.createElement("p");
  specialty.className = "muted";
  specialty.textContent = farm.specialty;
  const meta = document.createElement("p");
  meta.className = "meta";
  const rating = farm.rating ? "☆ " + farm.rating + " (" + farm.reviews + " reviews)" : "No reviews yet";
  meta.textContent = rating + (farm.distance != null ? "  ·  📍 " + farm.distance.toFixed(0) + " km" : "  ·  " + farm.location);
  const link = document.createElement("a");
  link.className = "btn btn-small";
  link.href = farm.url;
  link.textContent = "View farm";
  link.setAttribute("aria-label", "View " + farm.name);

  li.append(img, h2, specialty, meta, link);
  li.addEventListener("mouseenter", function () { highlight(farm.id, false); });
  return li;
}

// draw the list + markers using the chosen filter and sort
function render() {
  const category = filterSelect.value;
  let shown = farms.filter(function (f) { return !category || f.categories.includes(category); });

  const sort = sortSelect.value;
  shown.sort(function (a, b) {
    if (sort === "rating") return (b.rating || 0) - (a.rating || 0);
    if (sort === "nearest" && myPosition) return a.distance - b.distance;
    return a.name.localeCompare(b.name);
  });

  list.innerHTML = "";
  Object.values(markers).forEach(function (m) { m.remove(); });
  markers = {};
  const bounds = [];
  shown.forEach(function (farm) {
    list.appendChild(farmCard(farm));
    markers[farm.id] = makeMarker(farm).addTo(map);
    bounds.push([farm.lat, farm.lng]);
  });
  countText.textContent = shown.length + " farm" + (shown.length === 1 ? "" : "s") + (myPosition ? " nearby" : "");
  if (bounds.length) map.fitBounds(bounds, { padding: [60, 60] });
  if (shown.length === 0) list.innerHTML = "<li class='muted'>No farms sell this yet.</li>";
}

filterSelect.addEventListener("change", render);
sortSelect.addEventListener("change", render);

fetch("/api/farms")
  .then(function (res) { return res.json(); })
  .then(function (data) {
    farms = data;
    render();
    // ask for the user's location to show distances (optional)
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(function (pos) {
        myPosition = pos.coords;
        farms.forEach(function (f) {
          f.distance = distanceKm(myPosition.latitude, myPosition.longitude, f.lat, f.lng);
        });
        render();
      }, function () { /* location not allowed: keep the list without distances */ });
    }
  })
  .catch(function () {
    countText.textContent = "Could not load the farms. Please refresh the page.";
  });
