"""
Fase 4: Escenaris alternatius (com de bona es la solucio trobada?)
==================================================================

Ni OR-Tools ni el vei mes proper garanteixen l'optim. Aquest script
compara la configuracio principal (A0) amb 5 variants. Cada variant
canvia UNA sola cosa, per poder veure l'efecte de cada canvi:

    Variants d'OR-Tools (respecte de A0 = arc mes barat + cerca local guiada, 30 s):
        A1 -> sense metaheuristica: la cerca s'atura al primer optim local
        A5 -> una altra solucio inicial: insercio mes barata en paral.lel
        A9 -> mes temps de cerca: 90 s en lloc de 30 s

    Rutes tradicionals (sense cap solver):
        B0 -> vei mes proper (cvrp_baseline.py): la referencia de la memoria
        B2 -> per municipis: cada ciutat se serveix per separat, amb vei mes proper

Les variants d'OR-Tools criden la mateixa funcio `resol` de cvrp_solver.py
amb altres parametres.

Us:
    python3 cvrp_escenaris.py        (triga uns 3 minuts)

Sortida:
    taula per pantalla + data/escenaris.csv
"""
import csv
import os
import time

from cvrp_solver import create_data_model, resol, extreu_rutes, CAPACITAT_VEHICLE
from cvrp_baseline import carrega_dades, ruta_vei_mes_proper

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
SORTIDA = os.path.join(HERE, "data", "escenaris.csv")

# --- Configuracions d'OR-Tools ---
# (codi, descripcio, estrategia inicial, metaheuristica, segons de cerca)
# A0 es la configuracio de la memoria (seccio 3.6) i de l'exemple oficial
# d'OR-Tools: es la referencia contra la qual es compara tota la resta.
ESCENARIS_ORTOOLS = [
    ("A0", "Principal: arc mes barat + cerca local guiada, 30 s", "PATH_CHEAPEST_ARC", "GUIDED_LOCAL_SEARCH", 30),
    ("A1", "Sense metaheuristica (nomes descens)", "PATH_CHEAPEST_ARC", "GREEDY_DESCENT", 30),
    ("A5", "Solucio inicial per insercio mes barata en paral.lel", "PARALLEL_CHEAPEST_INSERTION", "GUIDED_LOCAL_SEARCH", 30),
    ("A9", "90 segons de cerca", "PATH_CHEAPEST_ARC", "GUIDED_LOCAL_SEARCH", 90),
]

# Ordre en que un repartidor "per zones" serviria els municipis (escenari B2).
ORDRE_MUNICIPIS = ["Terrassa", "Sabadell", "Rubí"]


def carrega_ciutats(noms):
    """Llegeix de supermercats.csv la ciutat de cada node, en el mateix
    ordre que `noms` (la fa servir l'escenari B2)."""
    with open(SUPERMERCATS, newline="", encoding="utf-8") as f:
        files = list(csv.DictReader(f))
    assert [r["nom"] for r in files] == noms
    return [r["ciutat"] for r in files]


def km_ruta(ruta, matriu, dep):
    """Km d'una ruta donada com a llista de botigues: magatzem -> ... -> magatzem."""
    seq = [dep] + ruta + [dep]
    return sum(matriu[a][b] for a, b in zip(seq, seq[1:]))


def vei_mes_proper_sobre(botigues, demandes, matriu, dep, capacitat):
    """Vei mes proper aplicat nomes al conjunt `botigues` (el mateix criteri
    que cvrp_baseline.py): a cada pas va a la botiga pendent mes propera que
    encara hi cap; quan no n'hi cap cap mes, el camio torna al magatzem.
    Retorna una llista de rutes; cada ruta es la llista de botigues en ordre."""
    pendents = set(botigues)
    rutes = []
    while pendents:
        actual, carrega, ruta = dep, 0, []
        while pendents:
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
        rutes += vei_mes_proper_sobre(botigues, demandes, matriu, dep, capacitat)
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
    ciutats = carrega_ciutats(noms)
    index = {nom: i for i, nom in enumerate(noms)}
    resultats = []  # (familia, codi, descripcio, vehicles, km, segons de calcul)

    # --- Variants d'OR-Tools ---
    for codi, desc, estrategia, meta, segons in ESCENARIS_ORTOOLS:
        print(f"Resolent {codi} ({desc})...", flush=True)
        t0 = time.time()
        manager, routing, solucio = resol(data, temps_limit_s=segons,
                                          estrategia_inicial=estrategia, metaheuristica=meta)
        sol = extreu_rutes(data, manager, routing, solucio)
        # les rutes porten noms de botiga; les passem a numeros de node per comprovar-les
        rutes = [[index[p[0]] for p in r["parades"][1:-1]] for r in sol]
        comprova(rutes, demandes, dep, CAPACITAT_VEHICLE)
        resultats.append(("OR-Tools", codi, desc, len(sol), sum(r["distancia_km"] for r in sol), time.time() - t0))

    # --- Rutes tradicionals ---
    base = ruta_vei_mes_proper(noms, demandes, matriu, dep)  # la de cvrp_baseline.py, tal qual
    resultats.append(("Tradicional", "B0", "Vei mes proper (referencia, cvrp_baseline.py)",
                      len(base), sum(r["distancia_km"] for r in base), 0.0))
    municipis = per_municipis(ciutats, demandes, matriu, dep, CAPACITAT_VEHICLE)
    comprova(municipis, demandes, dep, CAPACITAT_VEHICLE)
    resultats.append(("Tradicional", "B2", "Per municipis + vei mes proper",
                      len(municipis), sum(km_ruta(r, matriu, dep) for r in municipis), 0.0))

    # --- Taula i CSV: tot es compara amb A0, la solucio de la memoria ---
    km_ref = resultats[0][4]
    print(f"\n{'Codi':<5}{'Escenari':<55}{'Vehicles':>9}{'Km':>10}{'vs A0':>9}")
    with open(SORTIDA, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["familia", "codi", "escenari", "vehicles", "km", "diferencia_vs_A0_pct", "segons_calcul"])
        for familia, codi, desc, vehicles, km, segons in resultats:
            dif = (km - km_ref) / km_ref * 100
            print(f"{codi:<5}{desc:<55}{vehicles:>9}{km:>10.2f}{dif:>+8.1f}%")
            w.writerow([familia, codi, desc, vehicles, round(km, 2), round(dif, 1), round(segons, 1)])
    print(f"\nTaula desada a: {SORTIDA}")
