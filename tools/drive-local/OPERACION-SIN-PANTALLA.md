# TD-460 · Operación local sin pantalla

14 de diciembre de 2026. Revisión del emisor, código de 4.6.0 y contrato de [VIDEOS-02](VIDEOS-02.md). **V01 permanece bloqueado.** No se abrió la interfaz, no se accedió a videos, sesiones o claves y no se consultaron servidores HTTP. Sin instalación, cambios de configuración, pruebas grandes ni despliegues. El segundo equipo no fue inspeccionado desde este proceso. La disponibilidad previa del lector no acredita una CLI o un MCP operativo allí.

## Qué está disponible

| Superficie | Evidencia y alcance | Límite |
|---|---|---|
| MCP de auditoría instalado | Registro habilitado en Codex por stdio. Se compararon hashes con 5ee1297 y se ejecutaron solo initialize y tools/list. El proceso anunció 14 herramientas. | Su código de resumen y validación de rutas es anterior a [P0](https://github.com/stockariox-app/Telegram-Drive/blob/21d88510796b723d223b9dceb2f0a78dc58456fb/tools/drive-local/P0-44c67da.md) en la rama separada indicada abajo. No usar el recuento de pendientes como prueba de restauración. No se ejecutaron llamadas a datos ni el panel. |
| [Adaptador VIDEOS-02](videos_stdio.py) | Sin capacidad al arrancar. Solo con --fixture ofrece td_video_status y td_video_plan sobre cinco metadatos inventados. | No conoce el inventario privado ni actúa sobre Telegram. No instalado. |
| [Cliente Rust td](../../cli/src/main.rs) | Está en el repositorio como [cliente REST separado](../../cli/Cargo.toml). No encontrado en PATH, carpeta de la aplicación, recursos, ubicación habitual de Cargo ni compilación release local. | No se ejecutó ni compiló. No es un modo de app.exe. Faltan el cliente y el backend REST activo en esta instalación. |
| WebDAV y unidad virtual | Listener de la aplicación en 127.0.0.1:8551. El otro listener en 14201 es de medios. Semántica de lectura de metadatos y contenido ordinario mediante PROPFIND y GET. | Sin prueba de audiencia ni identidad global. WebClient tiene el límite observado de 50.000.000 bytes. [WebDAV](../../app/src-tauri/src/webdav.rs#L822) no admite manifiestos TDMP1 como archivo ordinario. No se usaron estos servicios ni auxiliares sin parches. |
| Aplicación de escritorio | Proceso local 4.6.0. [Registro interno de comandos Tauri](../../app/src-tauri/src/lib.rs#L1457). | Los comandos internos requieren contexto nativo. No son órdenes externas de consola ni métodos de MCP. |
| REST | No había listener REST adicional ni archivo de ajustes REST en la ubicación prevista. El [valor predeterminado](../../app/src-tauri/src/commands/api_settings.rs) es deshabilitado. | No se habilitó ni se probó por red. No se recomienda abrirlo como requisito del diseño. |

El parche [21d8851](https://github.com/stockariox-app/Telegram-Drive/commit/21d88510796b723d223b9dceb2f0a78dc58456fb) es un candidato aislado. Esta rama no lo fusiona. La copia instalada de Drive.ps1 coincide con 5ee1297. Compare calcula hashes de dos archivos locales. Check consulta WebDAV, Inventory escribe en el diario, Verify descarga y registra datos. Ninguno sirve para identificar la audiencia. Preflight.ps1 puede leer las muestras locales. No se ejecutó ninguno en este corte.

### Catálogo que anunció el MCP instalado

- drive_backup_summary, td_backup_status, td_pending_actions y td_error_report leen el diario o agregados locales. La versión instalada puede descontar una coincidencia local sin recibo vinculado.
- td_inventory, td_list_files, td_search, td_find_duplicates y td_space_report consultan instantáneas, candidatos o espacio local. No constituyen un catálogo remoto exhaustivo.
- td_health, td_storage_summary y td_transfer_status muestran accesibilidad local o contadores. Una unidad accesible no identifica la cuenta. td_list_folders usa una instantánea numerada y td_verify_backup compara una muestra fija local. No son consultas de miembros ni una restauración independiente.

### Comandos de lectura del cliente td, solo por inspección de código

[El cliente](../../cli/src/client.rs) espera REST de loopback. td health consulta estado y versión sin credencial. td folders, td ls, td search, td stats y td dupes requieren autenticación. Admite --json. La salud no comprueba la cuenta. El [listado de carpetas](../../app/src-tauri/src/api_routes.rs#L2050) utiliza [discover_folders](../../app/src-tauri/src/api_catalog.rs#L368) y devuelve metadatos con id y nombre, más indicadores de visibilidad. El [formato tabular](../../cli/src/output.rs#L63) muestra ID y nombre. El indicador de publicación se deriva del nombre público. No acredita miembros, administradores o invitaciones vigentes. Los listados pueden estar truncados. Ante cobertura incompleta o sin prueba suficiente de cobertura, no decidir ausencia por una búsqueda negativa.

## Capacidades reales y brechas

| Necesidad | Mecanismo encontrado | Qué falta para operar sin pantalla |
|---|---|---|
| Cuenta, canal y audiencia | [cmd_workspace_account](../../app/src-tauri/src/workspace/mod.rs#L137) devuelve el propietario del espacio local. El catálogo descubre identificadores de canal. | Verificación viva del usuario autenticado en ambos equipos y del canal correcto. No se identificó una consulta soportada que entregue la audiencia completa al cliente de consola. Incorporar comprobación autorizada de miembros, roles y vías de acceso con prueba de cobertura. Si los permisos no bastan, bloquear. |
| Copia | td upload envía documentos ordinarios y puede usar Mensajes guardados si no se especifica destino. REST también registra copia entre ubicaciones de Telegram. | Prohibir destino implícito. Copiar dentro de Telegram no sube el original local. No hay idempotencia de negocio acreditada por un ID de mensaje. |
| Continuación | La [cola nativa](../../app/src-tauri/src/lib.rs#L1590) ofrece cmd_transfer_list, cmd_transfer_resume y cmd_transfer_retry. [El escritorio](../../app/src-tauri/src/commands/fs/upload.rs#L270) selecciona TDMP1 cuando corresponde. | td no expone esa cola. Un lote HTTP no prueba reanudación por bloques. No repetir un envío incierto. No prometer reanudación de bytes donde solo se pueda retomar una tarea. |
| Restauración | [td download](../../cli/src/files.rs#L150) puede validar SHA-256 y publicar un archivo nuevo sin sobrescribir. El motor nativo [resuelve manifiestos](../../app/src-tauri/src/commands/fs/download.rs#L319). | Cliente B con origen remoto exacto, sesión propia, destino local nuevo y caché aislada. Exigir evidencia verificable de lectura remota, no solo hash de una copia local. La CLI REST no sustituye al lector nativo TDMP1. |
| Retiro | td rm elimina un mensaje remoto. [cleanup](../../app/src-tauri/src/workspace/cleanup.rs) aplaza eliminación en Telegram y permite retirar la solicitud durante la gracia. | Ninguno retira de forma verificable el original de C. No ofrecer borrado ni retiro en este contrato. Una etapa separada futura requeriría autorización por objeto, identidad y hash revalidados, reversibilidad, recibo de restauración y medición antes/después. |

## Cliente de prueba incluido

[td_plan.py](td_plan.py) llama por stdio al mismo servidor de VIDEOS-02 mediante ejecutable y argumentos fijos. Sin shell, parámetros de rutas libres, datos reales ni herencia de credenciales del entorno al hijo. No hay un segundo simulador. Una invocación genera una solicitud, realiza una llamada MCP y devuelve un comprobante efímero simulation_only. El SHA-256 cubre solicitud y resultado en JSON canónico de esta implementación. No es firma, prueba de origen ni recibo de transferencia. Los identificadores no persisten entre ejecuciones.

Desde esta carpeta, con Python 3.10 o posterior y sin instalar nada:

~~~text
python -I -B td_plan.py --fixture status
python -I -B td_plan.py --fixture plan V01
python -I -B td_plan_e2e.py
python -I -B videos_stdio_e2e.py
~~~

V01 ficticio equivale a 37 bytes de metadatos inventados. Resultados en Windows aislado con Python 3.13: tres comprobantes sintéticos validados, incluido margen insuficiente, y siete entradas rechazadas. La suite original pasó sus 22 rechazos de solicitudes, las comprobaciones de sesión y los dos casos de repetición posterior a pérdida de autorización. Ninguna transferencia ni recibo independiente. No se probó el segundo equipo.

## Propuesta para dos equipos, todavía no implementada

1. Un único agente local por equipo, integrado en el proceso de confianza que ya mantiene su sesión. CLI y MCP serían clientes del mismo contrato tipado. Usar stdio y, solo si se aprueba, canal local de Windows con ACL del usuario y autenticación mutua del proceso. Sin HTTP nuevo, shell, URL arbitraria, reenvío genérico de comandos Tauri ni acceso a archivos de sesión. Una sesión stdio local no conecta por sí sola dos PC.
2. A es el único emisor. B solo puede leer el objeto autorizado, restaurarlo a un destino nuevo y emitir un recibo. Identidad revocable por usuario, proceso, equipo, rol, cuenta, canal, versión del lote y tiempo. La autoridad de B no permite subir. La autoridad de A no permite certificar su propia recuperación. Para EVA remota se requiere un mecanismo de entrega y retorno aprobado aparte. Mientras falte, solo operación local y cotejo privado de atestaciones.
3. Contrato futuro, distinto de los dos verbos ficticios. Plan devuelve operación opaca, versión de origen, cuota, margen, cobertura, audiencia cotejada, vigencia y bloqueos. Ningún cliente elige rutas, claves o destinos. La autorización de un plan firma el conjunto exacto de archivo, versión, política, destino, roles y caducidad. Cambios invalidan el plan. No se ejecuta por haber consultado el estado.
4. Una ejecución por plan. A persiste intención bajo bloqueo por identidad NTFS, versión, digest, cuenta y canal antes del envío. CLI y MCP consultan el mismo diario durable. La misma clave devuelve el resultado previo. Si el efecto es incierto, consultar cola y canal, sin reenvío automático. Registrar mensaje o manifiesto y versión de la operación. Ante fallo entre publicación y asiento no garantizar exactamente una vez sin reconciliación remota.
5. B compara la cuenta y el canal mediante identidad estable, valida espacio, toma el mensaje confirmado y verifica descarga, tamaño, SHA-256 y partes cuando corresponda. Vincular firma independiente a operación, desafío de un solo uso, equipo, identidad remota, versión y tiempo. A verifica la firma y consume el desafío una sola vez. Estados previstos: plan bloqueado o listo, aprobado, en curso, incierto o publicado, restaurado, verificado o error. La verificación nunca habilita limpieza.

## Aprobaciones necesarias, por separado

- Revisión de Jade y aprobación de una versión corregida, compilación verificable e instalación en cada PC. No instalar el cliente Rust por sí solo esperando resolver las brechas. Si se eligiera REST como alternativa, requeriría aprobación expresa para habilitarlo y custodiar credenciales locales independientes. No resolvería por sí solo audiencia, cola ni recibos.
- Aprobar la integración local tipada con el motor nativo y permisos mínimos para consultar identidad viva, catálogo, audiencia y cola. Autorizar por separado el acceso local de EVA en cada PC y cualquier transporte entre equipos, con revocación y sin compartir la sesión de Telegram. No se presupone acceso remoto.
- Vincular ambos equipos a las identidades verificadas y a una audiencia aceptada. Aprobar el destino de restauración exclusivo de B y la identidad que firma recibos. Comprobar que la ejecución no requiera diálogos interactivos ni eludir desbloqueos de seguridad.
- Conservar la decisión previa de la titular sobre el lote sin ampliarla. Antes del primer envío, comprobar alcance vigente de una sola copia, plan concreto, cotejo de ambos equipos, exclusión de otros emisores, deduplicación, espacio y presupuesto. Si falta evidencia, continuar bloqueado. Cualquier retiro exigiría autorización posterior independiente y una capacidad fuera de este diseño.
