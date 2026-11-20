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
    subjecte a sum_j x_ij = 1                          per a cada client i   (restriccio 1 del 3.5: grau de sortida)
               sum_j x_ji = 1                          per a cada client i   (restriccio 2 del 3.5: grau d'entrada)
               sum_j x_0j <= |K|                                            (restriccio 3 del 3.5: vehicles <= flota)
               u_j >= u_i + q_j - Q*(1 - x_ij)          per a i,j clients, i!=j  (restriccio 4 del 3.5: MTZ)
               u_i in [q_i, Q]                                              (restriccio 5 del 3.5: cotes de carrega)
               x_ij in {0,1}                                                (restriccio 6 del 3.5: integralitat)

Aquest fitxer te DUES funcions de resolucio sobre el mateix subconjunt:
    resol_exacte()  -- la formulacio MILP de dalt, LITERAL (x_ij i u_i com a
                       variables explicites de PuLP), resolta de manera
                       exacta amb el solver CBC.
    resol_ortools() -- el mateix model pero amb l'API d'OR-Tools (igual que
                       cvrp_solver.py), per comparar-lo amb l'exacte.
Si les dues donen el mateix resultat (mateix nombre de vehicles i mateixa
distancia), el model esta validat.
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
    """Retalla la xarxa completa (24 nodes) a un subconjunt petit i
    manejable per al solver exacte: el magatzem + les primeres
    SUBSET_SIZE botigues del CSV (totes de Terrassa, vegeu docstring).
    Retorna `noms`/`demandes`/`matriu` amb la MATEIXA estructura que
    `carrega_dades()` de cvrp_solver.py, pero nomes amb aquests 7 nodes."""
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))
    noms_tots = [r["nom"] for r in files]
    demandes_tots = [int(r["demanda_palets"]) if r["demanda_palets"] else 0 for r in files]
    idx_dep = noms_tots.index("Magatzem Central Vallès Distribució")

    with open(DIST_KM, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)[1:]
        matriu_completa = [[float(v) for v in row[1:]] for row in reader]

    # subconjunt: magatzem (index 0 del nou subconjunt) + les primeres SUBSET_SIZE botigues
    idxs = [idx_dep] + list(range(SUBSET_SIZE))
    noms = [noms_tots[i] for i in idxs]
    demandes = [demandes_tots[i] for i in idxs]
    # retallem la matriu completa a nomes files/columnes dels nodes seleccionats,
    # mantenint les mateixes posicions relatives (fila/columna 0 = magatzem)
    matriu = [[matriu_completa[i][j] for j in idxs] for i in idxs]
    return noms, demandes, matriu


def resol_exacte(noms, demandes, matriu):
    """Formulacio MILP EXACTA (programacio lineal entera mixta), resolta
    amb PuLP + el solver CBC. Cada variable i restriccio d'aquesta funcio
    correspon, LITERALMENT, a una peca de la formulacio del Capitol 3.5."""
    n = len(noms)
    clients = list(range(1, n))  # tots els nodes excepte el 0 (magatzem) -> {1,...,n} de la formulacio
    F = 500  # cost fix per vehicle (km) -> F de la funcio objectiu; molt mes gran que qualsevol ruta d'aquest subconjunt petit

    prob = pulp.LpProblem("CVRP_validacio", pulp.LpMinimize)

    # x[(i, j)] = x_ij de la formulacio: variable BINARIA, una per cada
    # arc ordenat (i, j) amb i != j (inclou arcs des de/cap al magatzem).
    x = {(i, j): pulp.LpVariable(f"x_{i}_{j}", cat="Binary") for i in range(n) for j in range(n) if i != j}
    # u[i] = u_i de la formulacio: NOMES per als clients (el magatzem no en
    # te). lowBound/upBound imposen directament la restriccio 5 (q_i <= u_i <= Q).
    u = {i: pulp.LpVariable(f"u_{i}", lowBound=demandes[i], upBound=CAPACITAT) for i in clients}

    # Funcio objectiu: F * Sum_j x_0j (nombre de vehicles, ponderat molt)
    #                 + Sum_i Sum_j d_ij * x_ij (distancia total recorreguda)
    # Com que F >> qualsevol distancia possible en aquest subconjunt, el
    # solver sempre minimitza primer el nombre de vehicles i nomes despres
    # (a igualtat de vehicles) la distancia -- l'objectiu de DOS NIVELLS del 3.5.
    prob += F * pulp.lpSum(x[0, j] for j in clients) + pulp.lpSum(matriu[i][j] * x[i, j] for i in range(n) for j in range(n) if i != j)

    for i in clients:
        # Restriccio 1 del 3.5: cada client te grau de SORTIDA exactament 1
        # (el surt exactament un arc, cap a la seguent parada o cap al magatzem).
        prob += pulp.lpSum(x[i, j] for j in range(n) if j != i) == 1
        # Restriccio 2 del 3.5: cada client te grau d'ENTRADA exactament 1
        # (hi arriba exactament un arc, des de la parada anterior o del magatzem).
        prob += pulp.lpSum(x[j, i] for j in range(n) if j != i) == 1

    # Restriccio 3 del 3.5: el nombre de rutes obertes des del magatzem
    # (= nombre de vehicles utilitzats) no pot superar la flota disponible.
    prob += pulp.lpSum(x[0, j] for j in clients) <= K_MAX

    # Restriccio 4 del 3.5 (MTZ): si x_ij = 1 (el vehicle va de i a j), el
    # terme CAPACITAT * (1 - x[i, j]) es fa 0 i la restriccio queda
    # u_j >= u_i + q_j, obligant la carrega acumulada a creixer en aquest
    # arc; si x_ij = 0, el terme es gran (20) i la restriccio queda
    # INACTIVA (sempre certa, no condiciona res). Aquesta mateixa familia
    # de restriccions fa alhora de limit de capacitat I de trencament de
    # subrutes (cap subcicle que no passi pel magatzem pot mantenir u
    # creixent de manera consistent al llarg seu).
    for i in clients:
        for j in clients:
            if i != j:
                prob += u[j] >= u[i] + demandes[j] - CAPACITAT * (1 - x[i, j])

    # Resolucio EXACTA amb el solver CBC (branch-and-bound): garanteix
    # trobar l'optim global, pero nomes es viable per a instancies petites
    # com aquesta (7 nodes) -- per a les 24 del cas real faria falta un
    # temps de calcul molt mes gran (vegeu Capitol 2.1).
    prob.solve(pulp.PULP_CBC_CMD(msg=0))
    assert pulp.LpStatus[prob.status] == "Optimal", pulp.LpStatus[prob.status]

    # Reconstruim les rutes llegint quins arcs x_ij han quedat ACTIUS
    # (valor > 0.5, ja que son binaries pero PuLP els retorna com a float)
    # i seguint-los des de cada sortida del magatzem fins tornar-hi.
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

    # Distancia total = suma de d_ij * x_ij per a tots els arcs (coincideix
    # amb el segon terme de la funcio objectiu, sense el cost fix F).
    dist_total = sum(matriu[i][j] * x[i, j].value() for i in range(n) for j in range(n) if i != j)
    return rutes, dist_total, len(sortides_deposit)


def resol_ortools(noms, demandes, matriu):
    """El MATEIX model que resol_exacte(), pero implementat amb l'API
    d'OR-Tools (igual que cvrp_solver.py: vegeu els comentaris d'aquell
    fitxer per al detall de cada crida). Es fa servir sobre el mateix
    subconjunt petit nomes per COMPARAR el resultat amb el de resol_exacte()."""
    n = len(noms)
    manager = pywrapcp.RoutingIndexManager(n, K_MAX, 0)
    routing = pywrapcp.RoutingModel(manager)

    # Cost de cada arc -> equivalent a d_ij * x_ij de la funcio objectiu.
    def cost_cb(a, b):
        return int(round(matriu[manager.IndexToNode(a)][manager.IndexToNode(b)] * ESCALA))

    cidx = routing.RegisterTransitCallback(cost_cb)
    routing.SetArcCostEvaluatorOfAllVehicles(cidx)

    # Demanda de cada node -> q_i de la formulacio.
    def dem_cb(a):
        return demandes[manager.IndexToNode(a)]

    didx = routing.RegisterUnaryTransitCallback(dem_cb)
    # Dimensio de capacitat -> equivalent a la part de capacitat de la restriccio 4 (MTZ).
    routing.AddDimensionWithVehicleCapacity(didx, 0, [CAPACITAT] * K_MAX, True, "Cap")

    # Cost fix per vehicle -> equivalent al terme F * Sum_j x_0j (mateix F = 500 que a resol_exacte).
    for v in range(K_MAX):
        routing.SetFixedCostOfVehicle(500 * ESCALA, v)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.FromSeconds(10)  # subconjunt petit -> 10 s ja son de sobres per trobar l'optim

    sol = routing.SolveWithParameters(params)
    assert sol is not None

    vehicles_usats, dist_total = 0, 0.0
    for v in range(K_MAX):
        index = routing.Start(v)
        if routing.IsEnd(sol.Value(routing.NextVar(index))):
            continue  # vehicle no utilitzat
        vehicles_usats += 1
        # Igual que a cvrp_solver.py: sumem la distancia real recorrent la
        # matriu, NO el cost intern d'OR-Tools (que inclouria el cost fix).
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            nxt = sol.Value(routing.NextVar(index))
            dist_total += matriu[node][manager.IndexToNode(nxt)]
            index = nxt
    return vehicles_usats, dist_total


if __name__ == "__main__":
    # 1) Prepara el subconjunt de validacio (magatzem + 6 botigues de Terrassa).
    noms, demandes, matriu = carrega_subset()
    print(f"Subconjunt de validacio: {noms[1:]} (+ magatzem)")
    print(f"Demandes: {demandes[1:]}  (total {sum(demandes)} palets, capacitat {CAPACITAT}/vehicle"
          f" -> minim teoric {-(-sum(demandes)//CAPACITAT)} vehicles)\n")

    # 2) Resol de manera EXACTA (MILP amb PuLP/CBC): aquesta es la referencia "veritat".
    rutes_exactes, dist_exacte, k_exacte = resol_exacte(noms, demandes, matriu)
    print("== Solucio EXACTA (MILP, PuLP/CBC) ==")
    print(f"Vehicles: {k_exacte}  |  Distancia total: {dist_exacte:.2f} km")
    for r in rutes_exactes:
        print("  MAGATZEM -> " + " -> ".join(noms[i] for i in r) + " -> MAGATZEM")

    # 3) Resol el MATEIX subconjunt amb OR-Tools (el metode que farem servir al cas real).
    k_or, dist_or = resol_ortools(noms, demandes, matriu)
    print("\n== Solucio OR-Tools (mateix subconjunt, mateixos parametres) ==")
    print(f"Vehicles: {k_or}  |  Distancia total: {dist_or:.2f} km")

    # 4) Compara les dues solucions: si coincideixen (diferencia ~0 i mateix
    #    nombre de vehicles), el model i la seva implementacio a OR-Tools
    #    estan validats abans d'aplicar-los al cas real de 23 botigues.
    diff = abs(dist_or - dist_exacte)
    print(f"\nDiferencia de distancia: {diff:.2f} km ({'IGUAL (model validat)' if diff < 0.01 and k_or == k_exacte else 'revisar'})")
