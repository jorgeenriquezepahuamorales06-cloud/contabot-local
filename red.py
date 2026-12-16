"""Guardia de salida de red de ContaBot Local: NEGAR POR DEFECTO.

ContaBot no necesita internet para trabajar: el modelo corre en este mismo proceso y los datos
viven en datos/. Por eso cualquier conexión saliente que no sea a esta misma máquina (127.0.0.1)
se bloquea, salvo los hosts listados en politica.yaml > ajustables.destinos_red_permitidos (vacío).

Cómo funciona: se intercepta socket.connect y la resolución de nombres (getaddrinfo) de Python.
Así se atrapa a cualquier librería (requests, urllib, telemetría de OpenVINO, LangSmith...) aunque
no "sepa" que existe esta guardia. Cada intento queda en la bitácora y en el contador.

Modos:
  bloquear  -> (operación normal) el intento falla con RedBloqueada y se registra.
  observar  -> solo para medir el "antes" de la mitigación: se registra pero se deja pasar.

Limitación (declarada en SOVEREIGNTY.md): la guardia ve el código Python; un componente nativo
(C/C++) que abra sockets por su cuenta no pasa por aquí. Eso se cubre con la prueba de red apagada
y con netstat.
"""
from __future__ import annotations

import ipaddress
import socket
import threading

import auditoria

LOCALES = {"localhost", "127.0.0.1", "::1", "0.0.0.0", ""}


class RedBloqueada(PermissionError):
    pass


_estado = {"instalada": False, "modo": "bloquear", "permitidos": set(), "intentos": 0, "bloqueados": 0}
_destinos: list[str] = []
_candado = threading.Lock()
_originales: dict = {}


def _es_local(host) -> bool:
    if host is None:
        return True
    host = str(host).strip("[]").lower()
    if host in LOCALES or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _revisar(host, puerto, via: str) -> None:
    if _es_local(host):
        return
    host = str(host).lower()
    if host in _estado["permitidos"]:
        auditoria.registrar("red", "permitida", via, f"{host}:{puerto}", "destino en destinos_red_permitidos")
        return
    with _candado:
        _estado["intentos"] += 1
        if len(_destinos) < 50:
            _destinos.append(f"{host}:{puerto}")
    if _estado["modo"] == "observar":
        auditoria.registrar("red", "observada", via, f"{host}:{puerto}", "modo observar (medición del antes)",
                            intentos_salida=_estado["intentos"])
        return
    with _candado:
        _estado["bloqueados"] += 1
    auditoria.registrar("red", "bloqueada", via, f"{host}:{puerto}", "negar por defecto",
                        intentos_salida=_estado["intentos"])
    raise RedBloqueada(f"Conexión bloqueada por la política: {host} no está en destinos_red_permitidos.")


def instalar(politica=None, modo: str = "bloquear") -> None:
    """Se llama al arrancar, ANTES de importar OpenVINO. Se puede llamar de nuevo para cambiar el modo."""
    _estado["modo"] = modo
    permitidos = (politica.ajustables.get("destinos_red_permitidos") or []) if politica else []
    _estado["permitidos"] = {d.lower() for d in permitidos}
    if _estado["instalada"]:
        return
    _originales["connect"] = socket.socket.connect
    _originales["connect_ex"] = socket.socket.connect_ex
    _originales["getaddrinfo"] = socket.getaddrinfo

    def connect(self, direccion):
        if isinstance(direccion, tuple) and self.family in (socket.AF_INET, socket.AF_INET6):
            _revisar(direccion[0], direccion[1], "socket.connect")
        return _originales["connect"](self, direccion)

    def connect_ex(self, direccion):
        if isinstance(direccion, tuple) and self.family in (socket.AF_INET, socket.AF_INET6):
            _revisar(direccion[0], direccion[1], "socket.connect_ex")
        return _originales["connect_ex"](self, direccion)

    def getaddrinfo(host, puerto, *args, **kwargs):
        _revisar(host.decode() if isinstance(host, bytes) else host, puerto, "dns")
        return _originales["getaddrinfo"](host, puerto, *args, **kwargs)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.getaddrinfo = getaddrinfo
    _estado["instalada"] = True
    auditoria.registrar("red", "aplicada", "red.py", "", f"guardia de salida instalada en modo {modo}")


def estado() -> dict:
    return {"instalada": _estado["instalada"], "modo": _estado["modo"], "intentos_salida": _estado["intentos"],
            "bloqueados": _estado["bloqueados"], "destinos": list(_destinos),
            "permitidos": sorted(_estado["permitidos"])}


def intentos() -> int:
    return _estado["intentos"]


if __name__ == "__main__":
    # python red.py  -> demostración: una conexión a internet se bloquea y una local no
    instalar()
    try:
        socket.create_connection(("www.google.com", 443), timeout=3)
        print("[FALLA] la conexión salió a internet")
    except RedBloqueada as e:
        print(f"[OK] {e}")
    print(f"[OK] localhost es local: {_es_local('127.0.0.1')} · intentos registrados: {estado()['intentos_salida']}")
