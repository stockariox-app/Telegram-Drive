# TD460 · Verificación entre anfitriones y conciliación

Base 6f6d2d0. Revisión [02b7a416](https://github.com/stockariox-app/seguimientos-productividad/blob/02b7a41692bf19c22144092508563b437e2e2f71/docs/td-local-pilot-460/REVISION-59F185E.md) y [delta de Jade](https://github.com/stockariox-app/seguimientos-productividad/blob/8f99c7903e8f4a68cca3d12fed49161a70280a7e/docs/td-local-pilot-460/REVISION-6F6D2D0.md). El titular seleccionó el canal de ensayo en privado. El nombre no se utiliza como identificador, no modifica la carpeta final ni acredita su audiencia.

## Estado verificable en A

El [punto privado dispatch](../../app/src-tauri/src/v01_pair.rs) obtiene el estado de confianza del AppHandle. Sin registro previo rechaza incluso antes de abrir el origen. El [anfitrión](../../app/src-tauri/src/v01_host.rs) verifica concesión y firmas en cada control. El estado de confianza no está registrado por esta rama. No se han creado identidades, importado claves, iniciado la aplicación ni accedido a Telegram.

Las identidades de equipo, imagen de proceso, PID, agente y rol están separadas del propietario y del canal Telegram. El plan liga ambos extremos en orden, política, transporte privado fijado, generación, versión del origen, operación, identificador de publicación, plazo absoluto, desafío, tamaño y SHA-256. El lector exige además firma de A sobre el mensaje y documento exactos. Solo acepta firmas de las claves fijadas fuera del mensaje. No hay alta de claves por proximidad ni por el contenido recibido.

## Cotejo de los cinco puntos

1. Reserva y conciliación. El identificador no nulo queda guardado antes del efecto y viaja por with_upload_id y capture_proof. La prueba recibida se guarda antes del índice. Cargo conservador al completar el flujo antes de publicar, con la clave de contabilización del motor y sin segundo cargo al confirmar. Una interrupción a mitad del flujo requiere cotejo separado del tráfico. reconcile solo consulta el mensaje exacto tras verificar la observación privada. Si falta la respuesta original o el documento no coincide, mantener incierto. No repetir. El consumo del recibo de B exige también el comprobante firmado de A. No hay retirada.
2. Vigencia. Ambas firmas vencen como máximo a los 60 segundos dentro del mismo plan de hasta 30 minutos. El límite monotónico anterior impide reabrir una ventana vencida. Ante revocación se mantiene la intención. B registra Saved pendiente de verificación antes de la aceptación final. Un cierre entre el guardado y el asiento deja una intención incierta, nunca una autorización para reintentar.
3. Exclusión. El bloqueo común en proceso cubre la entrada de encolado y la carga local del motor antes de revisar el estado. No acredita exclusión de productores externos. Siguen obligatorios el descriptor NTFS, la versión y el digest del flujo.
4. Lector. Verificar canal efectivo del peer y del mensaje, documento, continuidad del flujo desde cero, tamaño total, SHA-256 leído, Saved nuevo, Completed persistido, cola vacía reconciliada y relectura independiente. Se conserva la identidad hasta persistir. La traza acredita bytes en el iterador de la aplicación. No prueba por sí sola la procedencia de red de un proveedor no confiable.
5. Relevo. La firma de B cubre operación, política, desafío, referencia y resultado completo medido. El consumo en A crea una ranura exclusiva. Los dominios del ensayo anterior no se aceptan como firmas productivas.

## Ensayos separados

- A ejecutó node --test tools/drive-local/v01_pair_test.mjs. Tres pruebas de formato con claves Ed25519 efímeras nuevas en memoria. Roles y publicación exacta, alteración de cada byte, caducidad y firmas conjuntas. No se repitió el ensayo anterior de 317 bytes. No se ejecutó Rust en A.
- B debe revisar y compilar el mismo SHA en aislamiento y ejecutar la prueba nativa completion_cannot_be_rebound. En un ensayo futuro entre las dos laptops se deben confirmar fuera del paquete las identidades permitidas de ambas aplicaciones y el transporte privado efectivo. Solo se admite material inventado. No reutilizar firmas ni claves de las pruebas locales.
- Para pasar a la prueba de cuenta real se necesita un emisor de atestaciones aprobado que identifique ambos procesos y los vincule al estado privado de cada aplicación. Falta acreditar esa disponibilidad. No basta conocer el nombre del canal. Mientras falte, cero lecturas reales e intercambios. Sin habilitación automática ni traslado de archivos.
