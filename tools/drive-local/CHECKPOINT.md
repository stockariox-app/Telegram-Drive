# Piloto de Windows del 14 de diciembre de 2026

## Estado y arquitectura

La rama codex/integracion-460 conserva el trabajo previo en 3f0473e, la revisión de Jade ff24386 y la integración 5acb95b. La aplicación de escritorio sigue siendo la distribución 4.6.0. El binario instalado no tiene firma Authenticode. Su SHA-256 coincide con el app.exe extraído del instalador oficial de [4.6.0](https://github.com/caamer20/Telegram-Drive/releases/tag/v4.6.0), verificado frente al resumen de la publicación. La comparación acredita igualdad de bytes. No acredita la seguridad de cada dependencia.

El Explorador usa WebClient y T mediante WebDAV local autenticado. El servidor de medios y WebDAV escuchan en loopback. REST permanece inactivo. La escritura WebDAV estaba activa al comenzar y sigue activa. La exposición de contenido cifrado desbloqueado está desactivada. Las propiedades de red pueden revelar el enlace. Evitar capturas, registros de red y perfiles compartidos. Revisar las ACL de la sesión antes de ampliar el acceso. No copiar la sesión.

## Operación

- Desde PowerShell 7 en tools/drive-local, ejecutar ./Preflight.ps1 y ./Drive.ps1 -Action Check -JumaDrive. Se valida el acceso directo existente, la huella del enlace, el puerto, el proceso y el binario. Si cambia la versión, volver a comparar la distribución antes de actualizar la huella.
- ./Mount.ps1 conserva jumaDrive y solicita una asignación persistente. Reconoce la abreviación de Windows sin DavWWWRoot. ./Mount.ps1 -Unmount retira únicamente la coincidencia de T sin forzar. Desmontaje, montaje y lectura probados. Falta reiniciar Windows y la aplicación completa. No se instala arranque automático.
- La cuota semanal de 1024 GiB ya estaba guardada. Se leyó antes y después y los contadores crecieron. No editar bandwidth.json. La cuota interna no representa un contrato de Telegram.
- La primera fase comprobó 4 KiB, 10 MiB, 100 MiB y 1 GiB por SHA-256. El intento duplicado pequeño no creó otra copia. Un PUT truncado no dejó objeto visible ni staging. Se comprobó HTTP 206. La lectura continua del GiB se interrumpió y se recuperó sin otro PUT con 128 rangos de 8 MiB y hash completo. El recuperador experimental es privado y específico del ensayo. No se ofrece como motor de producción.
- Tras integrar se generó 1 MiB con New-Fixtures.ps1. Se comprobó la copia WebDAV y después se descargó por la interfaz nativa a Descargas con Conservar ambos. El consumo de descarga aumentó exactamente 1048576 bytes. Drive.ps1 -Action Compare y td_verify_backup comprobaron igualdad. Esta segunda vía usa la misma cuenta y aplicación. No se probó un dispositivo independiente.
- El diario del piloto conserva las reservas fallidas. Para esta instalación se suman márgenes conservadores de 2 MiB de subida y 1700 MiB de descarga a los eventos para cubrir el tráfico antiguo y la restauración externa al diario. Revisar todos los clientes antes de más pruebas. El límite por sentido es 5 GiB. No repetir una operación incierta. Conservar los originales.
- La unidad nativa declara 50000000 bytes de límite de WebClient. Las pruebas grandes usaron HTTP directo. El servidor WebDAV rechaza TDMP1 y los PUT de más de 2000000000 bytes. No se publicaron archivos mayores, no se alteraron TDENC2 ni los manifiestos. Faltan recuperación cifrada y multipartes reales. El siguiente paso requiere un lector de manifiestos autenticado y verificación por parte, con aislamiento de cuenta y reserva suficiente en C.

## Inventario y consultas

python inventory.py lee metadatos de carpetas de usuario locales y Mi unidad de G y H. Excluye rutas redirigidas, áreas de sistema y archivos sensibles identificables. No interpreta la capacidad virtual como cuota contratada. La ausencia de atributos de nube no demuestra disponibilidad local en Drive. Los tamaños físicos corresponden a candidatos locales medibles. Las coincidencias de tamaño y extensión requieren revisión. No hay limpieza automática.

Los informes privados y Panel.html quedan en DriveLocal dentro de LocalApplicationData. Ejecutar ./Panel.ps1 para renovar la instantánea. El panel es externo a la aplicación. La lista de carpetas es una instantánea numerada. El historial previo se cuenta por separado. El MCP por stdio acepta búsquedas acotadas sobre metadatos locales, sin nombres ni rutas de cliente. Para quitar el registro local usar codex mcp remove telegram_drive_audit. Conservar los informes y el diario.

python eva_local.py prueba una cola en memoria con firma HMAC efímera, vencimiento, identificadores únicos y lista de consultas permitidas. Sin conexión remota. Antes de cualquier despliegue se requiere autorización específica, identidad revocable, registro durable, minimización de respuestas y transporte saliente autenticado. No se habilitan acciones remotas ni eliminación.

## Reversión y límites

Desmontar T con Mount.ps1 -Unmount, retirar el registro MCP y conservar jumaDrive. No borrar canales, muestras ni diarios. Los scripts no actualizan el instalador. No desplegar en main. Sigue pendiente confirmar cambio de cuenta real, renovación de token, apagado y reinicio, desconexión de Telegram y disco lleno sin afectar la operación habitual. El alias del piloto no sustituye una identidad de Telegram verificada.

## 14 de diciembre de 2026 · Consulta local y primer lote

[Drive Live](DRIVE-LIVE.md) recoge la conexión al catálogo y sus límites. En A se probó el registro adicional de lectura usando el comando y los argumentos guardados. El montaje reconoce 13 de las 13 carpetas previstas. El lote incluye 47 videos de Descargas con 69.624.270.848 B físicos inventariados, 34 con comprobaciones iniciales conformes y 13 en revisión. C libre al consultar el lote 25.345.490.944 B. La alternativa de dos objetos con V01 y un multipartes sumaría 4.983.492.608 B de asignación si se autorizase posteriormente el retiro tras verificación. Alternativa de cuatro ordinarios por 4.871.114.752 B. No sumar ambas. Sin transferencias ni retiros.

En el registro actual td_live_scope respondió verified_build_required. El descubrimiento privado 6caea42 y la cuota anticipada 62240e3 necesitan comprobación nativa en B. La prueba local de ocho casos pasó en A, incluida denegación de la consulta nativa con entrada redirigida. El registro de lectura no habilita escritura, restauración ni acceso desde otra laptop. No se ha reemplazado el ejecutable en A.

## 14 de diciembre de 2026 · Segundo corte de integración

A conserva el ejecutable original. El registro de consulta td-drive-live ya utiliza el paquete ba1600a de ocho herramientas. Disponible en C al corte 25.373.958.144 B. B confirmó tres pruebas de cuota en 62240e3 e inició a las 21:25 de Chile la compilación de a0432fb con frontend, sin empaquetado, tras verificar las dependencias. No sustituir ninguna instalación con artefactos de desarrollo. Ver [distribución](DRIVE-LIVE.md) y [cambios de concesión y recuperación](V01-GRANT.md) en la rama de trabajo separada. No se enviaron ni retiraron videos.

## 14 de diciembre de 2026 · Coordinación de V01

En codex/v01-grant se conservan la fila de recuperación y su bloqueo de reenvío (3c22a27), el cotejo local y la privacidad de 04 y 05 (b0bdc4e), y el [enlace interno cifrado](V01-GRANT.md). Aprobada la finalidad de ambos canales, todavía sin verificación de los dos equipos. El último control de B a las 21:50 registró compilación activa de a0432fb en codex/drive-live-stdio, 116 archivos del frontend y ninguna huella final de ejecutable. A las 22:08 en A quedaban 25.402.986.496 B libres. Las dos pruebas de consola redirigida y 17 rechazos del diálogo ficticio pasaron en A. Ninguna copia o retirada. Ningún instalador, activación de red o modificación de main.
