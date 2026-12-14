# Telegram Drive 4.6.0 · piloto de respaldo local

Base del piloto [43d5de9](https://github.com/stockariox-app/Telegram-Drive/commit/43d5de9112901158239e302b1e90e1404989cb67). La rama de desarrollo contiene herramientas locales. No instala una nueva versión de Telegram Drive. [Continuación en Windows y criterios de aceptación](WINDOWS.md).

## Qué mide cada componente

- `Preflight.ps1` entrega un diagnóstico de Windows sin nombres de usuario, rutas o claves. No inicia servicios. La firma, versión y huella sólo pueden informarse si se identifica el ejecutable de Telegram Drive.
- `LocalPaths.ps1` valida rutas absolutas, directorios ascendentes y el tipo de volumen antes de acceder a los archivos. En Windows sólo se admite C local fijo para datos del piloto. Se rechazan UNC, flujos alternativos, redirecciones y marcadores de nube detectables. El montaje admite exclusivamente T. Usar un perfil privado sin escritores concurrentes. No garantiza protección frente a un proceso local que intercambie directorios durante la validación.
- `Drive.ps1` acepta Check, Mount, Unmount, Inventory, Copy, Verify y Compare. Check es la opción inicial y consulta WebDAV sin abrir el registro. La conexión admite sólo 127.0.0.1, sin proxy, redirecciones ni cookies. Introducir el enlace exclusivamente en el aviso oculto local. No registrarlo. Windows puede mostrarlo en propiedades de la conexión o diagnósticos.
- `New-Fixtures.ps1` crea un archivo de prueba aleatorio por vez con creación exclusiva. No cambia ni elimina un archivo existente. Durante el piloto, Copy en Windows sólo admite los nombres, carpeta y tamaños de estas muestras. Usar exclusivamente archivos generados por el script. Los nombres y tamaños por sí solos no acreditan procedencia.
- `summary.mjs` ofrece agregados por stdio en Node 20 o posterior. Sin shell, argumentos de ruta, trazas de clientes ni red. No hay acceso remoto ni servicio residente.

## Reanudación sin duplicados

El diario privado está en `%LOCALAPPDATA%\DriveLocal\events.jsonl`. El proceso toma un bloqueo exclusivo en el mismo perfil para el inventario o la transferencia. No coordina otras aplicaciones ni equipos. Mantener una carpeta de pruebas privada y un único escritor.

La versión anterior incluía el contenido en la clave y podía repetir un PUT tras un 503, modificación del archivo y 404. Ahora el identificador depende del alias estable de la cuenta y del par carpeta y nombre normalizado en Unicode NFC y mayúsculas. El hash de los bytes se compara por separado. El alias lo declara el operador. WebDAV no certifica la identidad de la cuenta. Confirmarla en la aplicación antes de cada tanda y detenerse ante cualquier cambio.

1. Antes del PUT se persiste UNCERTAIN y se fuerza el vaciado del diario. El PUT usa If-None-Match con asterisco. Nunca se modifica un objeto observado como existente.
2. Si hay una publicación previa, un 404 no habilita otra subida. Un cambio de contenido no desbloquea el destino. Los pendientes de otra cuenta en el mismo destino bloquean el envío. Los pendientes antiguos sin identidad de destino bloquean las transferencias hasta una revisión privada. No vaciar ni editar el historial para eludir estos controles.
3. Para reconciliar, consultar el destino y usar Verify con la misma cuenta y el original intacto. READING reserva la descarga. Si se interrumpe la lectura queda pendiente. MISMATCH requiere investigación y conservación de ambas copias. El piloto exige HTTP 200 y longitud declarada coincidente.
4. MATCHED significa que el SHA-256 obtenido por WebDAV coincide. Puede haber caché. Los VERIFIED históricos se presentan como coincidencias antiguas. La recuperación independiente y la retención futura todavía requieren comprobación externa. Nunca borrar originales por estos estados.

El presupuesto limita las reservas por perfil del piloto a 5 GiB por sentido. Las reservas fallidas permanecen contabilizadas. No equivale a tráfico físico, reintentos de la aplicación ni descargas de otros clientes. Descontar esas operaciones del presupuesto total antes de continuar. El margen mínimo de C es 10 GiB más el tamaño del archivo antes de cada fase, ampliable con -ReserveGiB. La herramienta no supervisa continuamente el uso de caché ni impone límites a otros procesos.

## Inventario y resumen

Ejecutar en la carpeta de herramientas con PowerShell 7.2 o posterior. Elegir un directorio personal local ya comprobado. El inventario sólo cuenta videos visibles de primer nivel por metadatos. No recorre unidades completas, Google Drive ni carpetas de sistema. Los bytes lógicos no acreditan espacio recuperable.

~~~powershell
./Drive.ps1 -Action Inventory -Source ([IO.Path]::Combine($HOME,'Videos'))
node summary.mjs --summary
~~~

Para el cliente MCP local configurar node y la ruta absoluta al script como único argumento. Herramientas sin parámetros disponibles en esta revisión

- drive_backup_summary, td_health, td_inventory y td_storage_summary
- td_backup_status, td_transfer_status, td_pending_actions y td_error_report

La salud corresponde al diario local. El estado de Telegram, la cuenta y T siguen sin confirmación. El resumen requiere un diario existente y válido de hasta 16 MiB. Aún faltan las consultas remotas, la recuperación independiente y la integración con EVA. No publicar WebDAV o REST ni habilitar una cola remota sin autorización específica.

## Pruebas y límites

Desde este directorio, en Linux aislado con Python 3, PowerShell 7.5 y Node 20 o posterior, ejecutar `python3 e2e.py`. El servidor local simula WebDAV. Usa carpetas temporales y procesos reales. Nunca ejecutar este ensayo con datos reales. Desde la raíz ejecutar `node scripts/check-test-policy.cjs` y revisar la publicación con `node scripts/check-android-publication.cjs --range 43d5de9..HEAD`.

La transferencia de la herramienta se limita a archivos ordinarios de hasta 500 MiB y tandas de hasta cinco. El servidor de la aplicación rechaza manifiestos multipartes en WebDAV. Se excluyen nombres reservados y extensiones tdpart, tdpart.json y tdenc. No renombrar estos objetos para forzar la transferencia. No se habilitan archivos reales, eliminación, instalación externa, recuperación multipartes por el Explorador ni despliegues.
