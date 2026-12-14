# Retomar el piloto en la laptop

Ver [estado y pruebas reales posteriores](CHECKPOINT.md). Las instrucciones siguientes describen la base de Jade y el montaje de sesión.

## Punto de partida histórico

Usar una copia independiente de la rama de desarrollo en C local. Comprobar el commit publicado y los cambios locales antes de integrar. Preservar el trabajo de otras sesiones. No usar D para código, caché, temporales o diagnósticos. No alterar la ubicación jumaDrive, Tailscale, el VPS, protecciones ni cuentas comerciales. No usar consola elevada por defecto. No enviar enlaces, contraseñas, rutas, inventarios, nombres personales ni capturas de propiedades de unidades.

La regresión en Linux pasó con PowerShell 7.5.4, Node 24 y WebDAV simulado. Se reprodujo el doble PUT sobre la base y se comprobó un único PUT tras la corrección. Se probaron las comparaciones de 1, 10 y 100 MiB, el presupuesto agotado, un destino distinto al esperado, el alias alternativo, diario antiguo incierto, diario truncado, enlaces y el resumen stdio. No hay evidencia aún de instalación, montaje real, configuración de cuota o restauración desde Telegram.

## Secuencia en Windows

1. En la carpeta de herramientas ejecutar `./Preflight.ps1` con el puerto configurado en la app mediante -DavPort si difiere de 8551. Comprobar RAM, C, letra T, WebClient, WinFsp, versión, hash y firma del binario frente a la distribución de confianza. Confirmar por separado el origen, las actualizaciones, la caché, la disponibilidad de Rclone y que REST esté desactivada o autenticada y restringida al equipo. Si el proceso no se identifica o el puerto se comparte, no introducir secretos hasta aclararlo.
2. Confirmar cuenta, WebDAV en modo de lectura y lectura de archivos protegidos desactivada. Ejecutar `./Drive.ps1 -Action Check` y luego `./Drive.ps1 -Action Mount` en una terminal interactiva. Sólo la titular introduce el enlace local en el campo oculto. No enviarlo al agente. Validar navegación en T y en jumaDrive sin sacar capturas que incluyan la ruta de red.
3. Repetir Mount para comprobar que se reconoce el mismo destino. Si T pertenece a otro destino no desconectarla. Este montaje es de sesión. Tras un reinicio normal de la aplicación, comprobar lectura y repetir Mount únicamente si corresponde. No hay tarea de inicio automático. Para revertir, cerrar los archivos del piloto y ejecutar `./Drive.ps1 -Action Unmount` con el mismo enlace. Sólo intenta retirar la coincidencia exacta sin forzar. Comprobar que jumaDrive se conserva. Si se revocó el enlace, revisar la asignación manualmente sin exponer su ruta.
4. Registrar en privado la ventana semanal, subida, descarga y límite actuales. En la configuración de ancho de banda de Telegram Drive introducir 1024 GiB y guardar. Volver a abrir la pantalla y comprobar 1 099 511 627 776 bytes, sin reinicio de contadores dentro de la misma semana. Al revertir, usar el valor previo en la misma interfaz. No modificar los archivos de contabilidad. Referencias [interfaz](../../app/src/components/desktop/dashboard/settings/BandwidthSettings.tsx) y [persistencia](../../app/src-tauri/src/bandwidth.rs).
5. Hacer el inventario por metadatos sin descargar objetos de nube. Mantener separados C físico, unidades virtuales y cuotas de Google. El inventario incluido cubre sólo videos locales. La identificación de unidades de Google, permisos, tamaños físicos, categorías y candidatos privados sigue pendiente.
6. Verificar una carpeta de pruebas privada y exclusiva, creada sólo si falta. Contabilizar el tráfico de todos los clientes. Empezar con 1 MiB. Si la aplicación permite cambios, recordar que otros clientes con el enlace podrían borrar archivos. Aislar los demás escritores. Si no es seguro habilitar cambios, mantener WebDAV de lectura y subir sólo la muestra desde la aplicación. No realizar dos subidas del mismo objeto.

~~~powershell
./New-Fixtures.ps1 -SizeMiB 1
$sample = Join-Path $env:LOCALAPPDATA 'DriveLocal\Synthetic\td-pilot-1-MiB.bin'
# Sólo si se eligió el envío por WebDAV y se comprobó la cuenta y la carpeta.
./Drive.ps1 -Action Copy -Account piloto01 -Folder Prueba -Source $sample
# Restablecer el modo de lectura en la aplicación, incluso tras un fallo.
./Drive.ps1 -Action Verify -Account piloto01 -Folder Prueba -Source $sample
node summary.mjs --summary
~~~

7. Recuperar la muestra a otra ubicación local segura mediante una sesión o cliente independiente sin caché compartida. Comprobar directamente la cuenta, carpeta y mensaje. Ejecutar `./Drive.ps1 -Action Compare -Source $sample -Restored $recovered` con la ruta de recuperación definida en privado. Registrar en privado los identificadores, tamaños, ambos SHA-256, fecha, fuente de recuperación y resultado. Si el origen de los bytes no se puede acreditar, mantener pendiente. No eliminar muestras ni originales.
8. Repetir con 10 y 100 MiB sólo tras el éxito del paso anterior y si existe margen. Probar reconexión y el cliente MCP local. Ante un fallo no repetir el envío. Conservar el diario y comprobar el efecto. No inducir cortes en servicios compartidos. Las pruebas mayores y de cifrado requieren un flujo distinto compatible y presupuesto suficiente.

## Registro de avance

Devolver únicamente commit, hora de Chile, versión, comprobación de procedencia, espacio libre, estado de T y jumaDrive, cuota y continuidad de contadores, bytes de ensayos por sentido, cantidades coincidentes, pendientes, errores y próximo paso. Separar simulación, comparación WebDAV y recuperación independiente. La autorización de limpieza, acceso persistente remoto y despliegue permanece fuera del piloto.

Quedan por implementar detección automática de cambio de cuenta entre peticiones, control continuo de espacio, inventario completo, cola autenticada saliente, panel en español y soporte seguro de multipartes. Mantener desactivadas las acciones remotas. No fusionar el piloto en main.
