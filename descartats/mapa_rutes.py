"""
Fase 3 - tasca 3.6: mapa de les rutes CVRP resultants (cas real).
Llegeix data/rutes_cvrp.csv (generat per cvrp_solver.py) i data/supermercats.csv
(coordenades), i dibuixa cada ruta amb un color diferent sobre un mapa Folium
centrat al Valles Occidental.

Us:
    python3 cvrp_solver.py     # genera data/rutes_cvrp.csv
    python3 mapa_rutes.py      # genera mapa_rutes_cvrp.html
"""
import csv
import os

import folium

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
RUTES = os.path.join(HERE, "data", "rutes_cvrp.csv")
OUT = os.path.join(HERE, "mapa_rutes_cvrp.html")

COLORS = [
    "#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4",
    "#46f0f0", "#f032e6", "#bcf60c", "#fabebe", "#008080",
    "#9a6324", "#800000", "#aaffc3", "#808000",
]


def main():
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        coords = {r["nom"]: (float(r["lat"]), float(r["lon"])) for r in csv.DictReader(f)}

    rutes = {}
    with open(RUTES, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rutes.setdefault(row["vehicle"], []).append(row["botiga"])

    magatzem = "Magatzem Central Vallès Distribució"
    centre = coords[magatzem]
    m = folium.Map(location=centre, zoom_start=12, tiles="OpenStreetMap")

    folium.Marker(
        coords[magatzem], tooltip="MAGATZEM CENTRAL (Can Roqueta, Sabadell)",
        icon=folium.Icon(color="black", icon="warehouse", prefix="fa"),
    ).add_to(m)

    for i, (vehicle, parades) in enumerate(sorted(rutes.items(), key=lambda kv: int(kv[0]))):
        color = COLORS[i % len(COLORS)]
        punts = [coords[p] for p in parades]
        folium.PolyLine(punts, color=color, weight=3.5, opacity=0.85,
                         tooltip=f"Vehicle {vehicle}").add_to(m)
        for p in parades:
            if p == magatzem:
                continue
            folium.CircleMarker(
                coords[p], radius=5, color=color, fill=True, fill_opacity=0.9,
                tooltip=f"{p} (vehicle {vehicle})",
            ).add_to(m)

    m.save(OUT)
    print(f"Mapa desat a: {OUT}")


if __name__ == "__main__":
    main()
