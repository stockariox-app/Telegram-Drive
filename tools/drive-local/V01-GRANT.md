# Autorización local de V01 · candidato de revisión

La distribución solicitada en B conserva a0432fb. Este delta se revisa aparte. No se añade ningún permiso al MCP de lectura ni se ejecuta el emisor al iniciar la aplicación.

## Alcance de la implementación

- El módulo interno v01_issuer recibe los datos revisados del anfitrión. Confirma la huella del ejecutable, identidad del proceso, cuenta, canal, audiencia, volumen, margen, cuota semanal de 1024 GiB y compromiso de la operación. Requiere claves Ed25519 distintas y una clave efímera local que no se exporta. Descarta ventanas antiguas y aperturas tras vencimiento. La versión de pruebas y la de depuración rechazan la emisión.
- Session::issue registra una sola instancia de confianza para el proceso. offer y accept solo tratan ventanas de aprobación de hasta 60 segundos. Ambas firmas deben referirse al mismo plan, que expira como máximo a los 30 minutos. La aceptación del lector queda vinculada además a la firma de publicación del emisor, mensaje y documento. El presupuesto propio incluye las reservas ya efectuadas. La cancelación retira la clave y cierra la sesión.
- execute consume la oportunidad incluso si falla. Conserva la misma autorización en memoria para reconcile. La intención duradera sigue bloqueando reenvíos inciertos después de reiniciar. El lector valida el resultado Saved, la procedencia y el digest medido. No existe retirada de originales.
- Se contrasta la cola en memoria con SQLite. Los casos sin comprobante de publicación no son aptos. Una respuesta incompleta del historial del canal bloquea V01. Solo pueden admitirse los eventos iniciales de creación y desactivación del temporizador, con autor explícito y canal exactos. No se borra historial.
- En esta rama td_live_search filtra por clase de extensión. td_live_metadata revalida una referencia de la sesión sin leer el contenido. td_organize_preview propone categorías y posibles secciones. No modifica archivos ni ofrece acceso por ruta. En A el registro de lectura se actualizó al contenido de ba1600a con ocho herramientas. Se probó la vista previa con el comando registrado y se conservó el directorio anterior.

## Condiciones pendientes

No está conectado el anfitrión externo que verifica ambos equipos, fija los dos extremos y entrega Reviewed. La prueba manual de cuenta y canal no vincula por sí sola las claves Ed25519 ni verifica la identidad de cada agente. Se requiere relevo privado autenticado para las firmas, ventanas y recibo, sin compartir claves ni usar los datos de prueba como autoridad. Ninguna solicitud MCP puede crear ese estado. El canal de ensayo no es un destino de videos ni fue habilitado para transportar datos operativos reales.

En el laboratorio de B, después de los trabajos actuales y de revisión de la rama, se requiere compilar y ejecutar la prueba nativa de cola con el filtro v01_queue:: y los mismos locks. Probar adicionalmente dos firmas válidas, huella ajena, revocación, corte de renovación, publicación distinta, carreras y cierre después de publicar en un escenario aislado antes de habilitar datos reales. No se ha probado el emisor en producción. No se incluyen acceso real multipartes, autorización de retiro, permiso de borrado o despliegue.

Las pruebas de consola del catálogo en A cubrieron ocho herramientas de emisor y siete de lector con 22 y 23 rechazos respectivamente. Las fichas positivas y la obsolescencia se comprobaron con metadatos inventados. La consulta real de la sección 05 desde A devolvió cero entradas en el montaje. Esto no acredita historial remoto vacío.

## Corrección de la conciliación y del relevo

El nuevo lector supervisado conserva la fila de la descarga. Antes de comenzar se rechaza cualquier fila V01. Tras la lectura se requiere exactamente una fila propia con resultado Saved y coincidencia del propietario, operación, carpeta, mensaje, destino, longitud y estado en memoria y SQLite. Se comprueba antes y después de consultar el documento exacto en Telegram. En caso de interrupción se conserva el registro y el reinicio no lo debe programar. No se retira al limpiar terminados. El controlador incluye casos de recuperación del registro, discrepancias e interrupción. Falta ejecutarlos en B.

La firma de publicación se entrega al anfitrión solo después de persistir el recibo. La segunda fase requiere una oferta vigente previa y una nueva ventana superpuesta con la publicación firmada por A. Se bloquea la vuelta a la fase de envío. B solo puede entregar una firma de recuperación tras medir los bytes y comprobar el resumen. La revocación local cierra la sesión. El par remoto deja de poder renovar y una ventana ya firmada puede durar hasta 60 segundos. archive_pin permite retener el compromiso previo de la sesión sin la clave privada. Falta almacenamiento de confianza independiente para verificarlo tras un reinicio. Ningún recibo histórico habilita un segundo intento.

## Cotejo de los anfitriones y destinos

La titular autorizó «04 - Servidores» para mensajes técnicos cifrados y «05 - Películas» para los videos, condicionados a la misma cuenta y privacidad en los dos equipos. No publicar nombres, rutas, credenciales ni videos en 04. No cambiar los participantes ni crear invitaciones. La comprobación nueva incluye los dos canales en la firma de cada oferta. El nombre de la máquina solo sirve para descartar coincidencias, no acredita identidad física. Los identificadores de canal y cuenta permanecen dentro del proceso. La imagen x64 debe ser la misma y estar revisada localmente en ambos equipos.

Este modo no existe en a0432fb. Tras compilar y revisar este cambio, solo para la comprobación de identidad, arrancar una única instancia del ejecutable revisado con --td-pair-sender en A o --td-pair-reader en B. Una vez conectada la aplicación, desde una consola local real ejecutar en cada equipo el cliente revisado.

| A | B |
|---|---|
| python -I -B -S host_pair.py A | python -I -B -S host_pair.py B |

Intercambiar las fichas y ofertas públicas en privado. Introducir en cada consola la huella vista en la otra laptop o confirmada por una persona conocida mediante una llamada independiente. Intercambiar las pruebas de posesión efímeras. Cancelar con Ctrl+C ante una discrepancia. La confirmación humana de ambos resultados se registra aparte, sin copiar las fichas. Las ofertas vencen a los 180 segundos y el diálogo completo a los 300 segundos. Una tubería local para un intento, sin servicio ni puerto. Este modo destruye las claves, no escribe en los canales ni crea permisos.

El emisor interno ahora requiere que el par nativo verificado coincida con la revisión independiente y con la misma sesión de Telegram al emitir la autorización. El diálogo de consulta no es el proveedor productivo de la autorización de agente. Falta la validación real de ambos binarios y la sesión operativa aprobada. La prueba de Python en dos procesos usó transporte y firmas ficticios. Se cubrieron 17 rechazos y 2 consolas redirigidas. No se acreditaron la firma nativa, el par físico ni una recuperación.

## Coordinación cifrada del primer video ordinario

El punto interno run_reviewed en v01_control.rs consume el consentimiento revisado y el par nativo de la misma sesión. Vuelve a calcular el desafío de las dos ofertas ECDH, deriva una subclave separada con HKDF y coteja su compromiso antes de emitir la concesión. No se utiliza una contraseña, sesión de Telegram ni dato público como clave. No exportar el secreto compartido, la clave de la aplicación ni la clave de firma. El código de consulta destruye su sesión. Sigue siendo imprescindible un iniciador confiable que mantenga la confirmación de la persona y el acuerdo efímero dentro de la misma sesión local, identifique al agente autorizado y entregue a ambos lados el mismo plan revisado. El comando de consulta y el MCP actual no pueden hacerlo.

El enlace reserva un archivo exclusivo antes del primer efecto, después de comprobar cuenta, privacidad, ocupación de la cola y ausencia de intentos. Las ventanas y firmas van en sobres XChaCha20-Poly1305 de longitud fija con etiqueta de plan, rol y ronda. Solo se intercambian datos de coordinación en 04. No se aceptan textos, nombres, rutas, archivos ni comandos arbitrarios. Se consultan los ocho mensajes más recientes para ubicar la respuesta de la ronda. Ese límite no verifica el historial del canal. Un duplicado visible, la falta de respuesta o cualquier efecto incierto exige conciliación. No se reenvía el mensaje ni se reabre el diario.

A solo empieza la operación tras la respuesta firmada de B. Las renovaciones mantienen la misma operación en curso. B no abre la descarga sin la firma de publicación exacta de A. El éxito del lector se distingue de la confirmación de A, que exige conciliación remota y consumo durable de la firma del lector. Hasta 90 rondas, 30 minutos como máximo y ventanas de hasta 60 segundos. El vencimiento detiene la operación y conserva el diario, incluso cuando no se alcanzó a escribir el recibo. Esta versión no gestiona el retiro del original ni carga multipartes por el enlace.

El filtro de pruebas nativas v01_control:: cubre el cifrado y la autenticación de mensajes entre dos procesos aislados con material ficticio, incluido el rechazo al variar operación, clave, rol, índice o contenido. La memoria de índices pertenece a la sesión. El cifrado por sí solo no impide volver a leer un sobre válido en su posición original. El recorrido no simula una restauración real ni prueba la conexión con Telegram. Tanto este filtro como v01_queue:: quedan pendientes de ejecución en B tras terminar el trabajo previo.

En la revisión posterior a 8c18d0e se añadió una segunda comprobación de audiencia de ambos canales tras recibir y autenticar la respuesta y antes de aceptarla. Las esperas se acotan por el plazo menor del proceso, la oferta y la concesión, dejando tres segundos de margen. El intervalo de renovación se acorta en función del tiempo consumido por la ronda. Si el margen no alcanza se detiene y se conserva la reserva. Pendiente de validación temporal nativa con cambios de audiencia y retrasos durante la consulta.
