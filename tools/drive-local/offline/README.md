# ESPACIO-01 · ensayo aislado de recuperación

Revisión de Jade del 14 de diciembre de 2026 sobre [1b979b8](https://github.com/stockariox-app/Telegram-Drive/commit/1b979b848f1606a3d332d4a36ad91336267da034) y [5ee1297](https://github.com/stockariox-app/Telegram-Drive/commit/5ee1297966228810aceb7e5214af90c1ea28a312). Todo este directorio es experimental. Funciona en Linux con Python 3.11 o posterior y biblioteca estándar. No instalar en la laptop. No usa red, archivos del usuario, credenciales persistentes, unidades montadas ni servicios externos. Sólo crea bases efímeras dentro de una carpeta temporal de prueba.

## Ejecutar desde este directorio

~~~sh
python3 -B e2e.py
python3 -B pilot.py normal
python3 -B pilot.py space
python3 -B pilot.py eva
python3 -B pilot.py panel
~~~

La última orden imprime la [maqueta HTML](panel.html) con datos ficticios. Las pruebas de fallo intencional, por ejemplo `python3 -B pilot.py uncertain`, devuelven código 1. La suite comprueba el estado exacto de cada caso.

## Integridad y reanudación

Se conserva el [formato TDMP1 congelado](../../../Docs/TDMP1_FORMAT.md). La simulación genera 8209 bytes y tres partes de 4096, 4096 y 17 bytes. El escritor prepara una identidad estable por cuenta, destino y posición lógica. SQLite con transacción inmediata conserva el UUID y el hash inicial. Antes de publicar cada objeto guarda una intención única. Un segundo intento debe reconciliar la identidad y el contenido observados, incluso si la respuesta previa se perdió. Una ausencia posterior deja UNCERTAIN y un origen cambiado deja CONFLICT. Publicar el manifiesto al final evita que una parte aislada parezca un respaldo terminado.

Un recibo privado externo al manifiesto vincula el SHA-256 de sus bytes exactos con cuenta, destino, UUID, mensaje y mapa de identidades de documentos mediante HMAC-SHA-256. El lector comprueba el recibo antes de interpretar el JSON. Valida límites, tipos, claves únicas, orden, nombres, marcadores, longitudes y referencias. Rechaza TDENC2 en esta simulación. El soporte real protegido requiere el lector nativo autenticado de [TDENC2](../../../Docs/TDENC2_FORMAT.md), sin degradación a texto plano.

Un segundo intérprete abre sólo la base de objetos simulada en modo de lectura, sin recibir el original ni consultar el diario. Recalcula SHA-256 por parte y del flujo completo en bloques de 1024 bytes. Devuelve un recibo con una clave distinta, un desafío de un uso e identidad de lector. El emisor contrasta el resultado con el digest inicial. La prueba simula la pérdida de respuesta y reapertura del diario dentro del mismo ensayo. No acredita una caída real del equipo ni persistencia de claves tras reinicio.

**Límite de confianza.** El lector corre en el mismo host bajo el mismo usuario y las claves las genera el banco de pruebas. El aislamiento es lógico. El estado máximo es SIMULATED_MATCH. Para demostrar recuperación independiente real se requiere cliente o dispositivo separado, lectura sin caché compartida, cuenta y destino comprobados, clave de atestación propia del lector y referencia de confianza externa. Confirmar el mismo conjunto de mensajes sin reenviar. No aceptar una mera etiqueta de lector distinto. No hay permiso de limpieza.

## Pico de C antes de actuar

La comprobación usa bytes disponibles en la instantánea simulada de cada fase. El umbral de espacio libre se calcula sumando los siguientes importes en bytes.

| Componente | Hipótesis del ensayo |
|---|---|
| Reserva | 10 GiB conservados del piloto |
| Diario y margen de trabajo | 1 MiB y 8 MiB adicionales, sin calibrar en Windows |
| Caché incremental | Cota ficticia de 2 MiB. Si es desconocida se bloquea |
| Archivo temporal | Una parte o manifiesto a la vez, sin concurrencia |
| Restauración a disco | Todos los bytes de salida todavía sin materializar |

La verificación por flujo no crea otra copia completa. El original y las asignaciones existentes ya reducen el espacio libre. Para reanudar sólo descontar bytes físicos acreditados de una salida que ya figure en la medición. Si se necesita otra copia, cifrado, descompresión, copia entre volúmenes o paralelismo, presupuestar ese coste antes de permitir la operación y bloquear si se desconoce.

Con una restauración **sólo aritmética** de 3 000 000 000 bytes, una parte de 1 900 000 000 y caché simulada, el umbral es 15 648 952 576 bytes. El caso con 12 GiB libres se bloquea. No se generó ese archivo. Las cifras no describen el uso efectivo de la laptop. Antes de integrar, repetir la medición por operación y por parte, impedir carreras de reserva entre procesos y detener la escritura ante pérdida de margen.

## Panel y diagnóstico de EVA

El panel actual de Codex comprueba disponibilidad de T. La maqueta separa tres lecturas y admite T sin dato. En una integración futura usar espacio disponible del volumen C para el usuario, capacidad y libre que muestre el proveedor de T con hora de observación, y límite y consumo semanal de subida más descarga de la aplicación. Si T repite las cifras de C, no sumarlas ni inferir la capacidad de Telegram. Nunca resolver nombres, extraer el enlace WebDAV o enumerar contenido para obtener esos agregados.

EVA sólo consulta las tres vistas agregadas de diagnóstico del simulador. El permiso usa clave efímera por lector, firma sobre petición exacta, vencimiento de 60 segundos, máximo de 64 identificadores de uso único y revocación local inmediata. El reloj de prueba es sintético. Los intentos de escribir, enviar rutas, repetir consultas firmadas o usar otro lector se rechazan. No se crea un canal remoto. Antes de integrar se requiere custodiar la clave fuera del cliente público, serializar permisos y revocación, comprobar identidad local, emitir sólo valores tipados, registrar auditoría privada mínima y obtener autorización para cualquier servicio persistente.

## Evidencia sin datos privados

Linux y Python 3.12.16. La ejecución normal dio tres partes coincidentes, cuatro escrituras simuladas incluyendo el manifiesto, 25 controles de espacio y coincidencia final. Ninguna transferencia real.

| Prueba por interfaz de proceso | Resultado |
|---|---|
| Multipartes, reanudación, identidad, manipulación y margen | 22 escenarios aprobados, incluidos rechazos previstos |
| Diagnóstico local | 9 controles aprobados |
| Cálculo de capacidad | 5 casos aprobados |
| Contenido HTML con T disponible y sin lectura | 2 casos aprobados, sin validación visual en Windows |

Próximo paso para EVA y Codex según la autorización vigente. Conservar el diagnóstico de Windows separado, informar únicamente agregados y mantener pendientes las pruebas reales, la gestión de claves y la incorporación del panel. Este trabajo no cambia el piloto instalado.
