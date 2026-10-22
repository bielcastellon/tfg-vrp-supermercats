"""
Script de simulacio de demanda (Fase 2, tasca 2.4).
No tenim dades reals de comandes dels supermercats, aixi que assignem
a cada botiga un nombre de palets aleatori, dins d'un interval propi
de cada cadena (Mercadona sol tenir botigues mes grans, per exemple).
La llavor fixa (seed) fa que el resultat sigui sempre el mateix,
perque qualsevol pugui reproduir exactament aquests numeros.
"""
import csv
import os
import random

SRC = "data/supermercats.csv"

random.seed(42)  # llavor fixa: random.randint() donara sempre la mateixa sequencia

# interval (minim, maxim) de palets per cadena
RANGES = {
    "Mercadona": (8, 15),
    "Caprabo": (5, 12),
    "Esclat": (5, 12),
    "Bonpreu": (5, 12),
    "Condis": (3, 10),
    "Lidl": (3, 10),
}

with open(SRC, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    fieldnames = reader.fieldnames
    rows = list(reader)

for row in rows:
    cadena = row["cadena"]
    if cadena not in RANGES:
        row["demanda_palets"] = ""  # el magatzem no te demanda propia: queda buit
        continue
    low, high = RANGES[cadena]
    row["demanda_palets"] = random.randint(low, high)  # tria un enter dins l'interval de la cadena

with open(SRC, "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

# resum per consola: comprova si la flota disponible pot assumir la demanda total
total = sum(int(r["demanda_palets"]) for r in rows if r["demanda_palets"] != "")
n = sum(1 for r in rows if r["demanda_palets"] != "")
vehicles = 14            # flota final (ajustada; originalment eren 8 -- vegeu Capitol 3.4 de la memoria)
capacitat_vehicle = 20
capacitat_flota = vehicles * capacitat_vehicle
print(f"Botigues amb demanda: {n}")
print(f"Demanda total: {total} palets")
print(f"Capacitat total de la flota ({vehicles} vehicles x {capacitat_vehicle} palets): {capacitat_flota} palets")
print(f"Marge: {capacitat_flota - total} palets ({'OK, factible' if total <= capacitat_flota else 'ATENCIO: demanda > capacitat!'})")
print()
for r in rows:
    print(f"{r['nom']:40s} {r['cadena']:14s} -> {r['demanda_palets']}")
