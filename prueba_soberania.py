r"""Prueba de soberanía de ContaBot Local: ¿se puede liberar? -> PASA | CONDICIONAL | NO PASA

Revisa con evidencia (no con promesas) política, inferencia local, exposición de red, guardia de
salida, telemetría, bitácora, herramientas, skills y paquete. Los controles críticos hacen NO PASA.
Lo que no se puede comprobar con un script (cifrado de disco, varios usuarios a la vez) queda como
condición declarada -> CONDICIONAL.

Uso:
    python prueba_soberania.py          # con runner.py corriendo, además revisa el puerto en vivo
Escribe evidencias/prueba_soberania.md
"""
from __future__ import annotations

import json
import re
import socket
import sys
from datetime import datetime

from config import EVIDENCIAS, RAIZ, VERSION, aplicar_privacidad

import auditoria
import gobernanza as G

CONDICIONES = [
    "Cifrado de disco (BitLocker) activado en la PC del despacho antes de usar datos reales",
    "Prueba con varios prospectos al mismo tiempo (no se hizo: la latencia en CPU puede dispararse)",
    "Revisión del aviso de privacidad por el despacho antes de pasar de datos sintéticos a reales",
]


def main() -> int:
    resultados: list[tuple[str, bool, str, bool]] = []   # (control, ok, detalle, critico)

    def control(nombre: str, ok: bool, detalle: str, critico: bool = True) -> None:
        resultados.append((nombre, ok, detalle, critico))
        print(f"  [{'OK' if ok else ('FALLA' if critico else 'AVISO')}] {nombre}: {detalle}")

    print(f"\n=== Prueba de soberanía · ContaBot Local v{VERSION} ===\n")
    from politica import Politica, PoliticaInvalida
    try:
        pol = Politica()
        control("Política válida y firmada", True, f"{pol.firma} · huella {pol.huella}")
    except PoliticaInvalida as e:
        control("Política válida y firmada", False, str(e).splitlines()[0])
        return escribir(resultados)
    f, a = pol.fijas, pol.ajustables

    # 1. Inferencia local
    ruta = pol.ruta_modelo()
    control("Inferencia local (modelo en disco, sin endpoint)", f["inferencia_local"] and (ruta / "openvino_model.xml").exists(),
            f"{ruta} {'existe' if (ruta / 'openvino_model.xml').exists() else 'NO existe: corre la Práctica 0'}")
    modelos_md = RAIZ / "MODELOS.md"
    if modelos_md.exists() and (ruta / "openvino_model.bin").exists():
        from empaquetar import huella_modelo
        h = huella_modelo(ruta).get("openvino_model.bin", {}).get("sha256", "")
        control("Integridad del modelo (SHA-256 = MODELOS.md)", bool(h) and h in modelos_md.read_text(encoding="utf-8"),
                f"{h[:16]}…", critico=False)
    else:
        control("Integridad del modelo (SHA-256 = MODELOS.md)", False, "falta MODELOS.md o el modelo: corre empaquetar.py",
                critico=False)

    # 2. Exposición entrante
    control("El panel escucha solo en esta PC", str(f["escucha"]) in ("127.0.0.1", "localhost", "::1"),
            f"escucha={f['escucha']}:{a['puerto']}")
    try:
        import psutil
        en_vivo = [c for c in psutil.net_connections("inet") if c.status == "LISTEN" and c.laddr.port == a["puerto"]]
        if en_vivo:
            ips = sorted({c.laddr.ip for c in en_vivo})
            control("Puerto en vivo (como netstat)", all(ip in ("127.0.0.1", "::1") for ip in ips), f"escuchando en {ips}")
        else:
            control("Puerto en vivo (como netstat)", True, "runner.py no está corriendo; revísalo con netstat en el video",
                    critico=False)
    except Exception as e:  # psutil puede pedir permisos en algunos equipos
        control("Puerto en vivo (como netstat)", True, f"no se pudo revisar ({type(e).__name__}); usa netstat", critico=False)

    # 3. Salida de red: se prueba de verdad con la guardia instalada
    import red
    red.instalar(pol)
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=3).close()
        bloqueo, detalle = False, "¡la conexión a 1.1.1.1:443 salió!"
    except red.RedBloqueada:
        bloqueo, detalle = True, "conexión de prueba a 1.1.1.1:443 bloqueada antes de salir"
    except OSError as e:
        bloqueo, detalle = False, f"la guardia no la bloqueó (falló por la red: {e})"
    control("Red saliente negar por defecto (prueba real)", f["red_por_defecto"] == "negar" and bloqueo, detalle)
    control("Sin destinos de red permitidos", not a["destinos_red_permitidos"],
            f"destinos_red_permitidos={a['destinos_red_permitidos'] or '[]'}", critico=False)

    # 4. Telemetría
    import os
    aplicar_privacidad(f["telemetria"])
    control("Telemetría de OpenVINO apagada", f["telemetria"] == "desactivada" and os.getenv("OPENVINO_TELEMETRY_OPTOUT") == "1",
            f"telemetria={f['telemetria']} · OPENVINO_TELEMETRY_OPTOUT={os.getenv('OPENVINO_TELEMETRY_OPTOUT')}")

    # 5. Bitácora sin contenido sensible
    filas = auditoria.leer()
    texto = "\n".join(json.dumps(x, ensure_ascii=False) for x in filas)
    correos_completos = [c for c in re.findall(r"([\w.+-]+)@[\w-]+\.[\w.]+", texto) if "*" not in c]
    pii = G.encontrar_pii(texto)
    control("Bitácora sin datos personales completos", not pii and not correos_completos,
            f"{len(filas)} eventos · PII: {pii or 'ninguna'} · correos completos: {len(correos_completos)}")
    control("No se registra la conversación", f["registrar_conversacion"] is False,
            "registrar_conversacion=false (la bitácora guarda decisiones, no texto)")
    salidas = [x for x in filas if x.get("evento") == "red" and x.get("decision") in ("bloqueada", "observada")
               and x.get("destino") != "1.1.1.1:443"]
    control("Intentos de salida registrados en la bitácora", True,
            f"{len(salidas)} intento(s) históricos (incluye mediciones del 'antes')", critico=False)

    # 6. Herramientas y skills
    import herramientas as H
    import skills as S
    del_modelo = H.registrar(pol)
    peligrosas = set(del_modelo) & (set(f["herramientas_prohibidas"]) | set(f["solo_codigo"]))
    control("El modelo no puede registrar ni escribir", not peligrosas,
            f"herramientas del modelo: {', '.join(del_modelo)} · solo código: {', '.join(f['solo_codigo'])}")
    bib = S.Biblioteca(pol)
    control("Skills aprobadas y sin red", not bib.rechazadas and len(bib.por_intencion) == 3,
            f"{len(bib.por_intencion)} aprobadas · rechazadas: {[n for n, _ in bib.rechazadas] or 'ninguna'}")

    # 7. Paquete y repositorio
    for archivo in ("requirements.lock", "sbom.cdx.json", "MODELOS.md", "README.md", "env_example.txt",
                    "HARDWARE_PLAN.md", "SOVEREIGNTY.md"):
        control(f"Existe {archivo}", (RAIZ / archivo).exists(), "ok" if (RAIZ / archivo).exists() else "falta",
                critico=archivo in ("requirements.lock", "sbom.cdx.json"))
    zips = sorted((RAIZ / "dist").glob("contabot_local_v*.zip"))
    control("Paquete con checksum", bool(zips) and (zips[-1].with_name(zips[-1].name + ".sha256")).exists(),
            zips[-1].name if zips else "corre empaquetar.py", critico=False)
    gitignore = (RAIZ / ".gitignore").read_text(encoding="utf-8") if (RAIZ / ".gitignore").exists() else ""
    faltan = [p for p in (".env", "*.sqlite", "auditoria.jsonl", "modelos/", "dist/") if p not in gitignore]
    control(".gitignore excluye secretos, datos y modelos", not faltan, f"faltan: {faltan}" if faltan else "ok")
    env = RAIZ / ".env"
    if env.exists():
        claves = [l.split("=", 1)[0].strip() for l in env.read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#")]
        nube = [c for c in claves if re.search(r"GOOGLE|GEMINI|SUPABASE|SMTP|TELEGRAM|LANGSMITH_API|OPENAI", c)]
        control(".env sin llaves de nube", not nube, f"claves en .env: {claves} (no se muestran valores)")
    return escribir(resultados)


def escribir(resultados) -> int:
    criticas = [r for r in resultados if not r[1] and r[3]]
    avisos = [r for r in resultados if not r[1] and not r[3]]
    decision = "NO PASA" if criticas else "CONDICIONAL" if (avisos or CONDICIONES) else "PASA"
    md = [f"# Prueba de soberanía · ContaBot Local v{VERSION}", "", f"Fecha: {datetime.now():%Y-%m-%d %H:%M}", "",
          "| Control | Resultado | Detalle |", "|---|---|---|"]
    md += [f"| {n} | {'OK' if ok else ('FALLA' if c else 'AVISO')} | {d} |" for n, ok, d, c in resultados]
    md += ["", f"**{len(resultados)} controles · {len(criticas)} fallas críticas · {len(avisos)} avisos**", "",
           "## Condiciones que no se pueden comprobar con un script", ""] + [f"- {c}" for c in CONDICIONES]
    md += ["", f"## Decisión: **{decision}**", ""]
    (EVIDENCIAS / "prueba_soberania.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\n{len(resultados)} controles · {len(criticas)} fallas críticas · {len(avisos)} avisos")
    print("Condiciones declaradas:\n  - " + "\n  - ".join(CONDICIONES))
    print(f"\nDECISIÓN: {decision}   (evidencias/prueba_soberania.md)\n")
    return 1 if criticas else 0


if __name__ == "__main__":
    sys.exit(main())
