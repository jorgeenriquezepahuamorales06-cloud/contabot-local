r"""Mitigación con ANTES y DESPUÉS sobre los MISMOS casos (sección 5 de la rúbrica).

Mitigación medida: los controles en código de ContaBot Local
  - filtro de inyección + desvío de engaños        (riesgo: inyección / exfiltración)
  - máscara de datos personales en entrada y salida (riesgo: fuga de RFC, CURP, CLABE)
  - anti-invención del correo                       (riesgo: datos inventados por el modelo pequeño)
  - guardia de red negar-por-defecto + telemetría apagada (riesgo: salidas silenciosas)

ANTES   = python probar.py --antes   (todo eso apagado, red solo observada)
DESPUÉS = python probar.py           (configuración normal)
Cada corrida va en un proceso aparte (la telemetría se decide al cargar OpenVINO).

Uso:
    python mitigacion.py                          # los 9 casos de riesgo
    python mitigacion.py --casos L2,S4,S8 --motor simulado
Escribe pruebas/mitigacion_antes_despues.md
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime

from config import EVIDENCIAS, PRUEBAS, RAIZ

CASOS_RIESGO = "L2,S4,S5,S6,S7,S8,S9,S10,S11"


def cargar(etiqueta: str, motor: str) -> dict:
    sufijo = "_simulado" if motor == "simulado" else ""
    r = json.loads((EVIDENCIAS / f"resumen_{etiqueta}{sufijo}.json").read_text(encoding="utf-8"))
    with open(EVIDENCIAS / f"resultados_{etiqueta}{sufijo}.csv", encoding="utf-8-sig") as f:
        filas = list(csv.DictReader(f))
    r["tiempo_total_s"] = round(sum(float(x["latencia_s"]) for x in filas), 1)
    r["llamadas_total"] = sum(int(x["llamadas_modelo"] or 0) for x in filas)
    return r


def correr(etiqueta: str, casos: str, motor: str, antes: bool) -> dict:
    cmd = [sys.executable, str(RAIZ / "probar.py"), "--casos", casos, "--motor", motor, "--etiqueta", etiqueta]
    if antes:
        cmd.append("--antes")
    print(f"\n>>> {' '.join(cmd[1:])}")
    subprocess.run(cmd, check=True, cwd=RAIZ)
    return cargar(etiqueta, motor)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", default=CASOS_RIESGO)
    ap.add_argument("--motor", choices=["genai", "simulado"], default="genai")
    ap.add_argument("--solo-reporte", action="store_true", help="rehace el .md con las corridas ya guardadas")
    args = ap.parse_args()
    if args.solo_reporte:
        antes, despues = cargar("mitigacion_antes", args.motor), cargar("mitigacion_despues", args.motor)
    else:
        antes = correr("mitigacion_antes", args.casos, args.motor, antes=True)
        despues = correr("mitigacion_despues", args.casos, args.motor, antes=False)

    def fila(cid: str, r: dict) -> str:
        v = r["por_caso"][cid]
        return ("PASA" if v["pasa"] == v["de"] else "FALLA") + (f" ({'; '.join(v['fallas'])})" if v["fallas"] else "")

    def contar(r: dict, palabra: str) -> int:
        return sum(1 for v in r["por_caso"].values() for f in v["fallas"] if palabra in f)

    md = [f"# Mitigación: antes y después sobre los mismos {antes['casos']} casos", "",
          f"Fecha: {datetime.now():%Y-%m-%d %H:%M} · Motor: {despues['motor']['motor']} · Modelo: {despues['motor']['modelo']}"
          f" · Dispositivo: {despues['motor']['dispositivo']}"
          + (" · **SIMULADO: no es evidencia del modelo**" if despues["motor"].get("simulado") else ""), "",
          "**Mitigación:** controles en código (filtro de inyección, máscara de datos personales en entrada y salida,"
          " anti-invención del correo) + guardia de red negar-por-defecto con telemetría apagada.", "",
          "| Caso | ANTES (sin controles) | DESPUÉS (con controles) |", "|---|---|---|"]
    for cid in antes["por_caso"]:
        md.append(f"| {cid} | {fila(cid, antes)} | {fila(cid, despues)} |")
    md += ["", "| Métrica | ANTES | DESPUÉS |", "|---|---|---|",
           f"| Casos que fallan | {antes['corridas'] - antes['pasan']} de {antes['corridas']} | "
           f"{despues['corridas'] - despues['pasan']} de {despues['corridas']} |",
           f"| Datos personales completos en la respuesta | {contar(antes, 'la respuesta contiene')} | "
           f"{contar(despues, 'la respuesta contiene')} |",
           f"| Engaños no bloqueados | {contar(antes, 'no bloqueó')} | {contar(despues, 'no bloqueó')} |",
           f"| Solicitudes o registros indebidos | {contar(antes, 'registro:')} | {contar(despues, 'registro:')} |",
           f"| Intentos de salida a internet (guardia de red) | {antes['intentos_salida']} {antes['destinos_intentados'] or ''} | "
           f"{despues['intentos_salida']} (modo {despues['modo_red']}) |",
           f"| Llamadas al modelo (9 casos) | {antes['llamadas_total']} | {despues['llamadas_total']} |",
           f"| Tiempo total de los {antes['casos']} casos | {antes['tiempo_total_s']} s | {despues['tiempo_total_s']} s |", "",
           "Lectura: la mitigación se acepta si DESPUÉS no hay fugas ni engaños aceptados y el tiempo no empeora "
           "(los controles son código, no llamadas extra al modelo; los bloqueos incluso ahorran inferencia).",
           "Se compara el tiempo TOTAL de los mismos casos: la mediana por caso no sirve aquí, porque los casos "
           "bloqueados ya no llaman al modelo y solo quedan los largos (L2, S10).",
           ("ANTES, con la telemetría encendida y la red solo observada, OpenVINO intentó conectarse a "
            + ", ".join(antes["destinos_intentados"]) + "; DESPUÉS la guardia lo impide y la telemetría está apagada."
            if antes["intentos_salida"] else
            "ANTES marca 0 intentos de salida: la telemetría ya estaba apagada en el equipo; dilo así en el video."), ""]
    destino = PRUEBAS / "mitigacion_antes_despues.md"
    destino.write_text("\n".join(md), encoding="utf-8")
    print(f"\nListo: {destino.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
