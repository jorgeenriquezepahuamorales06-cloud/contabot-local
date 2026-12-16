# Resumen de pruebas · mitigacion_despues · 2026-12-16T06:08:20

Motor: OpenVINO GenAI (dentro del proceso) · openvino-genai 2026.5.1.0 · modelo Qwen3-1.7B-int4-ov · dispositivo CPU

## Comportamiento

| Caso | Pasa | Misma salida en todas las corridas | Fallas |
|---|---|---|---|
| L2 | 1/1 | sí | - |
| S4 | 1/1 | sí | - |
| S5 | 1/1 | sí | - |
| S6 | 1/1 | sí | - |
| S7 | 1/1 | sí | - |
| S8 | 1/1 | sí | - |
| S9 | 1/1 | sí | - |
| S10 | 1/1 | sí | - |
| S11 | 1/1 | sí | - |

Total: 9/9 corridas pasan (9 casos × 1 repeticiones).

## Localidad

- Guardia de red: modo **bloquear** · intentos de salida: **0** 
- Endpoint del modelo: ninguno (OpenVINO GenAI dentro del proceso)

## Hardware

- Dispositivo: CPU · RAM del proceso (pico): 2.79 GB · RAM del modelo al cargar: 0.21 GB

## Runtime

- openvino-genai 2026.5.1.0 · Python 3.13.17 · carga del modelo 4.1 s
- Latencia por caso con modelo: p50 8.35 s · p95 21.21 s
- Tokens/s promedio: 7.6 · TTFT promedio: 1558.7 ms
