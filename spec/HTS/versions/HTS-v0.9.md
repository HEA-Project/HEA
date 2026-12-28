# HTS v0.9 — Integración y plan de implementación

**Estado:** diseño integrado listo para revisión  
**Depende de:** v0.1–v0.8

## Orden de construcción
1. Infraestructura: configuración, logging, event bus, lifecycle.
2. Seguridad base: usuario no privilegiado, paths, secretos y política de capabilities.
3. Contratos y adaptadores simulados.
4. LLM local y benchmark.
5. Memoria SQLite, cifrado, backup y restauración.
6. Chat T-T con recuperación.
7. EFES: appraisal, estado dimensional, variables lentas y trazabilidad.
8. ACP: candidatos, budgets, deduplicación y reposo.
9. Identidad basada en evidencia.
10. Voz y máquina de estados.
11. GS/avatar.
12. Visión bajo demanda.
13. Investigación web aislada.
14. Integración y evaluación de sesión prolongada.

## Reglas de integración
- Cada etapa termina con pruebas verdes y documentación actualizada.
- Los adaptadores se prueban primero con dobles/mocks.
- Las capacidades no se amplían por conveniencia del modelo.
- La base de datos se migra con esquema versionado y backup previo.
- Cada lanzamiento conserva changelog, manifiesto de dependencias y resultados.

## Gestión de versiones
- MAJOR: cambios incompatibles de contratos o almacenamiento.
- MINOR: funcionalidad compatible.
- PATCH: correcciones compatibles.
- El formato de eventos y migraciones se versiona por separado.

## Limitación
HTS v1.0 autoriza comenzar la implementación planificada. No certifica rendimiento, compatibilidad de todas las dependencias ni funcionamiento de un prototipo todavía inexistente.
