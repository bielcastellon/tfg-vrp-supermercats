"""
Fase 2 - tasca 2.3: Matriu de distancies i temps (24x24)
Crida l'endpoint Matrix d'OpenRouteService amb les 24 ubicacions
(23 botigues + magatzem) i desa dues matrius: distancia (km) i temps (min).

Requereix la variable d'entorn ORS_API_KEY amb la teva clau gratuita
(https://openrouteservice.org/dev/#/signup -> Token -> pla gratuit).

Us:
    export ORS_API_KEY="la_teva_clau_aqui"
    python3 matriu_distancies.py
"""
import csv
import os
import sys
import json
import requests

# construim els camins com a absoluts (a partir d'on es aquest fitxer), aixi l'script
# funciona executat des de qualsevol carpeta, no nomes des de ~/Desktop/TFG
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "supermercats.csv")
OUT_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "matriu_distancies_km.csv")
OUT_TIME = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "matriu_temps_min.csv")

ORS_URL = "https://api.heigit.org/openrouteservice/v2/matrix/driving-hgv"  # nou domini: cal el segment "openrouteservice/" al path


def carregar_ubicacions():
    """Llegeix el CSV i torna dues llistes paral·leles: noms de les 24 ubicacions
    i les seves coordenades, en l'ordre [longitud, latitud] que demana l'API d'ORS
    (al reves del que es habitual, que sol ser lat/lon)."""
    with open(SRC, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    noms, coords = [], []
    for row in rows:
        if not row.get("lat") or not row.get("lon"):
            sys.exit(f"ERROR: falta lat/lon per a '{row['nom']}'. Geocodifica-ho abans.")
        noms.append(row["nom"])
        coords.append([float(row["lon"]), float(row["lat"])])
    return noms, coords


def demana_matriu(coords, api_key):
    """Fa UNA sola crida a l'API amb totes les coordenades de cop (no una crida per
    parell): l'endpoint Matrix calcula els 24x24 = 576 parells en una sola peticio i
    retorna, en JSON, les dues matrius demanades (distance i duration)."""
    headers = {
        "Authorization": api_key,        # la clau d'ORS, llegida de l'entorn, mai escrita aqui
        "Content-Type": "application/json; charset=utf-8",
    }
    body = {
        "locations": coords,
        "metrics": ["distance", "duration"],  # demanem les dues metriques alhora
        "units": "km",                        # distancies en quilometres (les durades sempre venen en segons)
    }
    resp = requests.post(ORS_URL, headers=headers, json=body, timeout=60)
    if resp.status_code != 200:
        sys.exit(
            f"ERROR {resp.status_code} cridant ORS:\n{resp.text}\n\n"
            "Comprova que la clau es correcta i que no has superat el limit diari (2.000 peticions)."
        )
    return resp.json()


def desa_matriu(noms, matriu, path, decimals=3):
    """Desa una matriu (llista de llistes de numeros) com a CSV, amb els noms de les
    ubicacions com a primera fila i primera columna, perque sigui llegible directament."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([""] + noms)
        for nom_fila, fila in zip(noms, matriu):
            writer.writerow([nom_fila] + [round(v, decimals) if v is not None else "" for v in fila])


def main():
    api_key = os.environ.get("ORS_API_KEY")
    if not api_key:
        sys.exit(
            "ERROR: no trobo la variable d'entorn ORS_API_KEY.\n"
            "Fes: export ORS_API_KEY=\"la_teva_clau\"   (i torna a executar l'script)"
        )

    noms, coords = carregar_ubicacions()
    print(f"Carregades {len(noms)} ubicacions (23 botigues + magatzem). Cridant l'API d'ORS...")

    dades = demana_matriu(coords, api_key)

    distancies = dades["distances"]  # km (per 'units': 'km')
    durades_s = dades["durations"]   # ORS sempre retorna les durades en segons, encara que 'units' sigui km
    durades_min = [[v / 60 if v is not None else None for v in fila] for fila in durades_s]  # convertim a minuts

    desa_matriu(noms, distancies, OUT_DIST, decimals=3)
    desa_matriu(noms, durades_min, OUT_TIME, decimals=2)

    print(f"Matriu de distancies (km) desada a: {OUT_DIST}")
    print(f"Matriu de temps (min) desada a: {OUT_TIME}")
    print("\nFase 2 - tasca 2.3 feta. Seguent: criteri de demanda ja fet (2.4) -> Fase 3 (formulacio CVRP).")


if __name__ == "__main__":
    main()
