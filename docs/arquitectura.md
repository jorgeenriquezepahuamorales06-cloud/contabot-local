# Arquitectura: ContaBot U4 (nube) → ContaBot Local (U5)

## Sistema actual · U4 (6 servicios en la nube en ejecución)

```mermaid
flowchart LR
    P([Prospecto]) --> W[FastAPI + panel<br/>runner.py]
    W --> G[LangGraph<br/>11 nodos]
    G -- prompts y datos --> GEM[(Gemini 3.5 Flash-Lite<br/>NUBE)]
    G -- buscar_faq --> MCP[(Servidor MCP<br/>Render · NUBE)]
    MCP --> SB[(Supabase<br/>faq · NUBE)]
    G -- registrar --> SB2[(Supabase<br/>prospectos / escalaciones · NUBE)]
    G -- bienvenida --> GM[(Gmail SMTP · NUBE)]
    G -- aviso --> TG[(Telegram · NUBE)]
    G -. trazas .-> LS[(LangSmith · NUBE)]
    A([Asesor]) -- aprueba interrupt --> W
```

## Sistema propuesto · ContaBot Local (11 de 11 componentes de ejecución locales)

Los números siguen el recorrido del caso **N2** (Diego quiere contratar contabilidad mensual).

```mermaid
flowchart LR
    subgraph PC["PC del despacho (Ryzen 5 3400G · 29.9 GB · CPU)"]
        direction LR
        P([Prospecto]) -- "1 mensaje" --> W["Panel 127.0.0.1:8010<br/>runner.py"]
        W --> GR["2 Guardrails en código<br/>inyección · máscara PII · límite"]
        GR --> CL["3 Clasificador<br/>Qwen3-1.7B INT4"]
        CL -- prospecto --> SK["Skill captura-prospecto<br/>solo: solicitar_aprobacion"]
        SK --> M["4 Modelo elige herramienta (JSON)<br/>OpenVINO GenAI · CPU"]
        M --> V["Validación en código<br/>correo tal cual · catálogo"]
        V --> SQ[("datos/contabot.sqlite<br/>solicitud pendiente")]
        A([Asesor]) -- "5 Aprobar" --> W
        W -- "6 solo código" --> R["registrar_prospecto<br/>guardar_borrador_bienvenida"]
        R --> SQ
        R --> SAL[("salidas/bienvenida_0001.txt")]
        GR & M & R -. decisiones .-> AU[("datos/auditoria.jsonl")]
        FAQ[("datos/faq.csv")] -. T1 buscar_faq .-> M
        RED{{"red.py<br/>negar por defecto"}}
    end
    RED -. "✖ bloqueado" .-> INET((Internet))
    INST["Solo para instalar:<br/>PyPI · Hugging Face · GitHub"] -. sin datos de prospectos .-> PC
```

## Qué cambió y por qué

| En U4 | En U5 | Decisión |
|---|---|---|
| Gemini 3.5 Flash‑Lite | Qwen3‑1.7B INT4 · OpenVINO GenAI · CPU | El texto del prospecto no sale de la PC; sin cuota que se agote |
| LangGraph (11 nodos) | Bucle propio del esqueleto 5.3 + skills | Menos dependencias; las mismas fronteras (clasificar → skill → herramienta → aprobación) |
| MCP en Render + Supabase faq | `datos/faq.csv` + `buscar_faq` determinista | La FAQ es pequeña y pública; no justifica un servidor |
| Supabase (prospectos, escalaciones) | SQLite local | Un solo equipo; respaldo con copia del archivo |
| Gmail SMTP | Borrador en `salidas/` | Enviar correos exige red: lo hace una persona |
| Telegram | Panel del asesor | Sin red |
| LangSmith | Bitácora JSON local sin texto | La traza de U4 llevaba el nombre del prospecto a la nube (riesgo residual 4 de U4) |
| `interrupt()` + panel | Aprobación en el panel + acciones de solo código | La política fija decide qué acciones requieren aprobación |

**Alternativa descartada:** mantener LangGraph y apuntar `ChatOpenAI` a OVMS en Docker
(127.0.0.1:8000/v3). Conservaba más código de U4, pero OVMS en Docker para Windows corre solo en
CPU dentro del contenedor (~4× más lento en la práctica 5.1‑5.2) y agrega un servicio y un puerto.
