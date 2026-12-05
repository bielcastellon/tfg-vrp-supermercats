"""
Fase 4 - bloc 3: Escenaris alternatius (com de bona es la solucio trobada?)
============================================================================

Ni OR-Tools ni el vei mes proper garanteixen l'optim. Aquest script
canvia petites coses de cadascun dels dos metodes i recull en una sola
taula quants vehicles i quants km dona cada variant, per veure:

    Familia A (OR-Tools): si canviant l'estrategia inicial, la
        metaheuristica o el temps de cerca surt alguna solucio MILLOR
        que la de la memoria (310,49 km), o si totes van a parar al
        mateix lloc.
    Familia B (ruta tradicional): com canvia el resultat "a ma" segons
        el criteri que se segueixi (vei mes proper flexible o estricte,
        repartiment per municipis, escombrat per angle).

No hi ha cap model nou: la familia A crida la mateixa funcio `resol` de
cvrp_solver.py amb altres parametres, i la familia B son regles
senzilles de construccio de rutes, sense cap solver.

Us:
    python3 cvrp_escenaris.py        (triga uns 4 minuts)

Sortida:
    taula per pantalla + data/escenaris.csv
"""
import csv
import math
import os
import time

from cvrp_solver import create_data_model, resol, extreu_rutes, CAPACITAT_VEHICLE
from cvrp_baseline import carrega_dades, ruta_vei_mes_proper

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
SORTIDA = os.path.join(HERE, "data", "escenaris.csv")

# --- Familia A: configuracions d'OR-Tools ---
# (codi, descripcio, estrategia inicial, metaheuristica, segons de cerca)
# A0 es exactament la configuracio de la memoria (seccio 3.6): es la
# referencia contra la qual es compara tota la resta.
ESCENARIS_ORTOOLS = [
    ("A0", "Base de la memoria: arc mes barat + cerca local guiada", "PATH_CHEAPEST_ARC", "GUIDED_LOCAL_SEARCH", 30),
    ("A1", "Arc mes barat, nomes descens (sense metaheuristica)", "PATH_CHEAPEST_ARC", "GREEDY_DESCENT", 30),
    ("A2", "Estalvis (Clarke i Wright), nomes descens", "SAVINGS", "GREEDY_DESCENT", 30),
    ("A3", "Insercio mes barata en paral.lel, nomes descens", "PARALLEL_CHEAPEST_INSERTION", "GREEDY_DESCENT", 30),
    ("A4", "Estalvis + cerca local guiada", "SAVINGS", "GUIDED_LOCAL_SEARCH", 30),
    ("A5", "Insercio mes barata + cerca local guiada", "PARALLEL_CHEAPEST_INSERTION", "GUIDED_LOCAL_SEARCH", 30),
    ("A6", "Arc mes barat + recuita simulada", "PATH_CHEAPEST_ARC", "SIMULATED_ANNEALING", 30),
    ("A7", "Arc mes barat + cerca tabu", "PATH_CHEAPEST_ARC", "TABU_SEARCH", 30),
    ("A8", "Com la base pero amb nomes 2 segons de cerca", "PATH_CHEAPEST_ARC", "GUIDED_LOCAL_SEARCH", 2),
    ("A9", "Com la base pero amb 90 segons de cerca", "PATH_CHEAPEST_ARC", "GUIDED_LOCAL_SEARCH", 90),
]

# Ordre en que un repartidor "per zones" serviria els municipis (escenari B2).
ORDRE_MUNICIPIS = ["Terrassa", "Sabadell", "Rubí"]


def carrega_ciutats_i_coordenades(noms):
    """Llegeix de supermercats.csv la ciutat i les coordenades de cada node,
    en el mateix ordre que `noms` (les fan servir els escenaris B2 i B3)."""
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))
    assert [r["nom"] for r in files] == noms
    ciutats = [r["ciutat"] for r in files]
    coords = [(float(r["lat"]), float(r["lon"])) for r in files]
    return ciutats, coords


def km_ruta(ruta, matriu, dep):
    """Km d'una ruta donada com a llista de botigues: magatzem -> ... -> magatzem."""
    seq = [dep] + ruta + [dep]
    return sum(matriu[a][b] for a, b in zip(seq, seq[1:]))


def vei_mes_proper_sobre(botigues, demandes, matriu, dep, capacitat, estricte):
    """Vei mes proper aplicat nomes al conjunt `botigues`. Retorna una
    llista de rutes; cada ruta es la llista de botigues en ordre de visita.

    estricte=False -> si la mes propera no hi cap, es busca la seguent
                      mes propera que si que hi capiga (com cvrp_baseline.py).
    estricte=True  -> si la mes propera no hi cap, es tanca la ruta i
                      comenca un vehicle nou, encara que n'hi hagi d'altres
                      mes llunyanes que si que hi cabrien.
    """
    pendents = set(botigues)
    rutes = []
    while pendents:
        actual, carrega, ruta = dep, 0, []
        while pendents:
            if estricte:
                seguent = min(sorted(pendents), key=lambda j: matriu[actual][j])
                if carrega + demandes[seguent] > capacitat:
                    break
            else:
                candidats = [j for j in sorted(pendents) if carrega + demandes[j] <= capacitat]
                if not candidats:
                    break
                seguent = min(candidats, key=lambda j: matriu[actual][j])
            ruta.append(seguent)
            carrega += demandes[seguent]
            pendents.discard(seguent)
            actual = seguent
        rutes.append(ruta)
    return rutes


def per_municipis(ciutats, demandes, matriu, dep, capacitat):
    """B2: cada municipi es reparteix per separat (cap vehicle barreja
    botigues de dues ciutats); dins de cada municipi, vei mes proper."""
    rutes = []
    for ciutat in ORDRE_MUNICIPIS:
        botigues = [i for i, c in enumerate(ciutats) if c == ciutat and i != dep]
        rutes += vei_mes_proper_sobre(botigues, demandes, matriu, dep, capacitat, estricte=False)
    return rutes


def escombrat(coords, demandes, matriu, dep, capacitat):
    """B3: metode de l'escombrat (sweep). S'ordenen les botigues per
    l'angle amb que es veuen des del magatzem, com si una agulla de
    rellotge anes girant, i es van carregant en aquest ordre; quan la
    seguent no hi cap, es tanca el vehicle. Dins de cada vehicle, l'ordre
    de visita es el del vei mes proper."""
    lat0, lon0 = coords[dep]

    def angle(i):
        lat, lon = coords[i]
        # cos(lat0) corregeix que un grau de longitud son menys km que un de latitud
        return math.atan2(lat - lat0, (lon - lon0) * math.cos(math.radians(lat0)))

    ordre = sorted((i for i in range(len(coords)) if i != dep), key=angle)
    grups, grup, carrega = [], [], 0
    for i in ordre:
        if carrega + demandes[i] > capacitat:
            grups.append(grup)
            grup, carrega = [], 0
        grup.append(i)
        carrega += demandes[i]
    grups.append(grup)

    rutes = []
    for g in grups:
        rutes += vei_mes_proper_sobre(g, demandes, matriu, dep, capacitat, estricte=False)
    return rutes


def comprova(rutes, demandes, dep, capacitat):
    """Comprovacio de seguretat: totes les botigues una sola vegada i cap
    vehicle per sobre de la capacitat. Si falla, el resultat no es valid."""
    visitades = sorted(i for r in rutes for i in r)
    assert visitades == [i for i in range(len(demandes)) if i != dep], "hi ha botigues repetides o sense servir"
    assert all(sum(demandes[i] for i in r) <= capacitat for r in rutes), "algun vehicle supera la capacitat"


if __name__ == "__main__":
    noms, demandes, matriu, dep = carrega_dades()
    data = create_data_model()  # les mateixes dades, en el format de l'exemple oficial d'OR-Tools
    ciutats, coords = carrega_ciutats_i_coordenades(noms)
    index = {nom: i for i, nom in enumerate(noms)}
    resultats = []  # (familia, codi, descripcio, vehicles, km, segons de calcul)

    # --- Familia A: OR-Tools ---
    for codi, desc, estrategia, meta, segons in ESCENARIS_ORTOOLS:
        print(f"Resolent {codi} ({desc})...", flush=True)
        t0 = time.time()
        manager, routing, solucio = resol(data, temps_limit_s=segons,
                                          estrategia_inicial=estrategia, metaheuristica=meta)
        sol = extreu_rutes(data, manager, routing, solucio)
        # `resol` torna cada ruta amb noms; les passem a index per comprovar-les
        rutes = [[index[p[0]] for p in r["parades"][1:-1]] for r in sol]
        comprova(rutes, demandes, dep, CAPACITAT_VEHICLE)
        resultats.append(("OR-Tools", codi, desc, len(sol), sum(r["distancia_km"] for r in sol), time.time() - t0))

    # --- Familia B: ruta tradicional ---
    base = ruta_vei_mes_proper(noms, demandes, matriu, dep)  # la de cvrp_baseline.py, tal qual
    totes = [i for i in range(len(noms)) if i != dep]
    variants = [
        ("B0", "Base: vei mes proper flexible (cvrp_baseline.py)", None),
        ("B1", "Vei mes proper estricte", vei_mes_proper_sobre(totes, demandes, matriu, dep, CAPACITAT_VEHICLE, estricte=True)),
        ("B2", "Per municipis + vei mes proper", per_municipis(ciutats, demandes, matriu, dep, CAPACITAT_VEHICLE)),
        ("B3", "Escombrat per angle des del magatzem", escombrat(coords, demandes, matriu, dep, CAPACITAT_VEHICLE)),
    ]
    for codi, desc, rutes in variants:
        if rutes is None:
            resultats.append(("Tradicional", codi, desc, len(base), sum(r["distancia_km"] for r in base), 0.0))
        else:
            comprova(rutes, demandes, dep, CAPACITAT_VEHICLE)
            resultats.append(("Tradicional", codi, desc, len(rutes), sum(km_ruta(r, matriu, dep) for r in rutes), 0.0))

    # --- Taula i CSV: tot es compara amb A0, la solucio de la memoria ---
    km_ref = resultats[0][4]
    print(f"\n{'Codi':<5}{'Escenari':<58}{'Vehicles':>9}{'Km':>10}{'vs A0':>9}")
    with open(SORTIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["familia", "codi", "escenari", "vehicles", "km", "diferencia_vs_A0_pct", "segons_calcul"])
        for familia, codi, desc, vehicles, km, segons in resultats:
            dif = (km - km_ref) / km_ref * 100
            print(f"{codi:<5}{desc:<58}{vehicles:>9}{km:>10.2f}{dif:>+8.1f}%")
            w.writerow([familia, codi, desc, vehicles, round(km, 2), round(dif, 1), round(segons, 1)])
    print(f"\nTaula desada a: {SORTIDA}")
