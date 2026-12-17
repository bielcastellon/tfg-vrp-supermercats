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
    1) Amb +20 % de demanda, OR-Tools necessita 16 vehicles, aixi que amb
       una flota de 14 no troba cap solucio.
    2) Amb +10 % en necessita 14, pero amb la flota justa (14 de 14)
       OR-Tools no troba cap solucio inicial factible; amb mes vehicles
       disponibles si que en troba una de 14.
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

from cvrp_solver import create_data_model, resol, extreu_rutes, CAPACITAT_VEHICLE, NUM_VEHICLES
from cvrp_baseline import carrega_dades, ruta_vei_mes_proper

HERE = os.path.dirname(os.path.abspath(__file__))
SORTIDA = os.path.join(HERE, "data", "escenaris_demanda.csv")

FLOTA_ESCENARIS = 20
# (codi, factor multiplicador de la demanda)
ESCENARIS = [("C0", 1.0), ("C1", 1.1), ("C2", 1.2)]


def km_totals(rutes):
    return sum(r["distancia_km"] for r in rutes)


def cota_inferior(total_palets, capacitat=CAPACITAT_VEHICLE):
    """Cota inferior del nombre de vehicles: el total de palets dividit per
    la capacitat d'un camio, arrodonit a l'alca. Cap solucio pot fer servir
    menys vehicles, pero de vegades en calen mes: si moltes botigues demanen
    mes de 10 palets, dues d'aquestes no caben juntes en un mateix camio."""
    return math.ceil(total_palets / capacitat)


if __name__ == "__main__":
    noms, demandes, matriu, dep = carrega_dades()
    files = []
    for codi, factor in ESCENARIS:
        # El magatzem te demanda 0 i es queda a 0; la resta es multiplica i
        # s'arrodoneix a l'alca.
        dem = [math.ceil(q * factor) for q in demandes]
        total = sum(dem)
        cota = cota_inferior(total)
        print(f"Resolent {codi}: demanda x{factor} = {total} palets (cota inferior: {cota} vehicles)...", flush=True)
        # Les dades de l'exemple oficial, amb la demanda i la flota de l'escenari.
        data = create_data_model()
        data["demands"] = dem
        data["num_vehicles"] = FLOTA_ESCENARIS
        data["vehicle_capacities"] = [CAPACITAT_VEHICLE] * FLOTA_ESCENARIS
        manager, routing, solucio = resol(data)
        opt = extreu_rutes(data, manager, routing, solucio)
        trad = ruta_vei_mes_proper(noms, dem, matriu, dep)
        km_o, km_t = km_totals(opt), km_totals(trad)
        files.append([
            codi, f"+{round((factor - 1) * 100)} %", total, cota,
            len(trad), round(km_t, 2), "si" if len(trad) <= NUM_VEHICLES else "no",
            len(opt), round(km_o, 2), "si" if len(opt) <= NUM_VEHICLES else "no",
            round((km_t - km_o) / km_t * 100, 1),
        ])

    capcalera = ["codi", "increment_demanda", "palets", "cota_inferior_vehicles",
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
