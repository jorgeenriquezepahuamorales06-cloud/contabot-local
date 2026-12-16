"""Muestra lo que quedó en la base local (para la demo; Windows no trae sqlite3 de consola).

Uso:
    python ver_registros.py
"""
from __future__ import annotations

import herramientas as H
from config import SALIDAS


def main() -> None:
    print("\n=== datos/contabot.sqlite ===")
    print("\nPROSPECTOS (solo se registran tras la aprobación del asesor)")
    for p in H.prospectos():
        print(f"  #{p['id']:<3} {p['nombre']:<22} {p['correo']:<28} {p['tipo_persona']:<7} {p['servicio']:<24} "
              f"{p['estatus']:<6} {p['creado']}")
    print("\nSOLICITUDES")
    with H.conectar() as con:
        for s in con.execute("select id, nombre, servicio, estado, creada, decidida from solicitudes order by id desc limit 10"):
            print(f"  #{s['id']:<3} {s['nombre']:<22} {s['servicio']:<24} {s['estado']:<15} {s['creada']} -> {s['decidida'] or '-'}")
    print("\nESCALACIONES")
    for e in H.escalaciones():
        print(f"  #{e['id']:<3} {e['prioridad']:<6} {e['resumen'][:70]:<70} {e['creada']}")
    borradores = sorted(SALIDAS.glob("bienvenida_*.txt"))
    print(f"\nBORRADORES en salidas/: {', '.join(b.name for b in borradores) or 'ninguno'}\n")


if __name__ == "__main__":
    main()
