"""
Script de geocodificacio (Fase 2, tasca 2.1).
Agafa l'adreça en text de cada botiga/magatzem del CSV i la converteix
en coordenades GPS (latitud, longitud) fent servir el servei gratuit
Nominatim (OpenStreetMap). Es pot relançar tantes vegades com calgui:
salta les files que ja tenen coordenades, aixi mai repeteix feina.
"""
import csv
from geopy.geocoders import Nominatim             # client per demanar coordenades a Nominatim
from geopy.extra.rate_limiter import RateLimiter  # per no saturar el servei gratuit amb peticions seguides

SRC = "data/supermercats.csv"  # fitxer que llegim i sobreescrivim

# geolocator.geocode(text) -> objecte amb .latitude i .longitude, o None si no troba res
geolocator = Nominatim(user_agent="tfg_vrp_biel_castellon", timeout=8)
# embolcallem geocode() perque esperi 1.1 segons entre cada crida (limit del servei gratuit)
geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1.1)

# carreguem tot el CSV a memoria com una llista de diccionaris (una fila = un diccionari)
with open(SRC, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    fieldnames = reader.fieldnames   # guardem l'ordre de columnes per reescriure-les igual
    rows = list(reader)

def write_rows():
    """Reescriu tot el CSV amb l'estat actual de `rows`. Es crida despres de cada fila
    processada: si l'script es talla a mitja execucio, el que ja s'ha fet no es perd."""
    with open(SRC, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

failures = []
for row in rows:
    if row.get("lat"):
        continue  # aquesta fila ja te coordenades d'una execucio anterior: la saltem
    # primer intent: adreça completa tal com surt al CSV
    query = f"{row['adreça']}, {row['ciutat']}, Spain"
    loc = geocode(query)
    if loc is None:
        # segon intent: si l'adreça te un parentesi (p.ex. "esq. Don Bosco"), el traiem
        # i tornem a provar nomes amb el carrer i numero
        simplified = row["adreça"].split("(")[0].strip()
        loc = geocode(f"{simplified}, {row['ciutat']}, Spain")
    if loc is not None:
        row["lat"] = round(loc.latitude, 6)
        row["lon"] = round(loc.longitude, 6)
        print(f"OK  {row['nom']:40s} -> {row['lat']}, {row['lon']}")
    else:
        failures.append(row["nom"])
        print(f"FAIL {row['nom']:40s} -> no geocoded")
    write_rows()  # desem el progres ara mateix, no esperem al final

print("\n--- Resum ---")
print("Pendents:", failures if failures else "cap, tot geocodificat")
