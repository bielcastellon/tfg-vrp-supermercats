"""
Fase 3 - tasca 3.6: Implementacio del model CVRP (cas real complet)

Resol el problema de rutes de vehicles amb restriccio de capacitat (CVRP)
sobre la xarxa real de 23 supermercats + magatzem central, fent servir
el solver de rutes d'OR-Tools (Google).

Dades d'entrada (Fase 2, ja generades):
    data/supermercats.csv          -> noms, cadena i demanda (palets) de cada node
    data/matriu_distancies_km.csv  -> distancies reals (driving-hgv, ORS), asimetriques

Model (vegeu Capitol 3.5 de la memoria per a la formulacio matematica completa):
    - Magatzem = node 0 (deposit), 23 clients = nodes 1..23
    - Capacitat per vehicle: Q = 20 palets
    - Flota disponible: K = 14 vehicles (cota superior; el solver decideix
      quants calen realment)
    - Objectiu de dos nivells: primer minimitzar el nombre de vehicles
      utilitzats, despres minimitzar la distancia total recorreguda.
      S'implementa afegint un cost fix molt gran per cada vehicle actiu
      (SetFixedCostOfVehicle), de manera que el solver nomes "paga" per
      obrir una ruta nova si no hi ha cap mes remei.

Us:
    python3 cvrp_solver.py
"""
import csv
import os
import sys

from ortools.constraint_solver import pywrapcp, routing_enums_pb2

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
DIST_KM = os.path.join(HERE, "data", "matriu_distancies_km.csv")

CAPACITAT_VEHICLE = 20   # palets
NUM_VEHICLES = 14        # flota disponible (cota superior)
COST_FIX_PER_VEHICLE = 100_000  # molt mes gran que qualsevol ruta real (~centenars de km)
ESCALA = 1000             # OR-Tools nomes treballa amb costos enters -> km * 1000 = metres


def carrega_dades():
    """Llegeix supermercats.csv (noms + demanda) i la matriu de distancies,
    assegurant que l'ordre de files/columnes coincideix amb el del CSV
    (el mateix ordre que fa servir matriu_distancies.py de la Fase 2)."""
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))

    noms = [r["nom"] for r in files]
    demandes = [int(r["demanda_palets"]) if r["demanda_palets"] else 0 for r in files]

    with open(DIST_KM, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)[1:]
        matriu = [[float(v) for v in row[1:]] for row in reader]

    assert header == noms, "L'ordre de la matriu de distancies no coincideix amb supermercats.csv"

    idx_magatzem = noms.index("Magatzem Central Vallès Distribució")
    return noms, demandes, matriu, idx_magatzem


def resol(noms, demandes, matriu, idx_deposit, num_vehicles=NUM_VEHICLES, capacitat=CAPACITAT_VEHICLE,
          temps_limit_s=30):
    n = len(noms)
    manager = pywrapcp.RoutingIndexManager(n, num_vehicles, idx_deposit)
    routing = pywrapcp.RoutingModel(manager)

    def cost_callback(from_index, to_index):
        i = manager.IndexToNode(from_index)
        j = manager.IndexToNode(to_index)
        return int(round(matriu[i][j] * ESCALA))

    cost_idx = routing.RegisterTransitCallback(cost_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(cost_idx)

    # restriccio de capacitat: cada vehicle acumula la demanda dels nodes que visita
    def demanda_callback(from_index):
        node = manager.IndexToNode(from_index)
        return demandes[node]

    demanda_idx = routing.RegisterUnaryTransitCallback(demanda_callback)
    routing.AddDimensionWithVehicleCapacity(
        demanda_idx,
        0,                                  # sense capacitat "extra" acumulable (slack)
        [capacitat] * num_vehicles,
        True,                               # comenca cada ruta amb la capacitat a 0
        "Capacitat",
    )

    # objectiu de dos nivells: cost fix molt gran per cada vehicle que s'utilitza
    for v in range(num_vehicles):
        routing.SetFixedCostOfVehicle(COST_FIX_PER_VEHICLE, v)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromSeconds(temps_limit_s)

    solucio = routing.SolveWithParameters(params)
    if solucio is None:
        sys.exit("ERROR: el solver no ha trobat cap solucio factible (revisa capacitat/flota).")

    rutes = []
    for v in range(num_vehicles):
        index = routing.Start(v)
        if routing.IsEnd(solucio.Value(routing.NextVar(index))):
            continue  # vehicle no utilitzat
        # Distancia real de la ruta: sumem directament la matriu km, NO
        # routing.GetArcCostForVehicle() -- aquell cost inclou tambe el
        # cost fix per vehicle (SetFixedCostOfVehicle), carregat sobre el
        # primer arc de la ruta, que falsejaria la distancia real recorreguda.
        seq, carrega, dist_km = [], 0, 0.0
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            carrega += demandes[node]
            seq.append((noms[node], demandes[node], carrega))
            prev_node = node
            index = solucio.Value(routing.NextVar(index))
            node = manager.IndexToNode(index)
            dist_km += matriu[prev_node][node]
        seq.append((noms[node], 0, carrega))  # torna al magatzem
        rutes.append({"vehicle": v + 1, "parades": seq, "distancia_km": dist_km, "carrega_total": carrega})

    return rutes


def resum(rutes):
    total_km = sum(r["distancia_km"] for r in rutes)
    total_carrega = sum(r["carrega_total"] for r in rutes)
    print(f"Vehicles utilitzats: {len(rutes)} de {NUM_VEHICLES} disponibles")
    print(f"Distancia total recorreguda: {total_km:.2f} km")
    print(f"Carrega total transportada: {total_carrega} palets\n")
    for r in rutes:
        noms_parada = [p[0].replace("Magatzem Central Vallès Distribució", "MAGATZEM") for p in r["parades"]]
        print(f"Vehicle {r['vehicle']:2d}  |  {r['distancia_km']:6.2f} km  |  {r['carrega_total']:3d}/{CAPACITAT_VEHICLE} palets  |  " + " -> ".join(noms_parada))
    return total_km, total_carrega


def desa_csv(rutes, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicle", "ordre_parada", "botiga", "demanda_palets", "carrega_acumulada_palets"])
        for r in rutes:
            for i, (nom, demanda, acumulada) in enumerate(r["parades"]):
                w.writerow([r["vehicle"], i, nom, demanda, acumulada])


if __name__ == "__main__":
    noms, demandes, matriu, idx_deposit = carrega_dades()
    print(f"Carregades {len(noms)} ubicacions (23 botigues + magatzem). Resolent el CVRP amb OR-Tools...\n")
    rutes = resol(noms, demandes, matriu, idx_deposit)
    total_km, total_carrega = resum(rutes)

    out = os.path.join(HERE, "data", "rutes_cvrp.csv")
    desa_csv(rutes, out)
    print(f"\nRutes desades a: {out}")
    print("\nFase 3 - tasca 3.6 (cas real) feta. Seguent: 3.6 validacio en subconjunt petit -> Fase 4 (analisi i comparativa).")
