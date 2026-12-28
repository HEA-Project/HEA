# HTS v0.8 — Verificación y aceptación

**Estado:** estrategia de pruebas definida  
**Depende de:** v0.1–v0.7

## Capas de pruebas
1. Unitarias: reglas puras, límites, puntuaciones y transformaciones.
2. Contratos: esquemas, eventos, errores, versiones e idempotencia.
3. Integración: host con cada adaptador real o simulado.
4. Seguridad: permisos negados, prompt injection, path traversal, filtración de secretos y acceso cruzado.
5. Resiliencia: cierre abrupto, recuperación, corrupción y restauración.
6. Rendimiento: RAM, CPU, latencia, tokens/s, FPS y temperatura.
7. Aceptación: escenarios completos y repetibles.

## Criterios mínimos de aceptación
- 100 % de eventos inválidos rechazados en el corpus de pruebas.
- Ninguna acción externa sin capability explícita y autorización del host.
- Ningún acceso del sandbox a la memoria privada.
- Recuperación desde copia cifrada demostrada.
- EFES permanece dentro de rangos y cada transición es trazable.
- ACP se detiene al agotar presupuesto y puede permanecer inactivo.
- Fallo de LLM/TTS/avatar no corrompe memoria ni bloquea el host.
- JSON válido: objetivo inicial ≥95 % en N pruebas, con N y corpus fijados antes de evaluar.

## Evidencia
Cada resultado guarda commit/revisión, entorno, datos de prueba, comando, salida y fecha. Sin evidencia no hay estado "Verified".

## Criterio de salida
La matriz de aceptación está definida. Los resultados reales se rellenarán solo cuando exista código ejecutable.
