"""
Fase 4 - bloc 3 (continuacio): Escenaris de creixement de la demanda
====================================================================

La demanda de palets de cada botiga es simulada (vegeu Capitol 3.3), aixi
que convé comprovar si l'estalvi de la ruta optimitzada es manté quan la
demanda creix. Aquest script multiplica la demanda de cada botiga per un
factor (+10 % i +20 %), arrodoneix a l'alca (no hi ha mitjos palets) i
torna a calcular, amb les mateixes eines de sempre:

    - la ruta optimitzada (resol() de cvrp_solver.py, configuracio de la memoria)
    - la ruta tradicional (ruta_vei_mes_proper() de cvrp_baseline.py)

IMPORTANT sobre la flota:
    La flota real es de 14 vehicles, pero aqui es deixa al solver una flota
    de FLOTA_ESCENARIS = 20 per dos motius:
    1) Amb +20 % de demanda calen com a minim 16 vehicles (ho calcula la
       funcio vehicles_minims, un model exacte d'empaquetament), aixi que
       amb 14 no hi ha solucio.
    2) Amb +10 % calen exactament 14 vehicles, pero amb la flota justa
       (14 de 14) OR-Tools no troba cap solucio inicial factible; amb mes
       vehicles disponibles si que en troba una de 14.
    El solver continua minimitzant primer el nombre de vehicles (cost fix),
    aixi que nomes en fa servir els necessaris. La taula indica si la
    solucio cap dins la flota real de 14.

Us:
    python3 cvrp_demanda.py        (triga uns 2 minuts)

Sortida:
    taula per pantalla + data/escenaris_demanda.csv
"""
import csv
import math
import os

import pulp

from cvrp_solver import carrega_dades, resol, CAPACITAT_VEHICLE, NUM_VEHICLES
from cvrp_baseline import ruta_vei_mes_proper

HERE = os.path.dirname(os.path.abspath(__file__))
SORTIDA = os.path.join(HERE, "data", "escenaris_demanda.csv")

FLOTA_ESCENARIS = 20
# (codi, factor multiplicador de la demanda)
ESCENARIS = [("C0", 1.0), ("C1", 1.1), ("C2", 1.2)]


def km_totals(rutes):
    return sum(r["distancia_km"] for r in rutes)


def vehicles_minims(demandes_botigues, capacitat=CAPACITAT_VEHICLE):
    """Nombre minim de vehicles necessaris nomes per CAPACITAT, sense mirar
    distancies: es el problema d'empaquetament (bin packing) de repartir les
    botigues en el minim de camions sense passar de 20 palets per camio.
    Es resol de manera exacta amb PuLP + CBC (son nomes 23 botigues).

    No sempre coincideix amb total / 20 arrodonit a l'alca: si moltes botigues
    demanen mes de 10 palets, dues d'aquestes no caben juntes en un camio."""
    q = sorted(demandes_botigues, reverse=True)  # de mes gran a mes petita
    n = len(q)
    camions = range(n)  # com a molt, un camio per botiga
    prob = pulp.LpProblem("empaquetament", pulp.LpMinimize)
    usat = [pulp.LpVariable(f"usat_{c}", cat="Binary") for c in camions]
    # Com que tots els camions son iguals, la botiga b nomes pot anar als
    # camions 0..b: aixo elimina solucions repetides (les mateixes carregues
    # en camions amb un altre numero) i fa que el solver acabi en segons.
    assignat = {(b, c): pulp.LpVariable(f"a_{b}_{c}", cat="Binary") for b in range(n) for c in camions if c <= b}
    prob += pulp.lpSum(usat)
    for b in range(n):  # cada botiga va exactament en un camio
        prob += pulp.lpSum(assignat[b, c] for c in camions if c <= b) == 1
    for c in camions:  # cap camio passa de la capacitat (i nomes si s'usa)
        prob += pulp.lpSum(q[b] * assignat[b, c] for b in range(n) if c <= b) <= capacitat * usat[c]
    prob.solve(pulp.PULP_CBC_CMD(msg=0))
    assert pulp.LpStatus[prob.status] == "Optimal"
    return int(round(pulp.value(prob.objective)))


if __name__ == "__main__":
    noms, demandes, matriu, dep = carrega_dades()
    files = []
    for codi, factor in ESCENARIS:
        # El magatzem te demanda 0 i es queda a 0; la resta es multiplica i
        # s'arrodoneix a l'alca.
        dem = [math.ceil(q * factor) for q in demandes]
        total = sum(dem)
        minim = vehicles_minims([q for i, q in enumerate(dem) if i != dep])
        print(f"Resolent {codi}: demanda x{factor} = {total} palets, minim {minim} vehicles...", flush=True)
        opt = resol(noms, dem, matriu, dep, num_vehicles=FLOTA_ESCENARIS)
        trad = ruta_vei_mes_proper(noms, dem, matriu, dep)
        km_o, km_t = km_totals(opt), km_totals(trad)
        files.append([
            codi, f"+{round((factor - 1) * 100)} %", total, minim,
            len(trad), round(km_t, 2), "si" if len(trad) <= NUM_VEHICLES else "no",
            len(opt), round(km_o, 2), "si" if len(opt) <= NUM_VEHICLES else "no",
            round((km_t - km_o) / km_t * 100, 1),
        ])

    capcalera = ["codi", "increment_demanda", "palets", "vehicles_minims",
                 "vehicles_tradicional", "km_tradicional", "tradicional_cap_a_14",
                 "vehicles_optimitzada", "km_optimitzada", "optimitzada_cap_a_14",
                 "estalvi_km_pct"]
    print("\n" + " | ".join(capcalera))
    for f in files:
        print(" | ".join(str(v) for v in f))
    with open(SORTIDA, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(capcalera)
        w.writerows(files)
    print(f"\nTaula desada a: {SORTIDA}")
    print(f"(Flota real: {NUM_VEHICLES} vehicles de {CAPACITAT_VEHICLE} palets; flota deixada al solver: {FLOTA_ESCENARIS})")
