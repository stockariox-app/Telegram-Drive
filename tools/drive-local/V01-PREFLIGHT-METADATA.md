# V01 · Corte operativo del emisor, 14 de diciembre de 2026

El titular eligió en conversación un canal para el ensayo. Se conserva esa decisión en privado. La carpeta final de los videos no cambió. No se ha transmitido ningún paquete a la otra laptop.

## Primera dependencia ausente

En A se confirmó un proceso de Telegram Drive 4.6.0. El MCP habilitado del emisor corresponde a c08c064. Respondió a initialize y tools/list con td_local_status, td_large_plan y td_video_inventory. No ofrece vinculación de equipos. Los dos sockets de escucha observados corresponden a WebDAV y medios. No se hicieron peticiones a ellos. No se encontró td en PATH. El conector de comprobación de Windows solo admite una prueba fija de salud.

El [comando de instalación](../../app/src-tauri/src/installation.rs#L8) indica el gestor de paquetes. [SyncPair](../../app/src-tauri/src/sync_engine/config.rs#L45) vincula carpeta y canal para sincronización. Ninguno proporciona una clave verificable del anfitrión remoto. [dispatch](../../app/src-tauri/src/v01_pair.rs#L165) exige un estado Arc de Trust que la versión candidata no registra. attestation y seal_effect son firmas de funciones sin proveedor conectado. Por tanto, ni siquiera un build exitoso de la rama basta para autenticar dos equipos.

El primer insumo para B es la referencia a un proveedor local ya aprobado que pueda firmar un desafío nuevo en cada equipo y presentar su clave pública. No enviar credenciales. Sin ese proveedor hay que habilitar, en un build aislado revisado, una opción de emparejamiento temporal de prueba. Solo entonces corresponde comparar en persona las dos huellas públicas esperadas y confirmar los roles una vez. Hoy no existe ese control en la aplicación examinada. No se pide seleccionar otra carpeta. Una clave entregada únicamente por el propio canal no prueba la identidad del remitente.

## Preflight real de solo metadatos

En A, python -I -B -S v01_preflight.py. Lee el registro privado existente y consulta atributos NTFS de una sola referencia. En una comprobación adicional se prohibieron por auditoría de Python las aperturas bajo Descargas, sockets y subprocesos. El control pasó. Un argumento inesperado se rechazó con salida 2. No se usaron claves ni se volvió a ejecutar el ensayo local anterior.

| Control | Evidencia |
|---|---|
| Origen | Coinciden volumen, identidad NTFS, longitud, fecha de modificación y enlace único. Sin lectura del contenido ni nuevo SHA-256. |
| Capacidad | Segunda lectura de C de 24.911.941.632 B. Mínimo estimado de 12.691.379.162 B. Margen de 12.220.562.470 B. |
| Intentos | Inventario anterior sin intento registrado. No demuestra cola o historial en vivo. |
| Destino final | El cotejo histórico observó carpeta vacía sin marca pública. No acredita cuenta y canal actuales ni miembros, invitaciones o administradores. |
| B | Sin prueba de identidad vinculada, espacio actual, publicación, Saved nuevo o lectura remota independiente en este corte. |

Resultado bloqueado. La herramienta solo informa. No permite copiar, retirar ni cambiar el destino.
