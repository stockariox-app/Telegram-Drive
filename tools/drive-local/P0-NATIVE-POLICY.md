# P0 · Consulta interna del motor 4.6.0

14 de diciembre de 2026. Continuación de 532137e. El módulo nuevo sustituye como referencia al boceto native_scope_candidate.rs. No se compila el boceto.

## Estado verificable

- [lib.rs](../../app/src-tauri/src/lib.rs) declara el módulo [native_scope](../../app/src-tauri/src/native_scope.rs). La implementación de TelegramState.inspect_native_scope llama a la política concreta. Está incorporada al árbol de módulos en fuente. No hay enlace de binario comprobado, comando Tauri registrado ni llamada desde el MCP activo.
- [native_adapter.py](native_adapter.py) ofrece NativeAdapter compatible con Scope y decodifica la estructura serializable de Rust. Solo un anfitrión de confianza puede inyectarlo. El host que transporta la solicitud entre procesos y administra autorizaciones sigue pendiente. El contenido del marco interno nunca debe entrar por tools/call ni salir como respuesta pública.
- 25.179.557.888 B libres en C al revisar. Primer requisito para la comprobación del build en esta laptop: disponer de toolchain Rust para Windows con Cargo y rustc 1.93 o posterior según [Cargo.toml](../../app/src-tauri/Cargo.toml). Get-Command no encontró cargo, rustc ni rustup y faltan los ejecutables en la ubicación estándar. Sin instalación ni intento de descarga de dependencias. No se puede certificar el resto de requisitos antes del build. Primer control en una copia completa con dependencias previamente autorizadas y disponibles en caché, desde la raíz

        cargo check --locked --offline --lib --manifest-path app/src-tauri/Cargo.toml

- Verificación estática de los cuatro nombres TL contra [el esquema fijado](https://github.com/Lonami/grammers/blob/d07f96f6bee22a3a850a1f3067834686a08b396c/grammers-tl-types/tl/api.tl). Se revisaron las reglas del generador de variantes. Sin comprobación de tipos Rust. Desde tools/drive-local pasaron python -I -B native_adapter_test.py (dos pruebas de decodificación) y python -I -B native_read_test.py (siete regresiones aisladas del contrato anterior). Ninguna prueba consultó Telegram.

## Decisión y límites

El anfitrión debe fijar de antemano propietario, canal, generación de autorización, rol y referencia local de política. Ningún destino por nombre o por defecto. Una autorización por consulta, máximo 60 segundos y ventana de lectura de cuatro segundos. Revocable. El cliente se toma del estado del motor. Solo se admite el canal ya conocido en su caché y se relee la identidad remota. AccountGuard valida sesión y propietario mediante get_me. El identificador y access_hash se usan exclusivamente dentro del motor.

La única audiencia aceptada en esta revisión es el propietario creador en un canal privado de difusión, sin bots, enlaces activos, nombre público, discusión vinculada o caducidad. Se exige visibilidad de miembros y conteos exactos. Una página de dos plazas debe contener exactamente un participante, el creador, y el usuario correspondiente. Se cotejan invitaciones de administradores y del propietario. Una invitación predeterminada también bloquea. No revocar enlaces ni cambiar ajustes para obtener un resultado positivo. Se consulta de nuevo el canal y se compara pts. Es una observación puntual, sin garantía de atomicidad. Ausencia de permiso, datos parciales, caché fría, timeout o discrepancia impiden emitir evidencia. No hay reintentos. La política es deliberadamente más restrictiva que una carpeta privada compartida.

## Próxima prueba A/B

1. Tras revisión y build, conectar un anfitrión local autenticado por equipo con autorización revocable independiente por agente. Vincular la misma política de destino a las aprobaciones locales verificadas, sin copiar sesiones. Rechazar un rol cambiado, una autorización revocada y un desafío repetido. La serialización debe rechazar claves duplicadas antes de decodificar.
2. Antes de usar cuenta real, aprobar el ensayo. A y B consultan en modo emisor y lector con desafíos independientes. Confrontar atestaciones autenticadas de la misma política y destino fijado por ambas partes, sin publicar identificadores. Verificar que una consulta fallida no produce acción y que el registro actual sigue separado. El resultado del adaptador continúa con production_verified falso.
3. En una fase distinta y autorizada, comprobar una única operación con un objeto sintético pequeño y destino de ensayo previamente validado. Registrar presupuesto e intención una vez. Ante efecto incierto, bloquear y conciliar sin reenviar. B recupera desde el mensaje exacto en almacenamiento independiente y compara tamaño y SHA-256 con recibo ligado a la operación. No inferir soporte multipartes de esta prueba. Sin eliminación ni uso de V01. Esta rama no implementa escritura.
