# HTS v0.7 — Runtime e interfaces de usuario

**Estado:** perfiles de ejecución y E/S definidos  
**Depende de:** v0.1–v0.6

## Perfil local
HEA debe funcionar localmente y degradarse con gracia. CPU es la ruta de compatibilidad. Vulkan en Vega 8 es una posibilidad a medir, no una condición de arranque. La carga de visión se hace bajo demanda y nunca debe competir con el LLM si la memoria disponible no lo permite.

## Modelo de lenguaje
La selección final se hace mediante benchmark en el equipo objetivo: español, seguimiento de instrucciones, validez estructurada, latencia, memoria residente y licencia. Un modelo 3–4B Q4 es una hipótesis de partida, no una selección definitiva.

## Modos de comunicación
- T-T: texto de entrada y texto de salida.
- V-V: voz de entrada y voz de salida.
- T-V: texto de entrada y voz de salida.
- V-T: voz de entrada y texto de salida.

STT/VAD/TTS son adaptadores independientes. La máquina de estados de turnos la controla el host; la detección de interrupción detiene el audio emitido.

## Avatar
Godot + glTF/VRM se consideran candidatos. El avatar recibe parámetros expresivos acotados y eventos de sincronización, nunca decide emociones ni acciones.

## Investigación web
Pipeline de búsqueda, descarga GET, extracción, evaluación de fuente y registro de procedencia dentro de sandbox de solo lectura.

## Criterio de salida
Perfiles y modos documentados; motores, modelos, licencias y FPS/latencias requieren medición y auditoría.
