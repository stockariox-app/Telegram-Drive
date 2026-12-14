# Gestión del respaldo desde las dos laptops

Revisión de Jade del 14 de diciembre de 2026 sobre [100f82f](https://github.com/stockariox-app/Telegram-Drive/commit/100f82fc8448d8464d35e29c34b368d6a63bf753). Control privado de AI Operations Center, tarea TD-LOCAL-PILOT-460, fila 676/27. La revisión no cambia las instalaciones.

## Qué puede comprobarse

Codex informó una sesión local de emisor en A y una de lector en B. En B se corrigió localmente el manejo de metadatos. La corrección compartida se basa en el comportamiento informado. Falta cotejarla con el parche privado. No sustituir el registro que funciona en B durante esa comparación.

| Cliente | Laptop A | Laptop B |
| --- | --- | --- |
| Codex local | Registro emisor informado | Lector probado con corrección local |
| Jade | Falta prueba de sesión | Falta prueba de sesión |
| EVA | Falta prueba de sesión | Falta prueba de sesión |

En cada una de las cuatro sesiones pendientes, comprobar desde el cliente efectivo el listado y una llamada a td_local_status. Verificar rol y versión, registrar fecha, resultado y capacidades. td_large_plan para 10 GiB debe estimar seis partes estándar. En B debe rechazarse td_video_inventory, incluso para una referencia válida. Comprobar que cerrar y revocar una sesión no cambia los demás perfiles. Mantener rutas, claves, identificadores y respuestas completas en privado. Un registro de Codex por sí solo no conecta otras sesiones.

## Dos correcciones para revisión

- El transporte de td-eva-local y td-native-read-p0 admite params._meta de tipo objeto en tools/list y tools/call. Lo descarta antes de procesar los argumentos. Rechaza metadatos inválidos y conserva la validación de los argumentos. El simulador de videos sigue separado.
- La consulta comprueba el vencimiento más próximo y la revocación después del primer control del proveedor, al recibir evidencia y tras el último control. Si el primer control agota el plazo o revoca la concesión, se esperan cero consultas. Si cambia durante una consulta, se descarta la respuesta. El anfitrión aún debe cancelar el trabajo en curso y comprobar vigencia al entregar. No se garantiza atomicidad entre procesos.

Reproducir desde tools/drive-local con `python -I -B scope_stdio_e2e.py`. Antes de la primera corrección se rechazaba la enumeración con metadatos. Tras corregirla, los dos roles aún consultaban después de caducidad, demora o revocación. La prueba usa procesos por stdio, reloj controlado, espacio ficticio, Windows simulado y proveedor sintético. No prueba Telegram, compilación de Rust ni identidad de un agente.

El [motor](../../app/src-tauri/src/native_scope.rs) limita la audiencia al propietario creador y rechaza invitaciones o miembros adicionales. Se requiere una sesión propia en cada equipo y el mismo destino privado comprobado. No modificar la audiencia para forzar un resultado. La generación de la concesión debe quedar vinculada a la sesión y al cliente por el anfitrión. La respuesta decodificada no autentica por sí sola al proceso. Falta compilar, conectar y comprobar la cancelación nativa, incluido el caso de revocación mientras se espera el bloqueo del cliente.

## Aceptación de la organización del respaldo

Estas son pruebas para el motor existente, sin habilitar acciones desde el lector actual. Conservar un ejecutor por objeto aunque ambos equipos y ambos agentes puedan solicitar el trabajo. Separar el rol del usuario que solicita, el del ejecutor y el de quien acredita la recuperación.

| Operación | Verificación antes de actuar | Resultado exigido |
| --- | --- | --- |
| Analizar espacio | Identificar volumen, equipo y hora. Separar espacio físico único, tamaño lógico y cuota. | Presentar candidatos y margen. No sumar copias ni computar ahorros por un movimiento remoto. |
| Organizar | Delimitar cuenta y carpetas aprobadas. Separar negocios y datos personales. Poner en revisión colisiones y duplicados sin huella comprobada. | Vista previa privada con origen, destino, impacto, reversión y elementos omitidos. Sin efecto al consultar. |
| Renombrar | Conservar versión y valor previo. Distinguir título del canal, texto del mensaje y alias cifrado local. | Releer el objeto exacto. Comprobar en el segundo equipo solo lo que sea remoto. No publicar un nombre protegido ni sobrescribir cambios concurrentes. |
| Mover entre carpetas | Validar ambas audiencias, origen y destino por identidad. Reservar la operación y verificar la copia antes de retirar la anterior. | Conservar asociación de mensaje antiguo y nuevo. Releer ambas ubicaciones desde la otra sesión. Si hay incertidumbre, conciliar antes de repetir. |
| Liberar C | Primero un ensayo sintético. Después V01 antes de los demás. Preservar el original y su identidad hasta comprobar recuperación independiente del mensaje exacto en el otro equipo. | Exigir misma cuenta, canal, mensaje, tamaño y SHA-256, recibo autenticado de un uso y origen sin cambios. Medir espacio antes y después de un retiro autorizado. |

El [movimiento nativo](../../app/src-tauri/src/commands/fs/mutations.rs#L484-L568) ordinario reenvía y puede retirar el mensaje de origen en la misma operación. No exponerlo directamente como una acción con pausa para revisar la copia. El [renombre](../../app/src-tauri/src/commands/fs/mutations.rs#L123-L196) protegido cambia un alias local. Una [carpeta](../../app/src-tauri/src/commands/fs/folders.rs#L296-L331) puede quedar renombrada remotamente aunque falle la actualización local. Conciliar sin repetir en esos casos.

Probar con datos ficticios dos solicitudes simultáneas desde A y B, pérdida de respuesta tras publicar, reinicio, cambio de política, destino ocupado y fallo de actualización local. CLI y MCP deben consultar el mismo diario durable bajo una autorización vigente para el alcance elegido. Mantener un único efecto remoto o estado incierto sin reenvío. Una reversión comprueba nuevamente identidad, permisos, versión y colisiones.
