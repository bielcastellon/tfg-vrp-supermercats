"""
Fase 4 - bloc 2: Comparativa entre la ruta tradicional i l'optimitzada
=======================================================================

Llegeix les dues solucions ja calculades i les compara en quatre
metriques: vehicles, quilometres, temps de conduccio i emissions de CO2.

    data/rutes_tradicional.csv  <- generat per cvrp_baseline.py (vei mes proper)
    data/rutes_cvrp.csv         <- generat per cvrp_solver.py (OR-Tools)

Aquest script no torna a resoldre res: nomes recorre les rutes que ja hi
ha als CSV i hi suma la matriu de distancies i la de temps. Aixi les
xifres de la comparativa son exactament les de les rutes desades.

Dues decisions que cal tenir presents en llegir el resultat:
    - El temps es NOMES de conduccio (matriu_temps_min.csv, d'OpenRouteService).
      No inclou el temps de descarrega a cada botiga.
    - El CO2 es km x un factor d'emissio constant. Per tant l'estalvi en
      percentatge de CO2 es sempre igual al de km; el factor nomes
      canvia els kg absoluts.

Us:
    python3 cvrp_analisi.py

Sortida:
    taula per pantalla + data/comparativa.csv
"""
import csv
import os
import sys

from cvrp_baseline import carrega_dades

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPS_MIN = os.path.join(HERE, "data", "matriu_temps_min.csv")
RUTES_TRADICIONAL = os.path.join(HERE, "data", "rutes_tradicional.csv")
RUTES_CVRP = os.path.join(HERE, "data", "rutes_cvrp.csv")
SORTIDA = os.path.join(HERE, "data", "comparativa.csv")

# Factor d'emissio en kg de CO2 per km recorregut.
# 522,27 g CO2/km = 0,52227 kg CO2/km: camions diesel de 16 a 32 t, Euro I i
# posteriors, valor mitja per a qualsevol velocitat. Font: Annex 3.2 (taula
# B.1) de la guia de calcul d'emissions de GEH de l'Oficina Catalana del
# Canvi Climatic (juny 2026). Suposicio: un camio rigid de 20 palets pesa
# entre 16 i 32 t. El Capitol 7 compara aquest valor amb altres factors.
FACTOR_CO2_KG_KM = 0.52227


def carrega_temps(noms):
    """Llegeix la matriu de temps (minuts) i comprova que te el mateix
    ordre de nodes que la de distancies."""
    with open(TEMPS_MIN, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)[1:]
        temps = [[float(v) for v in row[1:]] for row in reader]
    assert header == noms, "L'ordre de la matriu de temps no coincideix amb supermercats.csv"
    return temps


def llegeix_rutes(path, index):
    """Torna les rutes d'un CSV de parades com a llistes de nodes:
    {vehicle: [magatzem, botiga, ..., magatzem]}. Les tres primeres
    columnes son sempre vehicle, ordre de parada i nom de la botiga."""
    if not os.path.exists(path):
        sys.exit(f"Falta {os.path.basename(path)}: executa abans cvrp_baseline.py i cvrp_solver.py.")
    rutes = {}
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # capcalera
        for vehicle, ordre, botiga, *_ in reader:
            rutes.setdefault(int(vehicle), []).append((int(ordre), index[botiga]))
    return {v: [node for _, node in sorted(parades)] for v, parades in rutes.items()}


def mesura(rutes, matriu_km, matriu_min):
    """Suma km i minuts de totes les rutes, arc a arc."""
    km = sum(matriu_km[a][b] for r in rutes.values() for a, b in zip(r, r[1:]))
    minuts = sum(matriu_min[a][b] for r in rutes.values() for a, b in zip(r, r[1:]))
    return {"vehicles": len(rutes), "km": km, "min": minuts, "co2": km * FACTOR_CO2_KG_KM}


if __name__ == "__main__":
    noms, demandes, matriu_km, dep = carrega_dades()
    matriu_min = carrega_temps(noms)
    index = {nom: i for i, nom in enumerate(noms)}

    trad = mesura(llegeix_rutes(RUTES_TRADICIONAL, index), matriu_km, matriu_min)
    opt = mesura(llegeix_rutes(RUTES_CVRP, index), matriu_km, matriu_min)

    files = [
        ("Vehicles", "vehicles", "{:.0f}"),
        ("Distancia total (km)", "km", "{:.2f}"),
        ("Temps de conduccio (min)", "min", "{:.1f}"),
        (f"Emissions CO2 (kg, a {FACTOR_CO2_KG_KM} kg/km)", "co2", "{:.1f}"),
    ]
    print(f"{'Metrica':<38}{'Tradicional':>13}{'Optimitzada':>13}{'Estalvi':>10}{'%':>8}")
    with open(SORTIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["metrica", "tradicional", "optimitzada", "estalvi", "estalvi_pct"])
        for nom, clau, fmt in files:
            t, o = trad[clau], opt[clau]
            estalvi, pct = t - o, (t - o) / t * 100
            print(f"{nom:<38}{fmt.format(t):>13}{fmt.format(o):>13}{fmt.format(estalvi):>10}{pct:>7.1f}%")
            w.writerow([nom, fmt.format(t), fmt.format(o), fmt.format(estalvi), round(pct, 1)])
    print(f"\nComparativa desada a: {SORTIDA}")
