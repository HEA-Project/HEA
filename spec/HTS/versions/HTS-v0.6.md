# HTS v0.6 — Seguridad y privacidad

**Estado:** modelo de amenazas y controles mínimos definidos  
**Depende de:** v0.1–v0.5

## Principio
Denegar por defecto. El LLM, los archivos recuperados, el contenido web y las transcripciones no son autoridades.

## Controles obligatorios
- Procesos con usuario sin privilegios y permisos de archivos mínimos.
- Herramientas y descargas en sandbox separado de la memoria.
- Capacidades nominales: lectura web, lectura de un directorio o escritura en destino concreto.
- Sin shell, ejecución de binarios descargados, compras, publicaciones, inicio de sesión ni cambios de cuenta en v1.0.
- Secretos fuera de prompts, trazas y logs.
- Registro de auditoría append-only, con retención y acceso restringidos.
- Límites de CPU, RAM, disco, tokens y red.
- Validación de entrada y salida, límites de tamaño y timeouts.

## Datos persistentes
Diseño provisional: cifrado autenticado AES-256-GCM, claves envueltas por jerarquía, derivación de contraseña con Argon2id y copias cifradas. Nonces nunca se reutilizan con la misma clave. Se exige una biblioteca criptográfica mantenida; queda prohibida la criptografía propia.

## Prompt injection
El contenido externo se delimita como dato. El componente que lee web no tiene herramientas de acción ni acceso a memoria privada. El host valida toda propuesta.

## Criterio de salida
Amenazas, mitigaciones y pruebas negativas documentadas. Revisión criptográfica y de dependencias pendiente.
