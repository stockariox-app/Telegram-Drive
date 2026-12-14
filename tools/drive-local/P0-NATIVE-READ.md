# P0 · Lectura del motor por EVA y Jade

Base c08c064. Sin instalación. Este candidato no modifica el registro td-eva-storage, el simulador anterior ni la aplicación. No hay proveedor nativo accesible desde el registro actual. No se ha comprobado la audiencia real.

## Contrato

- [native_read.py](native_read.py) reutiliza el transporte stdio. El anfitrión inyecta Engine y una autorización local de hasta 60 s. td_native_scope acepta únicamente un objeto vacío. Ningún argumento selecciona cuenta, rol, canal, ejecutable, credencial o ruta. El rol indica el equipo previsto y no concede escritura.
- El proveedor de confianza coteja la política local preaprobada. La solicitud incluye un desafío nuevo de 32 bytes por consulta, rol, generación y referencia aleatoria de política. No enviar identificadores reales al MCP. Una respuesta antigua, incompleta, tardía o inconsistente revoca la autorización. El límite de cinco segundos descarta resultados tardíos. El anfitrión debe cancelar una llamada bloqueada. El desafío evita repetición, por sí solo no autentica al proveedor.
- Solo se devuelve coincidencia conjunta, rol y límites. production_verified permanece falso. Fallos opacos sin textos del proveedor. No hay recibos de restauración. El arranque directo termina con código 2.
- [native_scope_candidate.rs](native_scope_candidate.rs) es una propuesta de módulo interno sin enlazar, sin compilación local disponible. Usa TelegramState.client y AccountGuard.validate_client de workspace/account.rs para cotejar el propietario vivo mediante get_me. No consulta TelegramState.session ni exporta el cliente. Falta implementar Policy y el adaptador de Match a Evidence. No aceptar afirmaciones suministradas por el cliente MCP.

## Integración pendiente

1. En cada PC revisar y compilar en el motor el módulo anterior. Vincular localmente cada agente y rol a política revocable, propietario, canal y conjunto exacto de participantes aprobados. Revocar al desconectar, cambiar generación o expirar. No inferir identidad del nombre del agente.
2. Implementar Policy bajo control nativo. Resolver el canal fijado por identidad estable. commands/fs/listing.rs usa GetFullChannel para reconocer carpetas. Esa marca no acredita privacidad. Comprobar identidad, ausencia de exposición pública y enlaces de acceso no autorizados, privilegios y audiencia completa, incluidos bots y administradores. Rechazar visibilidad parcial, paginación incompleta, discrepancias de recuento o cambios durante la consulta. Si la API no permite demostrarlo, bloquear.
3. Agregar transporte local autenticado entre proceso nativo y anfitrión MCP con canal privado del sistema restringido al usuario, autorización por cliente, versión y proceso verificados, límites de trama y cancelación. Sin REST, puertos ni acceso a secretos de Telegram. El anfitrión traduce solo un Match válido y comprueba revocación al entregar. Probar suplantación, desconexión y revocación en Windows antes de registrar.
4. A requiere acceso local de EVA y Jade a un perfil autorizado y verificación de herramientas desde cada sesión. B necesita acceso local separado, cliente conectado con sesión independiente y política reader. Registrar la versión revisada en B solo con autorización. Cotejar la misma política y destino en ambos motores mediante atestaciones autenticadas antes de plantear copia. No hay acceso a B desde este ensayo.

## Bloqueo futuro ante resultado incierto

En A, único emisor, clave durable única por cuenta, canal, identidad y versión de archivo, digest y modo. Ni agente ni intento generan otra clave. Reservar presupuesto e intención en transacción antes del primer envío. Compartir diario entre CLI y MCP. Una intención sin cierre al reiniciar pasa a incierta. Bloquear también cambios de modo o versión sobre una fuente con intento abierto. Conservar por parte índice, tamaño, hash y referencia confirmada, además del manifiesto. Ante pérdida de respuesta consultar cola nativa, diario TDMP1 y objeto remoto. Si hay coincidencia inequívoca, conciliar. Ausencia de evidencia o conflicto mantiene el bloqueo sin reenvío automático. Requerir prueba de ausencia de efecto y nueva autorización para otro intento. B verifica descarga independiente, partes, tamaño y SHA-256 en recibo ligado a operación y desafío. Ningún estado permite borrar.

## Evidencia aislada

En Windows, python -I -B native_read_test.py -v pasó siete pruebas con proveedor ficticio. Roles, privacidad y audiencia estrictas, cambio de política o generación, repetición, revocación durante consulta, plazos y proceso stdio con redacción y rechazo de escrituras. Sin ejecución Rust, acceso a datos privados, red, limpieza ni transferencia.
