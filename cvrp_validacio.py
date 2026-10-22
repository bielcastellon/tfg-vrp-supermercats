"""
Fase 3 - tasca 3.6 (validacio): comparacio OR-Tools vs. metode exacte (MILP)
en un subconjunt petit de la xarxa real, ABANS d'escalar al cas complet de
23 botigues.

Per que cal aquest pas? Perque el solver d'OR-Tools (cvrp_solver.py) fa
servir cerca local / metaheuristiques (GUIDED_LOCAL_SEARCH), no un metode
exacte -- per a 24 nodes ja no hi ha garantia d'optim (vegeu Capitol 2.1 de
la memoria: cap metode exacte coneix resol el VRP per n > 50, pero per
instancies petites SI que podem resoldre'l de manera exacta amb programacio
lineal entera mixta, MILP). Si en un subconjunt petit OR-Tools arriba al
mateix optim que el MILP exacte, tenim confianca que el model (restriccions
de capacitat, objectiu de dos nivells) esta ben formulat abans d'aplicar-lo
al cas real.

Subconjunt triat: les 6 primeres botigues de Terrassa (demanda total 58
palets, per sota del que cobririen 3 vehicles de 20 palets -> minim teoric
3 vehicles) + el magatzem.

Formulacio MILP exacta (flux de producte unic, MTZ, vegeu Capitol 3.5):
    variables  x_ij in {0,1}            per a cada arc (i,j), i != j
               u_i  in [q_i, Q]         carrega acumulada en arribar a i
    minimitza  F * sum_j x_0j + sum_ij d_ij * x_ij
    subjecte a sum_j x_ij = 1                          per a cada client i
               sum_j x_ji = 1                          per a cada client i
               u_j >= u_i + q_j - Q*(1 - x_ij)          per a i,j clients, i!=j  (MTZ)
               u_i in [q_i, Q]
"""
import csv
import os

import pulp
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
DIST_KM = os.path.join(HERE, "data", "matriu_distancies_km.csv")

CAPACITAT = 20
SUBSET_SIZE = 6   # primeres 6 botigues (totes a Terrassa) + magatzem
K_MAX = 4         # cota superior de vehicles per al subconjunt (marge per sobre del minim teoric de 3)
ESCALA = 1000


def carrega_subset():
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))
    noms_tots = [r["nom"] for r in files]
    demandes_tots = [int(r["demanda_palets"]) if r["demanda_palets"] else 0 for r in files]
    idx_dep = noms_tots.index("Magatzem Central Vallès Distribució")

    with open(DIST_KM, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)[1:]
        matriu_completa = [[float(v) for v in row[1:]] for row in reader]

    # subconjunt: magatzem (index 0) + les primeres SUBSET_SIZE botigues
    idxs = [idx_dep] + list(range(SUBSET_SIZE))
    noms = [noms_tots[i] for i in idxs]
    demandes = [demandes_tots[i] for i in idxs]
    matriu = [[matriu_completa[i][j] for j in idxs] for i in idxs]
    return noms, demandes, matriu


def resol_exacte(noms, demandes, matriu):
    n = len(noms)
    clients = list(range(1, n))  # 0 = magatzem
    F = 500  # cost fix per vehicle (km), molt mes gran que qualsevol ruta d'aquest subconjunt

    prob = pulp.LpProblem("CVRP_validacio", pulp.LpMinimize)
    x = {(i, j): pulp.LpVariable(f"x_{i}_{j}", cat="Binary") for i in range(n) for j in range(n) if i != j}
    u = {i: pulp.LpVariable(f"u_{i}", lowBound=demandes[i], upBound=CAPACITAT) for i in clients}

    prob += F * pulp.lpSum(x[0, j] for j in clients) + pulp.lpSum(matriu[i][j] * x[i, j] for i in range(n) for j in range(n) if i != j)

    for i in clients:
        prob += pulp.lpSum(x[i, j] for j in range(n) if j != i) == 1
        prob += pulp.lpSum(x[j, i] for j in range(n) if j != i) == 1

    prob += pulp.lpSum(x[0, j] for j in clients) <= K_MAX

    for i in clients:
        for j in clients:
            if i != j:
                prob += u[j] >= u[i] + demandes[j] - CAPACITAT * (1 - x[i, j])

    prob.solve(pulp.PULP_CBC_CMD(msg=0))
    assert pulp.LpStatus[prob.status] == "Optimal", pulp.LpStatus[prob.status]

    # reconstrueix les rutes a partir de les x_ij actives
    arcs_actius = [(i, j) for (i, j), var in x.items() if var.value() > 0.5]
    rutes = []
    sortides_deposit = [j for (i, j) in arcs_actius if i == 0]
    for inici in sortides_deposit:
        ruta, node = [inici], inici
        while node != 0:
            seguent = next(j for (i, j) in arcs_actius if i == node)
            node = seguent
            if node != 0:
                ruta.append(node)
        rutes.append(ruta)

    dist_total = sum(matriu[i][j] * x[i, j].value() for i in range(n) for j in range(n) if i != j)
    return rutes, dist_total, len(sortides_deposit)


def resol_ortools(noms, demandes, matriu):
    n = len(noms)
    manager = pywrapcp.RoutingIndexManager(n, K_MAX, 0)
    routing = pywrapcp.RoutingModel(manager)

    def cost_cb(a, b):
        return int(round(matriu[manager.IndexToNode(a)][manager.IndexToNode(b)] * ESCALA))

    cidx = routing.RegisterTransitCallback(cost_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(cidx)

    def dem_cb(a):
        return demandes[manager.IndexToNode(a)]

    didx = routing.RegisterUnaryTransitCallback(dem_cb)
    routing.AddDimensionWithVehicleCapacity(didx, 0, [CAPACITAT] * K_MAX, True, "Cap")

    for v in range(K_MAX):
        routing.SetFixedCostOfVehicle(500 * ESCALA, v)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromSeconds(10)

    sol = routing.SolveWithParameters(params)
    assert sol is not None

    vehicles_usats, dist_total = 0, 0.0
    for v in range(K_MAX):
        index = routing.Start(v)
        if routing.IsEnd(sol.Value(routing.NextVar(index))):
            continue
        vehicles_usats += 1
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            nxt = sol.Value(routing.NextVar(index))
            dist_total += matriu[node][manager.IndexToNode(nxt)]
            index = nxt
    return vehicles_usats, dist_total


if __name__ == "__main__":
    noms, demandes, matriu = carrega_subset()
    print(f"Subconjunt de validacio: {noms[1:]} (+ magatzem)")
    print(f"Demandes: {demandes[1:]}  (total {sum(demandes)} palets, capacitat {CAPACITAT}/vehicle"
          f" -> minim teoric {-(-sum(demandes)//CAPACITAT)} vehicles)\n")

    rutes_exactes, dist_exacte, k_exacte = resol_exacte(noms, demandes, matriu)
    print("== Solucio EXACTA (MILP, PuLP/CBC) ==")
    print(f"Vehicles: {k_exacte}  |  Distancia total: {dist_exacte:.2f} km")
    for r in rutes_exactes:
        print("  MAGATZEM -> " + " -> ".join(noms[i] for i in r) + " -> MAGATZEM")

    k_or, dist_or = resol_ortools(noms, demandes, matriu)
    print("\n== Solucio OR-Tools (mateix subconjunt, mateixos parametres) ==")
    print(f"Vehicles: {k_or}  |  Distancia total: {dist_or:.2f} km")

    diff = abs(dist_or - dist_exacte)
    print(f"\nDiferencia de distancia: {diff:.2f} km ({'IGUAL (model validat)' if diff < 0.01 and k_or == k_exacte else 'revisar'})")
