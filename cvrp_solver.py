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

IMPORTANT sobre com es llegeix aquest fitxer:
    OR-Tools no exposa les variables x_ij (arc actiu) ni u_i (carrega
    acumulada) de la formulacio del 3.5 com a objectes explicits: en
    comptes d'aixo, dona una API d'alt nivell (callbacks + "dimensions")
    que el solver tradueix internament a un problema equivalent. Els
    comentaris de cada bloc indiquen a quina part de la formulacio
    correspon cada crida. Per veure la formulacio implementada de manera
    LITERAL (amb x_ij i u_i com a variables explicites), vegeu
    cvrp_validacio.py, que resol el mateix model amb PuLP (MILP exacte).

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

# --- Parametres del model (vegeu "Conjunts i parametres" del Capitol 3.5) ---
CAPACITAT_VEHICLE = 20   # palets -> Q de la formulacio
NUM_VEHICLES = 14        # flota disponible (cota superior) -> |K| de la formulacio
COST_FIX_PER_VEHICLE = 100_000  # -> F de la funcio objectiu (molt mes gran que qualsevol ruta real, ~centenars de km)
ESCALA = 1000             # OR-Tools nomes treballa amb costos ENTERS -> multipliquem km * 1000 per no perdre precisio (el cost intern queda en "metres enters")


def carrega_dades():
    """Llegeix supermercats.csv (noms + demanda) i la matriu de distancies,
    assegurant que l'ordre de files/columnes coincideix amb el del CSV
    (el mateix ordre que fa servir matriu_distancies.py de la Fase 2).

    Retorna:
        noms         -- llista de 24 noms (23 botigues + magatzem), en l'ordre
                         del CSV; la seva POSICIO en aquesta llista es l'index
                         de node (0..23) que fa servir tota la resta del codi
                         -- es l'equivalent practic del conjunt N = {0,...,n}
                         de la formulacio.
        demandes     -- llista paral·lela de demandes (q_i de la formulacio;
                         q_0 = 0 pel magatzem, ja que la seva fila al CSV
                         te la columna de demanda buida).
        matriu       -- matriu 24x24 de distancies en km; matriu[i][j] = d_ij
                         de la formulacio (distancia asimetrica, Fase 2).
        idx_magatzem -- index del node 0 (magatzem) dins de `noms`/`matriu`.
    """
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))

    noms = [r["nom"] for r in files]
    demandes = [int(r["demanda_palets"]) if r["demanda_palets"] else 0 for r in files]

    with open(DIST_KM, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)[1:]
        matriu = [[float(v) for v in row[1:]] for row in reader]

    # Comprovacio de seguretat: si l'ordre de noms de la matriu no coincideix
    # EXACTAMENT amb l'ordre de supermercats.csv, qualsevol index que fem
    # servir despres apuntaria a la botiga equivocada sense donar cap error
    # visible -- per aixo es un assert i no un simple "if".
    assert header == noms, "L'ordre de la matriu de distancies no coincideix amb supermercats.csv"

    idx_magatzem = noms.index("Magatzem Central Vallès Distribució")
    return noms, demandes, matriu, idx_magatzem


def resol(noms, demandes, matriu, idx_deposit, num_vehicles=NUM_VEHICLES, capacitat=CAPACITAT_VEHICLE,
          temps_limit_s=30, estrategia_inicial="PATH_CHEAPEST_ARC", metaheuristica="GUIDED_LOCAL_SEARCH"):
    """Construeix i resol el model CVRP amb OR-Tools.

    Cada bloc d'aquesta funcio implementa una part concreta de la
    formulacio matematica del Capitol 3.5; el comentari de cada bloc ho
    indica explicitament.
    """
    n = len(noms)

    # RoutingIndexManager crea la capa d'indexacio propia d'OR-Tools: els seus
    # "index" interns NO son els mateixos que els index de node 0..n-1 que fem
    # servir a `noms`/`demandes`/`matriu` -- per aixo totes les callbacks de
    # sota fan manager.IndexToNode(...) abans de llegir les nostres dades.
    # El tercer argument (idx_deposit) li diu quin node es el deposit/magatzem.
    manager = pywrapcp.RoutingIndexManager(n, num_vehicles, idx_deposit)
    # RoutingModel es l'objecte que representara TOTES les rutes alhora
    # (equivalent a resoldre per a totes les x_ij i u_i simultaniament).
    routing = pywrapcp.RoutingModel(manager)

    # --- Cost de cada arc: equivalent al terme Sum_i Sum_j d_ij * x_ij ---
    # En lloc d'una variable x_ij amb coeficient d_ij a la funcio objectiu,
    # OR-Tools vol una funcio que, donat un arc (from_index, to_index) en la
    # seva indexacio interna, retorni el seu cost. El solver l'aplicara
    # automaticament a l'arc entre dos nodes consecutius de QUALSEVOL ruta
    # que construeixi -- no cal declarar-la per cada arc possible.
    def cost_callback(from_index, to_index):
        i = manager.IndexToNode(from_index)
        j = manager.IndexToNode(to_index)
        return int(round(matriu[i][j] * ESCALA))  # km -> enter (ESCALA), com exigeix OR-Tools

    cost_idx = routing.RegisterTransitCallback(cost_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(cost_idx)  # el mateix cost per a tots els vehicles (flota homogenia)

    # --- Restriccio de capacitat: equivalent a la part de capacitat de la restriccio 4 (MTZ) ---
    # A la formulacio, u_i (carrega acumulada en arribar a i) es manté dins
    # de [q_i, Q] mitjancant la desigualtat MTZ. OR-Tools no fa servir
    # desigualtats explicites: en comptes d'aixo, es declara una "dimensio"
    # (una quantitat que s'acumula al llarg de la ruta) amb un limit maxim.
    # El solver la manté per sota del limit ell mateix -- es literalment el
    # mateix paper que fa u_i, pero gestionat pel motor intern d'OR-Tools
    # en lloc d'una desigualtat que escrivim nosaltres.
    def demanda_callback(from_index):
        node = manager.IndexToNode(from_index)
        return demandes[node]  # q_i de la formulacio

    demanda_idx = routing.RegisterUnaryTransitCallback(demanda_callback)
    routing.AddDimensionWithVehicleCapacity(
        demanda_idx,
        0,                                  # "slack": marge addicional per node; 0 perque no en necessitem
        [capacitat] * num_vehicles,         # limit superior de la dimensio per a cada vehicle -> Q de la formulacio
        True,                               # comenca cada ruta amb la dimensio a 0 (el vehicle surt buit del magatzem)
        "Capacitat",                        # nom intern de la dimensio (per referenciar-la si calgues mes endavant)
    )

    # --- Objectiu de dos nivells: equivalent al terme F * Sum_j x_0j ---
    # Cada vegada que el solver decideix obrir una ruta nova (fer servir un
    # vehicle mes), se li suma aquest cost fix molt gran al cost total. Com
    # que F (100.000) es molt mes gran que qualsevol distancia real possible
    # (desenes de km), el solver sempre prefereix repartir botigues entre
    # menys vehicles abans que n'obri un de nou -- exactament el mateix
    # efecte que el terme F * Sum_j x_0j de la funcio objectiu del 3.5.
    for v in range(num_vehicles):
        routing.SetFixedCostOfVehicle(COST_FIX_PER_VEHICLE, v)

    # --- Estrategia de cerca (no hi ha branch-and-bound exacte per a 24 nodes) ---
    # PATH_CHEAPEST_ARC: construeix una primera solucio rapida afegint, a
    # cada pas, l'arc mes curt disponible (heuristica constructiva).
    # GUIDED_LOCAL_SEARCH: a partir d'aquella solucio inicial, la va
    # millorant durant fins a `temps_limit_s` segons provant moviments
    # (intercanviar o reordenar parades entre rutes) i penalitzant els arcs
    # que es queden "atrapats" en optims locals perque el solver en provi
    # d'altres. Es la mateixa familia de metodes justificada al Capitol 2.1
    # per a instancies massa grans per a un metode exacte.
    params = pywrapcp.DefaultRoutingSearchParameters()
    # L'estrategia inicial i la metaheuristica arriben com a text (el nom que
    # els dona OR-Tools) i getattr les converteix a la constant corresponent.
    # Per defecte son les mateixes de sempre (PATH_CHEAPEST_ARC +
    # GUIDED_LOCAL_SEARCH), de manera que `python3 cvrp_solver.py` dona el
    # mateix resultat que abans; cvrp_escenaris.py les canvia per provar
    # altres configuracions sense haver de duplicar aquesta funcio.
    params.first_solution_strategy = getattr(routing_enums_pb2.FirstSolutionStrategy, estrategia_inicial)
    params.local_search_metaheuristic = getattr(routing_enums_pb2.LocalSearchMetaheuristic, metaheuristica)
    params.time_limit.FromSeconds(temps_limit_s)

    solucio = routing.SolveWithParameters(params)
    if solucio is None:
        sys.exit("ERROR: el solver no ha trobat cap solucio factible (revisa capacitat/flota).")

    # --- Extraccio de resultats: reconstruim cada ruta node a node ---
    # Numerem els vehicles UTILITZATS de manera seguida (1, 2, 3...) amb un
    # comptador apart (vehicle_num), en lloc de fer servir directament
    # l'index intern v+1. Si es fes servir v+1, el numero de vehicle series
    # la posicio que OR-Tools li ha assignat dins la flota de 14 possibles,
    # i com que el solver no fa servir necessariament els primers N vehicles
    # (per exemple, pot deixar sense fer servir el vehicle 4 i el 5, i fer
    # servir en canvi el 6), la numeracio sortiria amb salts (1, 2, 3, 6,
    # 7...) -- semblant un error tot i que el total de vehicles i km sigui
    # correcte igualment. Amb vehicle_num, la llista sempre es 1, 2, 3...
    # fins al nombre real de vehicles utilitzats, sense salts.
    rutes = []
    vehicle_num = 0
    for v in range(num_vehicles):
        index = routing.Start(v)
        if routing.IsEnd(solucio.Value(routing.NextVar(index))):
            continue  # el vehicle v no s'ha fet servir (surt directament cap al final, sense visitar cap node)
        vehicle_num += 1

        # Distancia real de la ruta: sumem directament la matriu km, NO
        # routing.GetArcCostForVehicle() -- aquell cost inclou tambe el
        # cost fix per vehicle (SetFixedCostOfVehicle), carregat sobre el
        # primer arc de la ruta, que falsejaria la distancia real recorreguda
        # (un bug real que vam detectar: inflava el total de 310,49 km a
        # 1410,49 km, exactament 11 x 100 km de mes -- un cost fix per cada
        # un dels 11 vehicles utilitzats). Per aixo recalculem la distancia
        # "a ma" a partir de `matriu`, separant del tot el cost fix (que
        # nomes serveix per decidir quants vehicles obrir) de la metrica
        # real que volem reportar (quilometres recorreguts).
        seq, carrega, dist_km = [], 0, 0.0
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            carrega += demandes[node]
            seq.append((noms[node], demandes[node], carrega))
            prev_node = node
            index = solucio.Value(routing.NextVar(index))
            node = manager.IndexToNode(index)
            dist_km += matriu[prev_node][node]
        seq.append((noms[node], 0, carrega))  # darrera parada = torna al magatzem (demanda 0, carrega sense canvis)
        rutes.append({"vehicle": vehicle_num, "parades": seq, "distancia_km": dist_km, "carrega_total": carrega})

    return rutes


def resum(rutes):
    """Imprimeix per pantalla un resum llegible de les rutes trobades
    (nombre de vehicles, distancia total, carrega total i el detall de
    cada ruta amb les seves parades en ordre)."""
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
    """Desa el resultat en format llarg (una fila per parada) a
    data/rutes_cvrp.csv: vehicle, ordre dins la ruta, botiga, demanda
    d'aquella parada i carrega acumulada del vehicle fins aquell punt.
    Aquest CSV es el que llegeix despres mapa_rutes.py per dibuixar-les."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicle", "ordre_parada", "botiga", "demanda_palets", "carrega_acumulada_palets"])
        for r in rutes:
            for i, (nom, demanda, acumulada) in enumerate(r["parades"]):
                w.writerow([r["vehicle"], i, nom, demanda, acumulada])


def desa_resum_csv(rutes, path):
    """Desa un resum per vehicle (km i carrega totals) en un CSV apart.
    El fitxer de parades (desa_csv) no inclou cap columna de distancia
    -- els km nomes es veien impresos per pantalla (resum()) i no
    quedaven guardats enlloc. Aquest fitxer soluciona exactament aixo:
    es pot obrir amb Excel/Numbers i veure els km (i el total general)
    sense haver de tornar a executar l'script ni mirar la terminal."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicle", "distancia_km", "carrega_total_palets", "num_parades"])
        total_km = 0.0
        total_carrega = 0
        for r in rutes:
            num_parades = len(r["parades"]) - 2  # sense comptar les 2 visites al magatzem (inici/final)
            w.writerow([r["vehicle"], round(r["distancia_km"], 2), r["carrega_total"], num_parades])
            total_km += r["distancia_km"]
            total_carrega += r["carrega_total"]
        w.writerow(["TOTAL", round(total_km, 2), total_carrega, ""])


if __name__ == "__main__":
    # 1) Carrega les dades de la Fase 2 (noms, demandes, matriu de distancies).
    noms, demandes, matriu, idx_deposit = carrega_dades()
    print(f"Carregades {len(noms)} ubicacions (23 botigues + magatzem). Resolent el CVRP amb OR-Tools...\n")
    # 2) Construeix i resol el model (vegeu la funcio `resol` per al detall de cada pas).
    rutes = resol(noms, demandes, matriu, idx_deposit)
    # 3) Mostra el resultat per pantalla.
    total_km, total_carrega = resum(rutes)

    # 4) Desa el resultat a CSV perque mapa_rutes.py el pugui dibuixar.
    out = os.path.join(HERE, "data", "rutes_cvrp.csv")
    desa_csv(rutes, out)
    print(f"\nRutes desades a: {out}")

    # 5) Desa tambe un resum per vehicle (km i carrega) en un CSV apart,
    #    perque els totals es puguin veure directament a Excel/Numbers
    #    sense haver de mirar la terminal ni comptar els trams a ma.
    out_resum = os.path.join(HERE, "data", "rutes_cvrp_resum.csv")
    desa_resum_csv(rutes, out_resum)
    print(f"Resum (km per vehicle i total) desat a: {out_resum}")

    print("\nFase 3 - tasca 3.6 (cas real) feta. Seguent: 3.6 validacio en subconjunt petit -> Fase 4 (analisi i comparativa).")
