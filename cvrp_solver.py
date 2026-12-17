"""Problema de rutes de vehicles amb capacitat (CVRP) - cas real del TFG.

Aquest fitxer es una adaptacio de l'exemple oficial d'OR-Tools
"Capacity Constraints" (https://developers.google.com/optimization/routing/cvrp)
i en segueix els mateixos passos i els mateixos noms de funcio:

    1. Crear les dades                       -> create_data_model()
    2. Crear el gestor d'index i el model    -> RoutingIndexManager i RoutingModel
    3. Callback de distancia (cost dels arcs) -> distance_callback()
    4. Callback de demanda i capacitat       -> demand_callback() + AddDimensionWithVehicleCapacity
    5. Parametres de cerca                   -> PATH_CHEAPEST_ARC + GUIDED_LOCAL_SEARCH
    6. Resoldre i mostrar la solucio         -> SolveWithParameters() + print_solution()

Els canvis respecte de l'exemple oficial estan marcats amb [AFEGIT] al codi:
    a) Les dades es llegeixen dels CSV de la Fase 2, en lloc d'escriure-les a ma.
    b) Cost fix per vehicle (SetFixedCostOfVehicle). L'exemple oficial nomes
       minimitza la distancia; aqui primer es minimitza el nombre de vehicles
       i despres la distancia (objectiu de dos nivells del Capitol 3.5).
    c) La distancia de cada ruta es calcula amb la matriu i no amb
       GetArcCostForVehicle(), perque aquest valor inclouria el cost fix (b).
    d) Els vehicles utilitzats es numeren 1, 2, 3... sense salts.
    e) Temps de cerca de 30 s (l'exemple en fa servir 1 s, pero el cas es mes gran).
    f) Les rutes es desen en CSV per poder-les analitzar i dibuixar despres.
    g) El cos de main() de l'exemple oficial s'ha posat dins de la funcio
       resol(), perque cvrp_escenaris.py la pugui reutilitzar.
    h) Es pot augmentar la demanda de totes les botigues (Capitol 4.5)
       indicant el percentatge en executar el programa. Tot el codi es el
       mateix: l'unic que canvia es el nombre de palets de cada botiga.

Us:
    python3 cvrp_solver.py         cas base (demanda de supermercats.csv)
    python3 cvrp_solver.py 10      demanda +10 %
    python3 cvrp_solver.py 20      demanda +20 %
"""
import csv
import math
import os
import sys

from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
DIST_KM = os.path.join(HERE, "data", "matriu_distancies_km.csv")
MAGATZEM = "Magatzem Central Vallès Distribució"

CAPACITAT_VEHICLE = 20           # palets per camio (Q de la formulacio)
NUM_VEHICLES = 14                # flota disponible (|K| de la formulacio)
COST_FIX_PER_VEHICLE = 100_000   # [AFEGIT] F de la formulacio, en metres (= 100 km)

# [AFEGIT] Flota que es deixa al solver quan la demanda augmenta. Amb +20 %
# calen 16 vehicles (no hi caben en 14), i amb +10 % OR-Tools no troba cap
# solucio inicial amb la flota justa (14 de 14). Com que el cost fix fa que
# nomes es facin servir els vehicles necessaris, deixar-ne 20 no canvia res
# mes: al final es comprova si la solucio cap dins la flota real de 14.
FLOTA_DEMANDA_AUGMENTADA = 20


def augmenta_demanda(demandes, percentatge):
    """[AFEGIT] Augmenta la demanda de cada botiga un `percentatge` i
    arrodoneix a l'alca, perque no es poden servir mitjos palets
    (per exemple, 9 palets +10 % = 9,9 -> 10). El magatzem es queda a 0."""
    return [math.ceil(q * (100 + percentatge) / 100) for q in demandes]


def create_data_model():
    """Guarda les dades del problema (pas 1 de l'exemple oficial).

    [AFEGIT] En lloc d'escriure la matriu i les demandes a ma, es llegeixen
    dels fitxers de la Fase 2. Com a l'exemple oficial, la matriu de
    distancies ha de ser de nombres ENTERS, per aixo es passa de km a metres.
    """
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))
    noms = [r["nom"] for r in files]

    with open(DIST_KM, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        capcalera = next(reader)[1:]
        matriu_km = [[float(v) for v in fila[1:]] for fila in reader]
    # Si l'ordre de la matriu no fos el mateix que el de supermercats.csv,
    # cada index apuntaria a una botiga equivocada sense donar cap error.
    assert capcalera == noms, "L'ordre de la matriu de distancies no coincideix amb supermercats.csv"

    data = {}
    data["noms"] = noms  # [AFEGIT] per poder mostrar el nom de cada botiga
    data["distance_matrix"] = [[round(km * 1000) for km in fila] for fila in matriu_km]  # en metres
    data["demands"] = [int(r["demanda_palets"]) if r["demanda_palets"] else 0 for r in files]  # el magatzem no te demanda
    data["vehicle_capacities"] = [CAPACITAT_VEHICLE] * NUM_VEHICLES
    data["num_vehicles"] = NUM_VEHICLES
    data["depot"] = noms.index(MAGATZEM)  # a l'exemple oficial el magatzem es el node 0; aqui es l'ultim
    return data


def resol(data, temps_limit_s=30, estrategia_inicial="PATH_CHEAPEST_ARC",
          metaheuristica="GUIDED_LOCAL_SEARCH"):
    """Construeix el model i el resol (passos 2 a 6 de l'exemple oficial).

    [AFEGIT] A l'exemple oficial aquest codi es dins de main(). Aqui es
    una funcio per poder canviar l'estrategia, la metaheuristica i el temps
    des de cvrp_escenaris.py. Per defecte fa servir la mateixa configuracio
    que l'exemple oficial. Retorna (manager, routing, solution); solution
    es None si no es troba cap solucio.
    """
    # Crea el gestor d'index de les rutes (passa dels index interns
    # d'OR-Tools als numeros de node de les nostres dades i al reves).
    manager = pywrapcp.RoutingIndexManager(
        len(data["distance_matrix"]), data["num_vehicles"], data["depot"]
    )

    # Crea el model de rutes.
    routing = pywrapcp.RoutingModel(manager)

    # Crea i registra el callback de distancia (pas 3).
    def distance_callback(from_index, to_index):
        """Retorna la distancia entre dos nodes."""
        # Converteix l'index intern d'OR-Tools al node de la matriu.
        from_node = manager.IndexToNode(from_index)
        to_node = manager.IndexToNode(to_index)
        return data["distance_matrix"][from_node][to_node]

    transit_callback_index = routing.RegisterTransitCallback(distance_callback)

    # Defineix el cost de cada arc: la distancia (terme d_ij * x_ij de la formulacio).
    routing.SetArcCostEvaluatorOfAllVehicles(transit_callback_index)

    # Afegeix la restriccio de capacitat (pas 4).
    def demand_callback(from_index):
        """Retorna la demanda del node."""
        # Converteix l'index intern d'OR-Tools al node de la llista de demandes.
        from_node = manager.IndexToNode(from_index)
        return data["demands"][from_node]

    demand_callback_index = routing.RegisterUnaryTransitCallback(demand_callback)
    routing.AddDimensionWithVehicleCapacity(
        demand_callback_index,
        0,  # sense marge de capacitat (slack)
        data["vehicle_capacities"],  # capacitat maxima de cada vehicle
        True,  # la carrega comenca a zero al magatzem
        "Capacity",
    )

    # [AFEGIT] Cost fix per cada vehicle que es fa servir (terme F * Sum x_0j).
    # Com que F es molt mes gran que qualsevol distancia que es pugui estalviar,
    # el solver nomes obre un vehicle mes si no hi ha cap altra manera de servir
    # la demanda: primer minimitza vehicles i despres distancia.
    for vehicle_id in range(data["num_vehicles"]):
        routing.SetFixedCostOfVehicle(COST_FIX_PER_VEHICLE, vehicle_id)

    # Defineix l'heuristica de la primera solucio i la metaheuristica (pas 5).
    search_parameters = pywrapcp.DefaultRoutingSearchParameters()
    search_parameters.first_solution_strategy = getattr(
        routing_enums_pb2.FirstSolutionStrategy, estrategia_inicial
    )
    search_parameters.local_search_metaheuristic = getattr(
        routing_enums_pb2.LocalSearchMetaheuristic, metaheuristica
    )
    search_parameters.time_limit.FromSeconds(temps_limit_s)

    # Resol el problema (pas 6).
    solution = routing.SolveWithParameters(search_parameters)
    return manager, routing, solution


def extreu_rutes(data, manager, routing, solution):
    """Recorre la solucio vehicle a vehicle, igual que print_solution() de
    l'exemple oficial, pero en lloc d'imprimir-la la guarda en una llista
    perque es pugui mostrar i desar en CSV. Cada ruta es un diccionari amb
    el numero de vehicle, les parades (nom, demanda, carrega acumulada), la
    distancia en km i la carrega total."""
    rutes = []
    for vehicle_id in range(data["num_vehicles"]):
        if not routing.IsVehicleUsed(solution, vehicle_id):
            continue
        index = routing.Start(vehicle_id)
        parades = []
        route_distance = 0  # en metres
        route_load = 0
        while not routing.IsEnd(index):
            node_index = manager.IndexToNode(index)
            route_load += data["demands"][node_index]
            parades.append((data["noms"][node_index], data["demands"][node_index], route_load))
            previous_index = index
            index = solution.Value(routing.NextVar(index))
            # [AFEGIT] distancia real des de la matriu: GetArcCostForVehicle()
            # sumaria tambe el cost fix del vehicle al primer arc de la ruta.
            route_distance += data["distance_matrix"][manager.IndexToNode(previous_index)][manager.IndexToNode(index)]
        parades.append((data["noms"][manager.IndexToNode(index)], 0, route_load))  # tornada al magatzem
        rutes.append({
            "vehicle": len(rutes) + 1,  # [AFEGIT] numeracio 1, 2, 3... sense salts
            "parades": parades,
            "distancia_km": route_distance / 1000,
            "carrega_total": route_load,
        })
    return rutes


def print_solution(data, rutes):
    """Mostra la solucio per pantalla (com print_solution() de l'exemple
    oficial): cada ruta amb la carrega acumulada a cada parada."""
    total_distance = 0
    total_load = 0
    for r in rutes:
        plan_output = f"Ruta del vehicle {r['vehicle']}:\n"
        for nom, _, carrega in r["parades"]:
            nom = "MAGATZEM" if nom == MAGATZEM else nom
            plan_output += f" {nom} Carrega({carrega}) ->"
        plan_output = plan_output[:-3] + "\n"
        plan_output += f"Distancia de la ruta: {r['distancia_km']:.2f} km\n"
        plan_output += f"Carrega de la ruta: {r['carrega_total']} palets\n"
        print(plan_output)
        total_distance += r["distancia_km"]
        total_load += r["carrega_total"]
    print(f"Vehicles utilitzats: {len(rutes)} de {data['num_vehicles']} disponibles")
    print(f"Distancia total de totes les rutes: {total_distance:.2f} km")
    print(f"Carrega total de totes les rutes: {total_load} palets")


def desa_csv(rutes, path):
    """[AFEGIT] Desa una fila per parada a data/rutes_cvrp.csv (vehicle, ordre,
    botiga, demanda i carrega acumulada). L'utilitzen mapa_rutes.py i
    cvrp_analisi.py."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicle", "ordre_parada", "botiga", "demanda_palets", "carrega_acumulada_palets"])
        for r in rutes:
            for i, (nom, demanda, acumulada) in enumerate(r["parades"]):
                w.writerow([r["vehicle"], i, nom, demanda, acumulada])


def desa_resum_csv(rutes, path):
    """[AFEGIT] Desa una fila per vehicle (km, carrega i parades) i una fila
    TOTAL a data/rutes_cvrp_resum.csv, per poder-ho obrir amb Excel."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicle", "distancia_km", "carrega_total_palets", "num_parades"])
        for r in rutes:
            num_parades = len(r["parades"]) - 2  # sense comptar la sortida i la tornada al magatzem
            w.writerow([r["vehicle"], round(r["distancia_km"], 2), r["carrega_total"], num_parades])
        w.writerow(["TOTAL", round(sum(r["distancia_km"] for r in rutes), 2),
                    sum(r["carrega_total"] for r in rutes), ""])


def main():
    """Resol el CVRP del cas real."""
    # [AFEGIT] Percentatge d'augment de la demanda: 0 si no s'indica res.
    increment = int(sys.argv[1]) if len(sys.argv) > 1 else 0

    # Crea les dades del problema.
    data = create_data_model()

    # [AFEGIT] Si s'ha demanat, augmenta la demanda i deixa la flota de 20.
    if increment > 0:
        data["demands"] = augmenta_demanda(data["demands"], increment)
        data["num_vehicles"] = FLOTA_DEMANDA_AUGMENTADA
        data["vehicle_capacities"] = [CAPACITAT_VEHICLE] * FLOTA_DEMANDA_AUGMENTADA
    total = sum(data["demands"])
    print(f"Demanda: +{increment} % -> {total} palets "
          f"(minim teoric: {math.ceil(total / CAPACITAT_VEHICLE)} vehicles)\n")

    # Construeix el model i el resol.
    manager, routing, solution = resol(data)

    # Mostra la solucio per pantalla i la desa.
    if solution:
        rutes = extreu_rutes(data, manager, routing, solution)
        print_solution(data, rutes)
        if len(rutes) > NUM_VEHICLES:
            print(f"ATENCIO: calen mes vehicles que la flota real de {NUM_VEHICLES}.")
        # [AFEGIT] Amb la demanda augmentada, els CSV porten un nom diferent
        # (p. ex. rutes_cvrp_demanda10.csv) i no se sobreescriu el cas base.
        sufix = f"_demanda{increment}" if increment > 0 else ""
        desa_csv(rutes, os.path.join(HERE, "data", f"rutes_cvrp{sufix}.csv"))
        desa_resum_csv(rutes, os.path.join(HERE, "data", f"rutes_cvrp{sufix}_resum.csv"))
        print(f"\nRutes desades a data/rutes_cvrp{sufix}.csv i data/rutes_cvrp{sufix}_resum.csv")
    else:
        print("No s'ha trobat cap solucio (revisa la capacitat i la flota).")


if __name__ == "__main__":
    main()
