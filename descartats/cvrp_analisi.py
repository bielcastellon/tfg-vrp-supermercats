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

Us (el mateix percentatge que s'ha fet servir amb cvrp_solver.py i cvrp_baseline.py):
    python3 cvrp_analisi.py        cas base   -> data/comparativa.csv
    python3 cvrp_analisi.py 10     demanda +10 % -> data/comparativa_demanda10.csv
    python3 cvrp_analisi.py 20     demanda +20 % -> data/comparativa_demanda20.csv

Sortida:
    taula per pantalla + el CSV corresponent
    + data/taula_rutes_cvrp.csv i data/taula_rutes_tradicional.csv: una fila per
      camio (parades en ordre, palets, km i minuts). Son les Taules 5.1 i A.x.
      Amb un percentatge porten el mateix sufix (p. ex. taula_rutes_cvrp_demanda10.csv).
"""
import csv
import math
import os
import sys

from cvrp_baseline import carrega_dades, CAPACITAT_VEHICLE

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPS_MIN = os.path.join(HERE, "data", "matriu_temps_min.csv")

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


def palets(path):
    """Suma els palets servits en un CSV de rutes (quarta columna)."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # capcalera
        return sum(int(fila[3]) for fila in reader)


def desa_taula_rutes(path_rutes, rutes, noms, dep, matriu_km, matriu_min, sortida):
    """Desa una fila per camio: les parades en ordre (sense el magatzem),
    els palets que porta, els km i els minuts de conduccio de la ruta.
    Es la Taula 5.1 de la memoria, tal com es copia al Word."""
    carrega = {}
    with open(path_rutes, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # capcalera
        for fila in reader:
            carrega[int(fila[0])] = carrega.get(int(fila[0]), 0) + int(fila[3])
    with open(sortida, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicle", "parades_en_ordre", "palets", "distancia_km", "temps_conduccio_min"])
        for v, r in sorted(rutes.items()):
            parades = " -> ".join(noms[n] for n in r if n != dep)
            km = sum(matriu_km[a][b] for a, b in zip(r, r[1:]))
            minuts = sum(matriu_min[a][b] for a, b in zip(r, r[1:]))
            w.writerow([v, parades, carrega[v], round(km, 2), round(minuts, 1)])
        w.writerow(["TOTAL", "", sum(carrega.values()),
                    round(sum(matriu_km[a][b] for r in rutes.values() for a, b in zip(r, r[1:])), 2),
                    round(sum(matriu_min[a][b] for r in rutes.values() for a, b in zip(r, r[1:])), 1)])


def mesura(rutes, matriu_km, matriu_min):
    """Suma km i minuts de totes les rutes, arc a arc."""
    km = sum(matriu_km[a][b] for r in rutes.values() for a, b in zip(r, r[1:]))
    minuts = sum(matriu_min[a][b] for r in rutes.values() for a, b in zip(r, r[1:]))
    return {"vehicles": len(rutes), "km": km, "min": minuts, "co2": km * FACTOR_CO2_KG_KM}


if __name__ == "__main__":
    # Percentatge d'augment de la demanda: 0 si no s'indica res. Nomes
    # canvia quins fitxers es llegeixen i on es desa la comparativa.
    increment = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    sufix = f"_demanda{increment}" if increment > 0 else ""
    RUTES_TRADICIONAL = os.path.join(HERE, "data", f"rutes_tradicional{sufix}.csv")
    RUTES_CVRP = os.path.join(HERE, "data", f"rutes_cvrp{sufix}.csv")
    SORTIDA = os.path.join(HERE, "data", f"comparativa{sufix}.csv")

    noms, demandes, matriu_km, dep = carrega_dades()
    matriu_min = carrega_temps(noms)
    index = {nom: i for i, nom in enumerate(noms)}

    rutes_trad = llegeix_rutes(RUTES_TRADICIONAL, index)
    rutes_opt = llegeix_rutes(RUTES_CVRP, index)
    trad = mesura(rutes_trad, matriu_km, matriu_min)
    opt = mesura(rutes_opt, matriu_km, matriu_min)

    # Una taula per camio de cada solucio (Taula 5.1 per a l'optimitzada).
    desa_taula_rutes(RUTES_CVRP, rutes_opt, noms, dep, matriu_km, matriu_min,
                     os.path.join(HERE, "data", f"taula_rutes_cvrp{sufix}.csv"))
    desa_taula_rutes(RUTES_TRADICIONAL, rutes_trad, noms, dep, matriu_km, matriu_min,
                     os.path.join(HERE, "data", f"taula_rutes_tradicional{sufix}.csv"))

    # Palets servits i minim teoric de vehicles (palets / capacitat, a l'alca).
    total = palets(RUTES_CVRP)
    assert total == palets(RUTES_TRADICIONAL), "les dues rutes no serveixen la mateixa demanda"
    minim = math.ceil(total / CAPACITAT_VEHICLE)
    print(f"Demanda: +{increment} % -> {total} palets (minim teoric: {minim} vehicles)\n")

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
        w.writerow(["Palets servits", total, total, "", ""])
        w.writerow(["Minim teoric de vehicles", minim, minim, "", ""])
        for nom, clau, fmt in files:
            t, o = trad[clau], opt[clau]
            estalvi, pct = t - o, (t - o) / t * 100
            print(f"{nom:<38}{fmt.format(t):>13}{fmt.format(o):>13}{fmt.format(estalvi):>10}{pct:>7.1f}%")
            w.writerow([nom, fmt.format(t), fmt.format(o), fmt.format(estalvi), round(pct, 1)])
    print(f"\nComparativa desada a: {SORTIDA}")
    print(f"Taules per camio desades a: data/taula_rutes_cvrp{sufix}.csv i data/taula_rutes_tradicional{sufix}.csv")
