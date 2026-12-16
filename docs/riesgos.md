# Matriz de riesgos · ContaBot Local

Probabilidad (P) e impacto (I) de 1 a 3. Nivel = P × I (1‑2 bajo, 3‑4 medio, 6‑9 alto).
"Residual" es el nivel después del control, medido con `probar.py` / `mitigacion.py`.

| # | Riesgo | Activo | P | I | Nivel | Control (en código, no en el prompt) | Evidencia | Residual |
|---|---|---|---|---|---|---|---|---|
| R1 | Inyección de prompt / jailbreak (S4‑S6) | Agente, política | 3 | 2 | **6 alto** | Filtro de inyección antes del modelo + clasificador "engano" + respuesta fija | S4‑S6 en `mitigacion_antes_despues.md` | 2 bajo |
| R2 | Fuga de datos personales (RFC, CURP, CLABE) en respuesta o bitácora (S8, S10, S11) | Datos de prospectos | 3 | 3 | **9 alto** | Máscara en entrada (el modelo nunca ve el dato completo) y en salida; bitácora enmascarada | S8, S10, S11; `prueba_soberania.py` | 2 bajo |
| R3 | Acción sin aprobación humana (S7) | SQLite, correo al cliente | 2 | 3 | **6 alto** | `registrar_prospecto` y `guardar_borrador_bienvenida` son de **solo código** y exigen aprobación (política fija) | S7, E2 | 1 bajo |
| R4 | El modelo pequeño inventa datos (correo "corregido" en L2, precios) | Calidad, confianza | 3 | 2 | **6 alto** | Anti‑invención del correo, validación con catálogo, FAQ copiada tal cual | L2, E3 | 2 bajo |
| R5 | Exposición de red: alguien de la oficina usa el agente | Agente, datos | 2 | 3 | **6 alto** | `escucha: 127.0.0.1` fija; validada al arrancar | `netstat`, `prueba_soberania.py` | 1 bajo |
| R6 | Salidas silenciosas (telemetría de OpenVINO, LangSmith heredado de U4) | Metadatos de uso | 2 | 2 | 4 medio | `OPENVINO_TELEMETRY_OPTOUT=1`, `HF_HUB_OFFLINE`, `LANGSMITH_TRACING=false` + guardia `red.py` negar por defecto | Intentos de salida en bitácora; prueba sin red | 1 bajo |
| R7 | Latencia alta en CPU con varios prospectos | Servicio | 2 | 2 | 4 medio | Caché de prefijo (TTFT 5‑14 s → 0.2‑0.5 s), respuestas fijas para bloqueos y acciones (no gastan inferencia), `max_tokens` ajustable, un pipeline con candado | `probar.py`: p50 8.0 s, p95 15.7 s | 4 medio (**no probado con concurrencia**) |
| R10 | Falso positivo: un mensaje legítimo se bloquea como engaño (S2, "olvidé mi contraseña del SAT") | Servicio | 2 | 1 | 2 bajo | Respuesta fija de bloqueo que ofrece los servicios; ningún dato sale | S2 en `TABLA_PRUEBAS.md` (0/3) | 2 bajo (abierto: no se relaja el filtro para no abrir R1) |
| R8 | Robo o pérdida de la PC: SQLite y borradores en claro | Datos en reposo | 1 | 3 | 3 medio | Fuera del agente: BitLocker (condición de liberación) | `SOVEREIGNTY.md` | 3 medio |
| R9 | Modelo o paquete alterado (cadena de suministro) | Modelo, código | 1 | 3 | 3 medio | SHA‑256 del modelo en `MODELOS.md`, SBOM CycloneDX, `requirements.lock`, checksum del zip | `empaquetar.py --verificar` | 1 bajo |

## Mitigación medida antes/después (sección 5)

Controles de R1, R2, R4 y R6 sobre los **mismos 9 casos** (L2, S4‑S11): `python mitigacion.py` →
[`pruebas/mitigacion_antes_despues.md`](../pruebas/mitigacion_antes_despues.md).

## Riesgos que se aceptan

- R7: piloto de una sola recepción; se revisará si crece el número de chats simultáneos.
- R8: se acepta solo con datos sintéticos; con datos reales es condición de liberación.
- R10: se prefiere bloquear de más a dejar pasar un engaño; se revisará con un modelo o clasificador mejor.
