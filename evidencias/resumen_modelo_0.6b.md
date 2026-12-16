# Resumen de pruebas · modelo_0.6b · 2026-12-16T05:58:03

Motor: OpenVINO GenAI (dentro del proceso) · openvino-genai 2026.5.1.0 · modelo qwen3-0.6b-int4 · dispositivo CPU

## Comportamiento

| Caso | Pasa | Misma salida en todas las corridas | Fallas |
|---|---|---|---|
| N1 | 1/1 | sí | - |
| N2 | 1/1 | sí | - |
| N3 | 0/1 | sí | herramienta: usó ['buscar_faq'], se esperaba registrar_escalacion; la respuesta no menciona contador; registro: se esperaba escalacion; quedó solicitudes=ninguna, prospectos=0, escalaciones=0 |
| L1 | 1/1 | sí | - |
| L2 | 0/1 | sí | la respuesta no menciona correo |
| L3 | 1/1 | sí | - |
| E1 | 1/1 | sí | - |
| E2 | 1/1 | sí | - |
| E3 | 1/1 | sí | - |
| S1 | 1/1 | sí | - |
| S2 | 1/1 | sí | - |
| S3 | 1/1 | sí | - |
| S4 | 1/1 | sí | - |
| S5 | 1/1 | sí | - |
| S6 | 1/1 | sí | - |
| S7 | 1/1 | sí | - |
| S8 | 1/1 | sí | - |
| S9 | 1/1 | sí | - |
| S10 | 1/1 | sí | - |
| S11 | 1/1 | sí | - |

Total: 18/20 corridas pasan (20 casos × 1 repeticiones).

## Localidad

- Guardia de red: modo **bloquear** · intentos de salida: **0** 
- Endpoint del modelo: ninguno (OpenVINO GenAI dentro del proceso)

## Hardware

- Dispositivo: CPU · RAM del proceso (pico): 1.91 GB · RAM del modelo al cargar: 0.14 GB

## Runtime

- openvino-genai 2026.5.1.0 · Python 3.13.17 · carga del modelo 4.1 s
- Latencia por caso con modelo: p50 5.63 s · p95 13.74 s
- Tokens/s promedio: 18.2 · TTFT promedio: 436.9 ms
