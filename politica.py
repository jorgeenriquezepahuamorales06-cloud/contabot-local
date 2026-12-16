r"""Políticas como configuración (adaptado de la práctica 5.3).

Lee politica/politica.yaml, valida cada valor contra rangos que viven en el CÓDIGO y revisa
que la sección "fijas" no haya cambiado sin firma (politica/politica.lock = huella SHA-256).

Uso:
    python politica.py                         # valida y muestra la política
    python politica.py --firmar "Tu nombre"    # el responsable aprueba un cambio en "fijas"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import yaml

from config import RAIZ

ARCHIVO = RAIZ / "politica" / "politica.yaml"
CANDADO = RAIZ / "politica" / "politica.lock"

# El "cableado": rangos y valores aceptados. No se pueden ampliar desde el YAML.
RANGOS = {"puerto": (1024, 65535), "max_tokens": (64, 512), "max_pasos": (1, 5),
          "tiempo_espera_s": (10, 300), "mensajes_por_minuto": (1, 30)}
DISPOSITIVOS = {"CPU", "GPU", "NPU"}
CLAVES_FIJAS = {"inferencia_local", "escucha", "red_por_defecto", "telemetria", "registrar_conversacion",
                "carpeta_escritura", "herramientas_prohibidas", "solo_codigo", "requiere_aprobacion"}
CLAVES_AJUSTABLES = {"modelo", "dispositivo", "puerto", "max_tokens", "max_pasos", "tiempo_espera_s",
                     "mensajes_por_minuto", "herramientas_habilitadas", "destinos_red_permitidos"}
CATEGORIAS = {"modelo", "datos", "capacidad", "infraestructura", "gobernanza"}


class PoliticaInvalida(Exception):
    pass


def huella(fijas: dict) -> str:
    return hashlib.sha256(json.dumps(fijas, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def leer_yaml() -> dict:
    try:
        datos = yaml.safe_load(ARCHIVO.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        raise PoliticaInvalida(f"No pude leer politica.yaml: {e}") from e
    for seccion in ("fijas", "ajustables", "duenos"):
        if not isinstance(datos.get(seccion), dict):
            raise PoliticaInvalida(f"Falta la sección '{seccion}' en politica.yaml")
    return datos


def errores_de(datos: dict) -> list[str]:
    """Lista de problemas. Vacía = política válida."""
    from herramientas import CATALOGO, SOLO_CODIGO  # lo que de verdad existe en el código

    e: list[str] = []
    fijas, aj = datos["fijas"], datos["ajustables"]
    for k in set(fijas) - CLAVES_FIJAS:
        e.append(f"fijas.{k}: clave desconocida")
    for k in CLAVES_FIJAS - set(fijas):
        e.append(f"fijas.{k}: falta")
    for k in set(aj) - CLAVES_AJUSTABLES:
        e.append(f"ajustables.{k}: clave desconocida")
    for k in CLAVES_AJUSTABLES - set(aj):
        e.append(f"ajustables.{k}: falta")
    if e:
        return e

    if fijas["inferencia_local"] is not True:
        e.append("fijas.inferencia_local: ContaBot Local solo acepta true")
    if str(fijas["escucha"]) not in ("127.0.0.1", "localhost", "::1"):
        e.append(f"fijas.escucha: '{fijas['escucha']}' expondría el panel a la red (usa 127.0.0.1)")
    if fijas["red_por_defecto"] != "negar":
        e.append("fijas.red_por_defecto: solo se acepta 'negar' (bloquear por defecto)")
    if fijas["telemetria"] not in ("desactivada", "permitida"):
        e.append("fijas.telemetria: usa desactivada o permitida")
    if not isinstance(fijas["registrar_conversacion"], bool):
        e.append("fijas.registrar_conversacion: debe ser true o false")
    if ".." in str(fijas["carpeta_escritura"]) or Path(str(fijas["carpeta_escritura"])).is_absolute():
        e.append("fijas.carpeta_escritura: debe ser una carpeta dentro del proyecto")
    for h in fijas["solo_codigo"] or []:
        if h not in SOLO_CODIGO:
            e.append(f"fijas.solo_codigo: '{h}' no es una acción del código")
    for h in fijas["requiere_aprobacion"] or []:
        if h not in (fijas["solo_codigo"] or []):
            e.append(f"fijas.requiere_aprobacion: '{h}' debe estar también en solo_codigo")

    for k, (lo, hi) in RANGOS.items():
        v = aj[k]
        if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
            e.append(f"ajustables.{k}: {v!r} fuera de rango (de {lo} a {hi})")
    if str(aj["dispositivo"]).upper() not in DISPOSITIVOS:
        e.append(f"ajustables.dispositivo: '{aj['dispositivo']}' no existe (usa CPU, GPU o NPU)")
    modelo = str(aj["modelo"])
    if "://" in modelo:
        e.append("ajustables.modelo: debe ser una carpeta local, no una URL (inferencia_local)")
    for h in aj["herramientas_habilitadas"] or []:
        if h in (fijas["herramientas_prohibidas"] or []):
            e.append(f"ajustables.herramientas_habilitadas: '{h}' está PROHIBIDA en la sección fija")
        elif h in (fijas["solo_codigo"] or []):
            e.append(f"ajustables.herramientas_habilitadas: '{h}' solo la puede ejecutar el código")
        elif h not in CATALOGO:
            e.append(f"ajustables.herramientas_habilitadas: '{h}' no existe en el código del agente")
    for d in aj["destinos_red_permitidos"] or []:
        if not isinstance(d, str) or "*" in d or d in ("0.0.0.0", "any", "todos"):
            e.append(f"ajustables.destinos_red_permitidos: '{d}' abriría toda la red")
        elif "/" in d or ":" in d or " " in d or "." not in d:
            e.append(f"ajustables.destinos_red_permitidos: '{d}' debe ser solo un nombre de host")
    for k in set(datos["duenos"]) - CATEGORIAS:
        e.append(f"duenos.{k}: categoría desconocida (usa {', '.join(sorted(CATEGORIAS))})")
    return e


def estado_firma(datos: dict) -> tuple[bool, str]:
    if not CANDADO.exists():
        return False, "No hay firma (politica.lock). El responsable debe firmar: python politica.py --firmar \"Nombre\""
    firma = json.loads(CANDADO.read_text(encoding="utf-8"))
    if firma.get("huella") != huella(datos["fijas"]):
        return False, (f"La sección 'fijas' cambió después de la firma de {firma.get('firmado_por')} "
                       f"({firma.get('fecha')}). Sin una nueva firma el agente no arranca.")
    return True, f"Firmada por {firma.get('firmado_por')} el {firma.get('fecha')}"


class Politica:
    """Política cargada y validada. recargar() aplica solo cambios válidos en 'ajustables'."""

    def __init__(self) -> None:
        datos = leer_yaml()
        errores = errores_de(datos)
        if errores:
            raise PoliticaInvalida("La política tiene errores:\n  - " + "\n  - ".join(errores))
        ok, msg = estado_firma(datos)
        if not ok:
            raise PoliticaInvalida(msg)
        self.datos = datos
        self.firma = msg
        self.huella = huella(datos["fijas"])[:12]

    @property
    def fijas(self) -> dict:
        return self.datos["fijas"]

    @property
    def ajustables(self) -> dict:
        return self.datos["ajustables"]

    def ruta_modelo(self) -> Path:
        """CONTABOT_MODELO en .env tiene prioridad (útil si el kit está en otra carpeta)."""
        ruta = Path(os.getenv("CONTABOT_MODELO") or str(self.ajustables["modelo"]))
        return ruta if ruta.is_absolute() else (RAIZ / ruta).resolve()

    def recargar(self) -> list[str]:
        import auditoria
        try:
            nuevos = leer_yaml()
        except PoliticaInvalida as ex:
            auditoria.registrar("politica", "rechazada", detalle=str(ex))
            return [f"Política no recargada: {ex}"]
        if huella(nuevos["fijas"]) != huella(self.fijas):
            auditoria.registrar("politica", "rechazada", detalle="intento de cambiar la sección fija con el agente activo")
            return ["Cambio en la sección FIJA ignorado: no se cambia con el agente activo (quedó en la bitácora)."]
        errores = errores_de(nuevos)
        if errores:
            auditoria.registrar("politica", "rechazada", detalle="; ".join(errores))
            return ["Cambio rechazado, sigo con la política anterior:"] + [f"  - {x}" for x in errores]
        cambios = [k for k in nuevos["ajustables"] if nuevos["ajustables"][k] != self.ajustables.get(k)]
        if nuevos["duenos"] != self.datos["duenos"]:
            cambios.append("duenos")
        if cambios:
            self.datos = nuevos
            auditoria.registrar("politica", "aplicada", detalle="cambió: " + ", ".join(cambios))
            return ["Política recargada. Cambió: " + ", ".join(cambios)]
        return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--firmar", metavar="NOMBRE", help="firma la sección fija actual")
    args = ap.parse_args()
    try:
        datos = leer_yaml()
    except PoliticaInvalida as e:
        print(f"[FALLA] {e}")
        return 1
    errores = errores_de(datos)
    print("\n=== Política de ContaBot Local ===\n")
    if errores:
        for x in errores:
            print(f"[FALLA] {x}")
        print("\nCorrige politica\\politica.yaml y vuelve a correr este script.")
        return 1
    print("[OK]    La política es válida")
    if args.firmar:
        CANDADO.write_text(json.dumps({"huella": huella(datos["fijas"]), "firmado_por": args.firmar,
                                       "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")},
                                      ensure_ascii=False, indent=2), encoding="utf-8")
        import auditoria
        auditoria.registrar("politica", "aplicada", detalle=f"sección fija firmada por {args.firmar}")
        print(f"[OK]    Sección fija firmada por {args.firmar}")
    ok, msg = estado_firma(datos)
    print(("[OK]    " if ok else "[FALLA] ") + msg)
    for titulo, seccion in (("FIJAS (frontera de seguridad, requieren firma)", "fijas"),
                            ("AJUSTABLES (validadas, se aplican sin reiniciar)", "ajustables"),
                            ("DUEÑOS", "duenos")):
        print(f"\n{titulo}")
        for k, v in datos[seccion].items():
            print(f"  {k:<24} {v}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
