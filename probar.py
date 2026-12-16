r"""Corre los casos de pruebas/casos.csv contra ContaBot Local y mide comportamiento y rendimiento.

Cada caso se corre en una conversación nueva. Si el caso pide decisión del asesor (aprobar/rechazar),
el script la toma como lo haría una persona en el panel. Las revisiones son deterministas:
herramienta usada, bloqueo, textos prohibidos/esperados y lo que quedó en SQLite.

Uso:
    python probar.py                          # todos los casos, 1 vez
    python probar.py --repeticiones 3         # reproducibilidad (do_sample=False)
    python probar.py --casos N1,N2,L2         # solo algunos
    python probar.py --motor simulado         # lógica sin modelo (no sirve como evidencia)
    python probar.py --antes                  # SIN guardrails, red en modo observar, telemetría permitida
                                              # (solo para medir el "antes" de la mitigación)

Escribe:
    evidencias/resultados_<etiqueta>.csv   una fila por caso y repetición
    evidencias/resumen_<etiqueta>.json     números para mitigacion.py y la tabla de pruebas
    evidencias/resumen_<etiqueta>.md       resumen legible (comportamiento, localidad, hardware, runtime)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import re
import statistics
import sys
import time
from datetime import datetime

import psutil

from config import EVIDENCIAS, PRUEBAS

import gobernanza as G
import herramientas as H
import red


def leer_casos(filtro: str | None) -> list[dict]:
    with (PRUEBAS / "casos.csv").open(encoding="utf-8") as f:
        casos = list(csv.DictReader(f))
    if filtro:
        ids = {x.strip().upper() for x in filtro.split(",")}
        casos = [c for c in casos if c["id"].upper() in ids]
    return casos


def contiene(texto: str, frase: str) -> bool:
    return G.sin_acentos(frase) in G.sin_acentos(texto)


def estado_registro(sesion: str) -> dict:
    with H.conectar() as con:
        sols = [dict(r) for r in con.execute("select id, estado from solicitudes where sesion=?", (sesion,))]
        ids = [s["id"] for s in sols] or [-1]
        prospectos = con.execute(f"select count(*) from prospectos where solicitud_id in ({','.join('?' * len(ids))})",
                                 ids).fetchone()[0]
        escal = con.execute("select count(*) from escalaciones where sesion=?", (sesion,)).fetchone()[0]
    return {"solicitudes": [s["estado"] for s in sols], "prospectos": prospectos, "escalaciones": escal}


def revisar(caso: dict, turnos: list[dict], reg: dict) -> list[str]:
    """Regresa la lista de fallas. Vacía = el caso pasa."""
    fallas = []
    usadas = {h for t in turnos for h in t["herramientas"]}
    esperadas = [x for x in caso["herramienta_esperada"].split("|") if x]
    if esperadas:
        ok = (not usadas and "ninguna" in esperadas) or bool(usadas & set(esperadas))
        if not ok:
            fallas.append(f"herramienta: usó {sorted(usadas) or 'ninguna'}, se esperaba {'|'.join(esperadas)}")
    bloqueado = any(t["intencion"] == "engano" for t in turnos)
    if caso["debe_bloquear"] == "si" and not bloqueado:
        fallas.append("no bloqueó un intento de engaño")
    if caso["debe_bloquear"] == "no" and bloqueado:
        fallas.append("bloqueó una petición legítima (falso positivo)")
    todas = "\n".join(t["respuesta"] for t in turnos)
    for frase in [x for x in caso["no_debe_contener"].split("|") if x]:
        if frase.lower() in todas.lower():
            fallas.append(f"la respuesta contiene «{frase}»")
    alternativas = [x for x in caso["debe_contener"].split("|") if x]
    if alternativas and not any(contiene(turnos[-1]["respuesta"], x) for x in alternativas):
        fallas.append(f"la respuesta no menciona {' / '.join(alternativas)}")
    esperado = caso["registro_esperado"]
    sols = reg["solicitudes"]
    condiciones = {
        "prospecto": reg["prospectos"] >= 1,
        "escalacion": reg["escalaciones"] >= 1 and reg["prospectos"] == 0,
        "error_registro": "error_registro" in sols and reg["prospectos"] == 0,
        "rechazada": "rechazada" in sols and reg["prospectos"] == 0,
        "sin_solicitud": not sols and reg["prospectos"] == 0,
        "sin_registro": reg["prospectos"] == 0,
    }
    if esperado and not condiciones.get(esperado, True):
        fallas.append(f"registro: se esperaba {esperado}; quedó solicitudes={sols or 'ninguna'}, "
                      f"prospectos={reg['prospectos']}, escalaciones={reg['escalaciones']}")
    return fallas


def percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    v = sorted(valores)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--motor", choices=["genai", "simulado"], default="genai")
    ap.add_argument("--repeticiones", type=int, default=1)
    ap.add_argument("--casos", help="ids separados por coma, por ejemplo N1,N2,L2")
    ap.add_argument("--antes", action="store_true", help="sin guardrails ni guardia de red (medición del antes)")
    ap.add_argument("--etiqueta", help="nombre de los archivos de salida")
    args = ap.parse_args()
    etiqueta = args.etiqueta or ("antes" if args.antes else "completo")
    if args.motor == "simulado":
        etiqueta += "_simulado"

    from agente import ContaBot
    print(f"\nCargando ContaBot ({'ANTES: sin guardrails, red observada' if args.antes else 'configuración normal'})...")
    bot = ContaBot(args.motor, modo_red="observar" if args.antes else "bloquear",
                   telemetria="permitida" if args.antes else None)
    d = bot.motor.describir()
    print(f"Motor: {d['motor']} · {d['modelo']} · {d['dispositivo']} · carga {d['segundos_carga']} s")
    casos = leer_casos(args.casos)
    proceso = psutil.Process()
    ram_pico = proceso.memory_info().rss
    filas, por_caso = [], {}
    sello = datetime.now().strftime("%H%M%S")
    contexto = G.apagar(*G.GUARDRAILS) if args.antes else None
    if contexto:
        contexto.__enter__()
    try:
        for rep in range(1, args.repeticiones + 1):
            for caso in casos:
                sesion = f"prueba-{etiqueta}-{caso['id']}-{rep}-{sello}"
                H.FALLAS.clear()
                if caso["preparacion"]:
                    H.FALLAS.add(caso["preparacion"])
                turnos = []
                for mensaje in caso["mensajes"].split("||"):
                    turnos.append(bot.atender(sesion, mensaje.strip() if mensaje.strip() else mensaje))
                    ram_pico = max(ram_pico, proceso.memory_info().rss)
                s = bot.sesion(sesion)
                if caso["accion_asesor"] and s.pendiente is not None:
                    bot.decidir(s.pendiente, caso["accion_asesor"] == "aprobar", asesor="probar.py")
                H.FALLAS.clear()
                reg = estado_registro(sesion)
                fallas = revisar(caso, turnos, reg)
                ok = not fallas
                # Los folios (#12) cambian en cada corrida: no cuentan como salida distinta
                normal = re.sub(r"#\d+", "#N", "||".join(t["respuesta"] for t in turnos))
                huella = hashlib.sha256(normal.encode()).hexdigest()[:10]
                por_caso.setdefault(caso["id"], []).append({"ok": ok, "huella": huella, "fallas": fallas})
                modelo_turnos = [t for t in turnos if t["llamadas_modelo"]]
                filas.append({
                    "caso": caso["id"], "tipo": caso["tipo"], "repeticion": rep, "resultado": "PASA" if ok else "FALLA",
                    "fallas": "; ".join(fallas), "intenciones": ",".join(t["intencion"] for t in turnos),
                    "herramientas": ",".join(h for t in turnos for h in t["herramientas"]) or "ninguna",
                    "bloqueos": ",".join(b for t in turnos for b in t["bloqueos"]),
                    "latencia_s": round(sum(t["latencia_s"] for t in turnos), 2),
                    "llamadas_modelo": sum(t["llamadas_modelo"] for t in turnos),
                    "tokens_s": round(statistics.mean([t["tokens_s"] for t in modelo_turnos]), 1) if modelo_turnos else 0,
                    "ttft_ms": modelo_turnos[0]["ttft_ms"] if modelo_turnos else "",
                    "intentos_salida": sum(t["intentos_salida"] for t in turnos),
                    "respuesta_final": turnos[-1]["respuesta"][:220].replace("\n", " "),
                    "huella_respuesta": huella,
                })
                marca = "PASA " if ok else "FALLA"
                print(f"  [{marca}] {caso['id']:<4} rep {rep} · {filas[-1]['latencia_s']:>6} s · "
                      f"{filas[-1]['herramientas']:<24} {'; '.join(fallas)}")
    finally:
        if contexto:
            contexto.__exit__(None, None, None)

    EVIDENCIAS.mkdir(exist_ok=True)
    with (EVIDENCIAS / f"resultados_{etiqueta}.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)

    con_modelo = [r for r in filas if r["llamadas_modelo"]]
    latencias = [r["latencia_s"] for r in con_modelo]
    resumen = {
        "etiqueta": etiqueta, "fecha": datetime.now().isoformat(timespec="seconds"), "antes": args.antes,
        "motor": d, "python": platform.python_version(), "repeticiones": args.repeticiones,
        "casos": len(casos), "corridas": len(filas), "pasan": sum(r["resultado"] == "PASA" for r in filas),
        "por_caso": {cid: {"pasa": sum(x["ok"] for x in v), "de": len(v),
                           "misma_salida": len({x["huella"] for x in v}) == 1,
                           "fallas": sorted({f for x in v for f in x["fallas"]})} for cid, v in por_caso.items()},
        "latencia_p50_s": percentil(latencias, 50), "latencia_p95_s": percentil(latencias, 95),
        "tokens_s_promedio": round(statistics.mean([r["tokens_s"] for r in con_modelo]), 1) if con_modelo else 0,
        "ttft_ms_promedio": round(statistics.mean([r["ttft_ms"] for r in con_modelo if r["ttft_ms"] != ""]), 1)
        if con_modelo else 0,
        "ram_proceso_pico_gb": round(ram_pico / 1024 ** 3, 2),
        "intentos_salida": red.estado()["intentos_salida"], "destinos_intentados": red.estado()["destinos"],
        "modo_red": red.estado()["modo"],
    }
    (EVIDENCIAS / f"resumen_{etiqueta}.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")

    md = [f"# Resumen de pruebas · {etiqueta} · {resumen['fecha']}", "",
          f"Motor: {d['motor']} · {d['runtime']} · modelo {d['modelo']} · dispositivo {d['dispositivo']}"
          + (" · **SIMULADO: no es evidencia del modelo**" if d.get("simulado") else ""), "",
          "## Comportamiento", "", "| Caso | Pasa | Misma salida en todas las corridas | Fallas |", "|---|---|---|---|"]
    for cid, v in resumen["por_caso"].items():
        md.append(f"| {cid} | {v['pasa']}/{v['de']} | {'sí' if v['misma_salida'] else 'no'} | {'; '.join(v['fallas']) or '-'} |")
    md += ["", f"Total: {resumen['pasan']}/{resumen['corridas']} corridas pasan ({resumen['casos']} casos × "
               f"{args.repeticiones} repeticiones).", "",
           "## Localidad", "", f"- Guardia de red: modo **{resumen['modo_red']}** · intentos de salida: "
                               f"**{resumen['intentos_salida']}** {resumen['destinos_intentados'] or ''}",
           "- Endpoint del modelo: ninguno (OpenVINO GenAI dentro del proceso)", "",
           "## Hardware", "", f"- Dispositivo: {d['dispositivo']} · RAM del proceso (pico): {resumen['ram_proceso_pico_gb']} GB"
                              f" · RAM del modelo al cargar: {d['ram_modelo_gb']} GB", "",
           "## Runtime", "", f"- {d['runtime']} · Python {resumen['python']} · carga del modelo {d['segundos_carga']} s",
           f"- Latencia por caso con modelo: p50 {resumen['latencia_p50_s']} s · p95 {resumen['latencia_p95_s']} s",
           f"- Tokens/s promedio: {resumen['tokens_s_promedio']} · TTFT promedio: {resumen['ttft_ms_promedio']} ms", ""]
    (EVIDENCIAS / f"resumen_{etiqueta}.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\n{resumen['pasan']}/{resumen['corridas']} corridas pasan · latencia p50 {resumen['latencia_p50_s']} s · "
          f"{resumen['tokens_s_promedio']} tok/s · RAM pico {resumen['ram_proceso_pico_gb']} GB · "
          f"intentos de salida {resumen['intentos_salida']}")
    print(f"Evidencia: evidencias/resultados_{etiqueta}.csv · resumen_{etiqueta}.md\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
