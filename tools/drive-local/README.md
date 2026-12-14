# Unidad local y control de copias para Telegram Drive 4.6.0

Piloto manual con PowerShell 7.2 o superior. Revisar el código antes de usarlo. Abrir una terminal normal en esta carpeta. La app de escritorio debe estar abierta y conectada a la cuenta elegida. No cambiar de cuenta durante una tanda. No usar un disco con alertas de reparación.

## Unidad en el Explorador

En Avanzado → WebDAV mantener solo lectura y la lectura de archivos protegidos desactivada. Usar el enlace privado generado por la app únicamente en el aviso oculto de la terminal. No ponerlo en la línea de comandos. Si se regenera, los accesos existentes pierden validez.

~~~powershell
./Drive.ps1 -Action Check
./Drive.ps1 -Action Mount
~~~

El montaje usa WebClient de Windows y el usuario actual. T: se mantiene como unidad de red de sesión, sin modificar el servicio ni reemplazar una letra ocupada. Usar -Letter U si hace falta. Para desconectar, usar el menú de la unidad en el Explorador. La ubicación previa es independiente. Windows puede mostrar la ruta remota, incluido el secreto, en propiedades, diagnósticos o capturas. No compartirlos. Si falla, conservar la ubicación existente. No publicar el servicio por VPN ni abrir puertos. No se necesitan la API REST ni controladores nuevos.

## Inventario y ensayo

~~~powershell
./Drive.ps1 -Action Inventory
./Drive.ps1 -Action Inventory -Source 'C:\VideosPersonales'
~~~

Cuenta videos del primer nivel de Descargas y Videos o del directorio elegido, sin leer el contenido. Los tamaños lógicos no indican espacio recuperable. Las unidades virtuales pueden descargar archivos al leerlos. No apuntar a unidades completas ni rutas redirigidas, enlaces, carpetas sincronizadas activas o datos sensibles. Revisar los permisos y la cuenta propietaria antes de seleccionar material de Drive. No hay eliminación ni automatización de papelera.

Para ensayar sin habilitar escrituras WebDAV, crear en la app un canal privado de prueba y subir allí un archivo normal, por ejemplo demo.mp4, sin datos privados. La carpeta debe coincidir con la que muestra WebDAV. La verificación consume cuota de descarga.

~~~powershell
./Drive.ps1 -Action Verify -Source 'C:\VideosPersonales\demo.mp4' -Folder 'Prueba'
~~~

Copy es opcional. Solo para una selección expresa de hasta cinco archivos estándar no confidenciales de hasta 500 MiB cada uno. Es un límite del piloto. Usar una carpeta de destino privada y exclusiva sin otros escritores. Activar Permitir cambios solo durante la tanda si se acepta que esa opción también habilita borrados para otros clientes que tengan el enlace. Después volver a solo lectura.

~~~powershell
./Drive.ps1 -Action Copy -Source 'C:\VideosPersonales\demo.mp4' -Folder 'Prueba'
~~~

Se comprueba existencia, se solicita creación condicional y se vuelve a leer por HTTP calculando SHA-256 en memoria. La app puede usar caché temporal en C:. No es subida directa por bloques. Un archivo existente solo se compara. No se reintenta una publicación incierta ausente. Consultar la app y ejecutar Verify cuando aparezca. Una discrepancia exige conservar el original. No hay garantía de retención futura, ni de detección de cambios de cuenta. El registro identifica contenido y destino, no la cuenta. Usar un perfil de Windows por cuenta. No se transmite la clave en el registro.

Para archivos divididos o protegidos, usar la aplicación para subir y descargar a otra ruta. Comparar las dos copias locales después de recuperar la segunda desde Telegram. Este modo no acredita el origen remoto ni se suma automáticamente al registro.

~~~powershell
./Drive.ps1 -Action Compare -Source 'C:\VideosPersonales\demo.mkv' -Restored 'C:\Recuperados\demo.mkv'
~~~

## Resumen local para agentes

El registro local en %LOCALAPPDATA%/DriveLocal/events.jsonl contiene fechas, tamaños, identificadores derivados y estados. Es privado. Con Node 20 o superior, ejecutar node summary.mjs --summary para ver agregados. Para un cliente MCP local compatible con stdio usar node y la ruta absoluta a summary.mjs como único argumento. Solo expone drive_backup_summary. No tiene acceso al enlace ni a Telegram. No conecta automáticamente una cuenta de ChatGPT o EVA en la nube.

El resumen usa el último estado por identificador y el inventario más reciente. No confirma que los archivos sigan allí. Revalidar antes de considerar cualquier limpieza. Conservar una segunda copia independiente de información irremplazable.

## Comprobación

Ejecutar python e2e.py con pwsh y node en PATH en un entorno Linux aislado. Prueba procesos reales y un servidor WebDAV simulado. Pendientes Windows, WebClient, sesión real, cuotas, Drive para escritorio y cliente MCP real. El ensayo no modifica la app ni entrega un instalador.
