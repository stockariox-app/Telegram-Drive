# Autorización local de V01 · candidato de revisión

La distribución solicitada en B conserva a0432fb. Este delta se revisa aparte. No se añade ningún permiso al MCP de lectura ni se ejecuta el emisor al iniciar la aplicación.

## Alcance de la implementación

- El módulo interno v01_issuer recibe los datos revisados del anfitrión. Confirma la huella del ejecutable, identidad del proceso, cuenta, canal, audiencia, volumen, margen, cuota semanal de 1024 GiB y compromiso de la operación. Requiere claves Ed25519 distintas y una clave efímera local que no se exporta. Descarta ventanas antiguas y aperturas tras vencimiento. La versión de pruebas y la de depuración rechazan la emisión.
- Session::issue registra una sola instancia de confianza para el proceso. offer y accept solo tratan ventanas de aprobación de hasta 60 segundos. Ambas firmas deben referirse al mismo plan, que expira como máximo a los 30 minutos. La aceptación del lector queda vinculada además a la firma de publicación del emisor, mensaje y documento. El presupuesto propio incluye las reservas ya efectuadas. La cancelación retira la clave y cierra la sesión.
- execute consume la oportunidad incluso si falla. Conserva la misma autorización en memoria para reconcile. La intención duradera sigue bloqueando reenvíos inciertos después de reiniciar. El lector valida el resultado Saved, la procedencia y el digest medido. No existe retirada de originales.
- Se contrasta la cola en memoria con SQLite. Los casos sin comprobante de publicación no son aptos. Una respuesta incompleta del historial del canal bloquea V01. Solo pueden admitirse los eventos iniciales de creación y desactivación del temporizador, con autor explícito y canal exactos. No se borra historial.
- En esta rama td_live_search filtra por clase de extensión. td_live_metadata revalida una referencia de la sesión sin leer el contenido. td_organize_preview propone categorías y posibles secciones. No modifica archivos ni ofrece acceso por ruta. El registro fijado en A permanece en la versión de cinco herramientas.

## Condiciones pendientes

No está conectado el anfitrión externo que verifica ambos equipos, fija los dos extremos y entrega Reviewed. La prueba manual de cuenta y canal no vincula por sí sola las claves Ed25519 ni verifica la identidad de cada agente. Se requiere relevo privado autenticado para las firmas, ventanas y recibo, sin compartir claves ni usar los datos de prueba como autoridad. Ninguna solicitud MCP puede crear ese estado. El canal de ensayo no es un destino de videos ni fue habilitado para transportar datos operativos reales.

En el laboratorio de B, después de los trabajos actuales y de revisión de la rama, se requiere compilar y ejecutar la prueba nativa de cola con el filtro v01_queue:: y los mismos locks. Probar adicionalmente dos firmas válidas, huella ajena, revocación, corte de renovación, publicación distinta, carreras y cierre después de publicar en un escenario aislado antes de habilitar datos reales. No se ha probado el emisor en producción. No se incluyen acceso real multipartes, autorización de retiro, permiso de borrado o despliegue.

Las pruebas de consola del catálogo en A cubrieron ocho herramientas de emisor y siete de lector con 22 y 23 rechazos respectivamente. Las fichas positivas y la obsolescencia se comprobaron con metadatos inventados. La consulta real de la sección 05 desde A devolvió cero entradas en el montaje. Esto no acredita historial remoto vacío.
