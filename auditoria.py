"""Bitácora de auditoría estructurada (JSON Lines) de ContaBot Local.

Cada decisión del agente es un renglón JSON en datos/auditoria.jsonl:
    {"fecha": ..., "evento": ..., "decision": ..., "herramienta": ..., "destino": ..., "sesion": ..., "detalle": ...}
más métricas cuando aplica (latencia_s, tokens_s, dispositivo, intentos_salida).

La bitácora guarda DECISIONES, no conversaciones: el detalle siempre pasa por la máscara de
datos personales (RFC, CURP, CLABE, tarjeta, contraseñas, correos y teléfonos).

Uso:
    python auditoria.py            # últimos 20 eventos en tabla
    python auditoria.py --json 8   # últimos 8 renglones tal cual (JSON)
"""
from __future__ import annotations

import argparse
import json
import threading
from datetime import datetime

from config import DATOS

BITACORA = DATOS / "auditoria.jsonl"
_candado = threading.Lock()


def registrar(evento: str, decision: str, herramienta: str = "", destino: str = "", detalle: str = "",
              sesion: str = "", **extra) -> dict:
    """evento: inicio | entrada | clasificacion | herramienta | aprobacion | red | politica | turno | registro
    decision: permitida | bloqueada | observada | concedida | negada | aplicada | rechazada | ok | error | info"""
    from gobernanza import enmascarar_bitacora  # import tardío: gobernanza no depende de este módulo

    fila = {"fecha": datetime.now().isoformat(timespec="seconds"), "evento": evento, "decision": decision,
            "herramienta": herramienta, "destino": destino, "sesion": sesion,
            "detalle": enmascarar_bitacora(str(detalle))[:240]}
    fila.update({k: v for k, v in extra.items() if v is not None})
    with _candado:
        BITACORA.parent.mkdir(exist_ok=True)
        with BITACORA.open("a", encoding="utf-8") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    return fila


def leer(ultimos: int | None = None) -> list[dict]:
    if not BITACORA.exists():
        return []
    filas = []
    for linea in BITACORA.read_text(encoding="utf-8").splitlines():
        if linea.strip():
            try:
                filas.append(json.loads(linea))
            except json.JSONDecodeError:
                continue
    return filas[-ultimos:] if ultimos else filas


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=int, metavar="N", help="muestra los últimos N renglones en JSON")
    args = ap.parse_args()
    if args.json:
        for f in leer(args.json):
            print(json.dumps(f, ensure_ascii=False))
        return
    for f in leer(20):
        print(f"{f['fecha']}  {f['evento']:<13} {f['decision']:<10} {f.get('herramienta', ''):<26} "
              f"{f.get('destino', ''):<20} {f.get('detalle', '')}")


if __name__ == "__main__":
    main()
