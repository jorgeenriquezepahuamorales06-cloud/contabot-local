r"""Panel de ContaBot Local: chat del prospecto + panel del asesor, SOLO en 127.0.0.1.

Uso:
    python runner.py                     # modelo local (OpenVINO GenAI)
    python runner.py --motor simulado    # sin modelo, solo para revisar la página

Abre http://127.0.0.1:8010 . El host sale de la política fija (escucha: 127.0.0.1): nadie de la red
de la oficina puede llegar al agente. Compruébalo con:
    netstat -ano | findstr LISTENING | findstr :8010
"""
from __future__ import annotations

import argparse
import sys
import time

from config import RAIZ, VERSION

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

import auditoria
import herramientas as H
import red


class Mensaje(BaseModel):
    sesion: str
    texto: str


class Decision(BaseModel):
    solicitud_id: int
    aprobar: bool


class Interruptor(BaseModel):
    detenido: bool


def crear_app(bot):
    app = FastAPI(title="ContaBot Local", docs_url=None, redoc_url=None, openapi_url=None)  # sin CDN: todo offline

    @app.get("/")
    def inicio():
        return FileResponse(RAIZ / "web" / "index.html")

    @app.post("/api/chat")
    def chat(m: Mensaje):
        if len(m.sesion) > 80:
            raise HTTPException(400, "sesión inválida")
        return bot.atender(m.sesion, m.texto)

    @app.get("/api/historial/{sesion}")
    def historial(sesion: str):
        s = bot.sesiones.get(sesion)
        return {"mensajes": s.chat if s else []}

    @app.get("/api/panel")
    def panel():
        d = bot.motor.describir()
        return {"motor": d, "version": VERSION, "politica": bot.politica.firma, "huella": bot.politica.huella,
                "red": red.estado(), "detenido": bot.detenido, "ultimo_turno": bot.ultimo_turno,
                "pendientes": H.pendientes(), "escalaciones": H.escalaciones(8), "prospectos": H.prospectos(5),
                "auditoria": auditoria.leer(14)[::-1]}

    @app.post("/api/decidir")
    def decidir(d: Decision):
        return bot.decidir(d.solicitud_id, d.aprobar)

    @app.post("/api/kill")
    def kill(i: Interruptor):
        bot.detener(i.detenido)
        return {"detenido": bot.detenido}

    return app


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--motor", choices=["genai", "simulado"], default="genai")
    args = ap.parse_args()

    from politica import PoliticaInvalida
    print("\nContaBot Local · cargando política, guardia de red y modelo...")
    inicio = time.perf_counter()
    try:
        from agente import ContaBot
        bot = ContaBot(args.motor, avisar=lambda t: print(t, flush=True))
    except PoliticaInvalida as e:
        print(f"\n[EL AGENTE NO ARRANCA] {e}\n")
        return 1
    except FileNotFoundError as e:
        print(f"\n[FALTA EL MODELO] {e}\n")
        return 1
    d = bot.motor.describir()
    f = bot.politica.fijas
    host, puerto = str(f["escucha"]), int(bot.politica.ajustables["puerto"])
    linea = "=" * 72
    print(f"\n{linea}\n ContaBot Local v{VERSION}")
    print(f"  Motor       : {d['motor']} · {d['runtime']}")
    print(f"  Modelo      : {d['modelo']}")
    print(f"  Dispositivo : {d['dispositivo']}")
    print(f"  Carga       : {d['segundos_carga']} s · RAM del modelo {d['ram_modelo_gb']} GB · caché de prefijo "
          f"precalentada en {d.get('segundos_calentamiento', 0)} s · arranque total {time.perf_counter() - inicio:.1f} s")
    print(f"  Telemetría  : {f['telemetria']} · red saliente: {f['red_por_defecto']} por defecto "
          f"({red.estado()['modo']}) · destinos permitidos: {red.estado()['permitidos'] or 'ninguno'}")
    print(f"  Política    : {bot.politica.firma} · huella {bot.politica.huella}")
    print(f"  Herramientas del modelo: {', '.join(bot.herramientas)}")
    print(f"  Solo el código (tras aprobar): {', '.join(f['solo_codigo'])}")
    print(f"  Panel       : http://{host}:{puerto}   (solo esta PC)")
    if d.get("simulado"):
        print("  ** MOTOR SIMULADO: no hay modelo. No uses este modo para el video. **")
    print(linea, flush=True)

    import uvicorn
    uvicorn.run(crear_app(bot), host=host, port=puerto, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
