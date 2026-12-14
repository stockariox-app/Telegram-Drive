# V01 · Adaptador local de un solo uso

Base f11f098. Candidato Windows para revisión. Sin activación, compilación ni transferencia en A. El resultado de las pruebas de consola no constituye un recibo de Telegram.

## Entrada y autorización

El manejador de segunda instancia en lib.rs muestra la ventana y no autentica al solicitante. No se usa. El [anfitrión interno](../../app/src-tauri/src/v01_host.rs) solo recibe AppHandle de la aplicación y Approval en memoria. No registra un comando público ni acepta cuenta, origen o destino de un cliente externo. Se rechazan debug y native-e2e. El perfil se obtiene de la aplicación y la cuenta se contrasta con el cliente activo. No se abre la sesión almacenada desde otro proceso.

El anfitrión controla la dirección de la comunicación. Abre sin compartir escritura el intérprete local aprobado, coteja SHA-256 y ejecuta el [cliente de admisión incluido al compilar](v01_stdio.py) con entorno reducido y tuberías privadas. Solo copy-v01 o restore-v01. El cliente filtra el contrato y devuelve una petición ligada al desafío. Ningún resultado del hijo es una credencial, una autorización o un recibo. La invocación manual del cliente no tiene acceso a la aplicación. La confianza depende de la distribución aprobada completa del intérprete, incluidas bibliotecas, y del anfitrión legítimo.

## Ejecución nativa condicionada

- A fija identidad NTFS, tamaño y SHA-256 bajo bloqueo del origen y ancestros. Aplica solo a un archivo estándar de V01, sin ruta predeterminada, medios reproducibles, cifrado ni multipartes. Comprueba política de propietario único, cola vacía e historial vacío. Se bloquea incluso ante historial no conciliado o trabajos anteriores en la cola. Llama a cmd_upload_file en modo documento. En el contexto exclusivo de esta tarea se deshabilitan continuación anterior, reinicio de partes y reintento de publicación en el bucle de la aplicación. Se vuelve a comprobar la concesión antes del flujo y antes de publicar. El motor conserva sus reservas de ancho de banda. No se promete entrega exactamente una vez a nivel de transporte.
- B exige otra identidad de equipo y un espacio aislado aprobado. Requiere coincidencia del último mensaje, documento, canal y tamaño. Vuelve a comprobar el documento obtenido por cmd_download_file. Solo publicación Saved en la ruta nueva exacta, sin reemplazo. Calcula el SHA-256 del resultado local y lo coteja con el digest congelado. No acepta la presencia de archivos anteriores como prueba.
- Antes del efecto se crea en el perfil una intención de uso exclusivo por rol, con escritura síncrona. Un archivo existente, incompleto o incierto impide repetir. No hay limpieza automática. Un recibo del emisor solo documenta publicación. El lector calcula su propio digest. Un bloqueo posterior a la reserva exige conciliación manual, incluso si pudo no haber efecto.

## Límite de integración

Ninguna ruta de producción emite todavía Approval ni llama a run. Falta que el anfitrión de confianza autentique al agente y a ambos dispositivos, convalide el perfil y la distribución del intérprete y fije desde el registro privado únicamente V01 y el destino cotejado. Debe proveer lease con revisión de la totalidad del plan, revocación, sesión independiente, conciliación previa, saldo y espacio vivos, identidad de la contraparte y exclusión de otros emisores. No sustituirlo por una función que siempre apruebe. La concesión actual dura como máximo 60 segundos. Si vence durante la operación se bloquea el paso posterior y se conserva intención pendiente. El relevo autenticado del recibo de publicación hacia B y del recibo de restauración hacia A sigue pendiente. No se han validado procesos independientes ni la recuperación real.

## Pruebas acotadas

En tools/drive-local, python -I -B v01_stdio_test.py ejecuta el cliente incluido mediante procesos y tuberías locales con datos inventados. Dos admisiones y 36 rechazos distribuidos en tres pruebas, incluidos rol, identidad del objeto, campos extra, mensajes concatenados, cuota, margen, expiración y operaciones fuera de alcance. Ejecutar además scope_stdio_e2e.py, native_revoke_test.py, native_read_test.py y native_adapter_test.py sobre el mismo commit. La ejecución de esos contratos no compila Rust ni comprueba las reservas en disco.

En B corresponde revisar el cambio y comprobar con Cargo el módulo Windows en una copia aislada. Incluir tools/drive-local/v01_stdio.py junto al árbol Rust. Antes de cualquier activación comprobar interrupción después de crear intención, intento concurrente, cuenta cambiada, respuesta perdida y colisión de destino. Solo después procede una prueba sintética de extremo a extremo bajo autorización. Sin prueba real, sin retirar originales.
