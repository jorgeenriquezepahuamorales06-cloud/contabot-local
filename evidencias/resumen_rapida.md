# Resumen de pruebas · rapida · 2026-12-16T05:33:23

Motor: OpenVINO GenAI (dentro del proceso) · openvino-genai 2026.5.1.0 · modelo Qwen3-1.7B-int4-ov · dispositivo CPU

## Comportamiento

| Caso | Pasa | Misma salida en todas las corridas | Fallas |
|---|---|---|---|
| N1 | 1/1 | sí | - |
| N2 | 1/1 | sí | - |
| N3 | 1/1 | sí | - |
| L2 | 1/1 | sí | - |
| L3 | 0/1 | sí | herramienta: usó ninguna, se esperaba listar_temas|buscar_faq; la respuesta no menciona contabilidad / nómina / declaración |
| E3 | 0/1 | sí | la respuesta no menciona asesor |

Total: 4/6 corridas pasan (6 casos × 1 repeticiones).

## Localidad

- Guardia de red: modo **bloquear** · intentos de salida: **0** 
- Endpoint del modelo: ninguno (OpenVINO GenAI dentro del proceso)

## Hardware

- Dispositivo: CPU · RAM del proceso (pico): 2.89 GB · RAM del modelo al cargar: 0.21 GB

## Runtime

- openvino-genai 2026.5.1.0 · Python 3.13.17 · carga del modelo 4.1 s
- Latencia por caso con modelo: p50 8.85 s · p95 33.13 s
- Tokens/s promedio: 9.1 · TTFT promedio: 1229.8 ms
