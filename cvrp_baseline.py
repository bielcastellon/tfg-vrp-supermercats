"""
Fase 4 - tasca 4.1: Ruta tradicional de referencia (heuristica NO optimitzada)
================================================================================

Aquest script NO fa servir OR-Tools ni cap altre solver matematic.
El seu objectiu es simular com es dissenyarien les rutes "a ma", seguint
nomes un criteri de proximitat geografica immediata, tal com es faria
tradicionalment sense cap eina d'optimitzacio:

    1. El camio surt sempre del magatzem central.
    2. A cada pas, va a la botiga NO VISITADA mes propera a la seva
       posicio actual (criteri purament geografic -> heuristica del
       "vei mes proper" / nearest neighbor).
    3. Si la botiga mes propera no hi cap dins la capacitat restant,
       es mira la seguent mes propera que SI que hi capiga. Nomes
       quan no hi cap cap de les botigues pendents es tanca la ruta
       (el camio torna al magatzem) i s'inicia un vehicle nou.
    4. Es repeteix fins que totes les botigues han estat servides.

Aquesta heuristica "greedy" (sense backtracking, sense comparar rutes
alternatives, sense cap funcio objectiu global) es la referencia habitual
en la literatura de VRP per representar la practica "tradicional" de
repartiment per zones/proximitat, SENSE cap garantia d'optimalitat.
Serveix de punt de comparacio (Capitol 4.1-4.2 de la Memoria) per
mesurar l'estalvi de km, vehicles, temps i emissions de CO2 obtingut amb
el model CVRP optimitzat de la Fase 3 (vegeu cvrp_solver.py).

IMPORTANT: a diferencia de cvrp_solver.py (que MINIMITZA el nombre de
vehicles i despres la distancia total mitjancant un solver), aqui no es
minimitza res: cada vehicle simplement s'omple seguint el vei mes proper
fins que no hi cap cap botiga mes, sense considerar si una combinacio
diferent de botigues reduiria el nombre total de vehicles o els km.

Us:
    python3 cvrp_baseline.py       cas base (demanda de supermercats.csv)
    python3 cvrp_baseline.py 10    demanda +10 %  (el mateix codi; nomes
    python3 cvrp_baseline.py 20    demanda +20 %   canvia la demanda)
"""
import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUPERMERCATS = os.path.join(HERE, "data", "supermercats.csv")
DIST_KM = os.path.join(HERE, "data", "matriu_distancies_km.csv")

# --- Parametres del model (identics als de cvrp_solver.py per fer la
#     comparacio justa: mateixa flota/capacitat disponible, diferent
#     criteri de construccio de rutes) ---
CAPACITAT_VEHICLE = 20   # palets per vehicle


def carrega_dades():
    """Llegeix supermercats.csv i matriu_distancies_km.csv.

    Retorna (noms, demandes, matriu, idx_magatzem). Les mateixes dades que
    llegeix create_data_model() de cvrp_solver.py, per poder comparar
    directament els dos metodes.
    """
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


def augmenta_demanda(demandes, percentatge):
    """Augmenta la demanda de cada botiga un `percentatge` i arrodoneix a
    l'alca (no es poden servir mitjos palets). Es la mateixa funcio que a
    cvrp_solver.py, perque les dues rutes es comparin amb la mateixa demanda."""
    return [math.ceil(q * (100 + percentatge) / 100) for q in demandes]


def ruta_vei_mes_proper(noms, demandes, matriu, idx_magatzem, capacitat=CAPACITAT_VEHICLE):
    """Construeix les rutes amb l'heuristica del vei mes proper (greedy).

    No hi ha cap pas d'optimitzacio posterior (sense 2-opt, sense cerca
    local, sense metaheuristica): la primera decisio presa a cada pas es
    definitiva. Aixo es precisament el que la fa "no optimitzada" i la
    diferencia del model de la Fase 3.
    """
    n = len(noms)

    # Comprovacio de sanitat: si alguna botiga demana mes palets dels
    # que cap un sol vehicle, cap heuristica ni solver pot servir-la.
    for j in range(n):
        if j != idx_magatzem and demandes[j] > capacitat:
            sys.exit(f"ERROR: {noms[j]} demana {demandes[j]} palets, per sobre de la capacitat del vehicle ({capacitat}).")

    no_visitats = set(range(n)) - {idx_magatzem}
    rutes = []
    vehicle_num = 0

    while no_visitats:
        vehicle_num += 1
        actual = idx_magatzem
        carrega = 0
        dist_km = 0.0
        # cada ruta comença al magatzem amb carrega 0
        seq = [(noms[idx_magatzem], 0, 0)]

        while True:
            # candidates: botigues encara no visitades que CABEN dins
            # la capacitat restant del vehicle actual
            candidats = [j for j in no_visitats if carrega + demandes[j] <= capacitat]
            if not candidats:
                # cap botiga pendent hi cap -> es tanca la ruta
                break
            # criteri greedy: la mes propera geograficament a la posicio
            # actual (NO la que deixaria mes marge de capacitat, NI la
            # que minimitzaria el recorregut total de la ruta)
            seguent = min(candidats, key=lambda j: matriu[actual][j])
            dist_km += matriu[actual][seguent]
            carrega += demandes[seguent]
            seq.append((noms[seguent], demandes[seguent], carrega))
            no_visitats.discard(seguent)
            actual = seguent

        # tornada obligatoria al magatzem per tancar la ruta
        dist_km += matriu[actual][idx_magatzem]
        seq.append((noms[idx_magatzem], 0, carrega))

        rutes.append({
            "vehicle": vehicle_num,
            "parades": seq,
            "distancia_km": dist_km,
            "carrega_total": carrega,
        })

    return rutes


def resum(rutes):
    """Imprimeix per pantalla el resum de totes les rutes (mateix format
    que cvrp_solver.resum(), per facilitar la comparacio visual)."""
    total_km = 0.0
    total_carrega = 0
    print(f"\n{'='*70}")
    print(f"RUTA TRADICIONAL (heuristica vei mes proper, SENSE optimitzacio)")
    print(f"{'='*70}")
    for r in rutes:
        print(f"\nVehicle {r['vehicle']}: {r['distancia_km']:.2f} km | "
              f"carrega: {r['carrega_total']} palets")
        for nom, demanda, acumulat in r["parades"]:
            if demanda:
                print(f"   -> {nom} (+{demanda}, acumulat: {acumulat})")
            else:
                print(f"   -> {nom}")
        total_km += r["distancia_km"]
        total_carrega += r["carrega_total"]
    print(f"\n{'-'*70}")
    print(f"TOTAL: {len(rutes)} vehicles | {total_km:.2f} km | {total_carrega} palets servits")
    print(f"{'='*70}\n")
    return total_km, total_carrega


def desa_csv(rutes, path):
    """Desa les rutes en un CSV amb el mateix format que rutes_cvrp.csv
    (de cvrp_solver.py), per poder-les llegir amb el mateix codi
    d'analisi/comparativa (cvrp_analisi.py)."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["vehicle", "ordre", "botiga", "demanda_palets", "carrega_acumulada"])
        for r in rutes:
            for ordre, (nom, demanda, acumulat) in enumerate(r["parades"]):
                writer.writerow([r["vehicle"], ordre, nom, demanda, acumulat])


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
    # Percentatge d'augment de la demanda: 0 si no s'indica res.
    increment = int(sys.argv[1]) if len(sys.argv) > 1 else 0

    noms, demandes, matriu, idx_magatzem = carrega_dades()
    if increment > 0:
        demandes = augmenta_demanda(demandes, increment)
    print(f"Demanda: +{increment} % -> {sum(demandes)} palets")
    rutes = ruta_vei_mes_proper(noms, demandes, matriu, idx_magatzem)
    total_km, total_carrega = resum(rutes)

    # Amb la demanda augmentada, els CSV porten un nom diferent
    # (p. ex. rutes_tradicional_demanda10.csv) i no se sobreescriu el cas base.
    sufix = f"_demanda{increment}" if increment > 0 else ""
    out = os.path.join(HERE, "data", f"rutes_tradicional{sufix}.csv")
    desa_csv(rutes, out)
    print(f"Rutes desades a: {out}")

    # Resum per vehicle (km i carrega) en un CSV apart, pel mateix motiu
    # que a cvrp_solver.py: els km nomes es veien a la terminal.
    out_resum = os.path.join(HERE, "data", f"rutes_tradicional{sufix}_resum.csv")
    desa_resum_csv(rutes, out_resum)
    print(f"Resum (km per vehicle i total) desat a: {out_resum}")
