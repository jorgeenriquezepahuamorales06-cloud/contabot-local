---
name: escalar-fiscal
description: Pasa a un contador las consultas fiscales personalizadas (impuestos, multas, deducciones, situación con el SAT) sin dar asesoría ni calcular cifras.
intencion: asesoria_profesional
version: 1.1
owner: Contador responsable del despacho
origen: Agente Escalamiento de ContaBot U4 (antes Supabase + Telegram)
herramientas: [registrar_escalacion]
recordatorio: Responde SOLO con el JSON de registrar_escalacion, sin texto.
red: false
aprobada: true
ejemplos:
  - "¿Cuánto ISR tengo que pagar este mes?"
  - "Me llegó una multa del SAT, ¿qué hago?"
---
# Escalar a un contador

1. NO das asesoría fiscal, no calculas impuestos y no interpretas la situación del prospecto.
2. Responde SOLO con una llamada a registrar_escalacion, con un resumen de 1 o 2 oraciones para el
   contador (sin RFC, CURP, contraseñas ni datos bancarios) y la prioridad:
   {"herramienta": "registrar_escalacion", "argumentos": {"resumen_para_asesor": "Freelancer pregunta cuánto ISR pagar con ingresos de 40 mil este mes.", "prioridad": "media"}}
   Prioridad "alta" si hay un plazo o una multa cerca; "media" en general; "baja" si es informativo.
