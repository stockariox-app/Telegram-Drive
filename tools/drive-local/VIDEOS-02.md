# VIDEOS-02 · Adaptador local de simulación

14 de diciembre de 2026. Rama separada basada en 1836917. [Contrato de entrada sin cambios](VIDEOS-01.schema.json) y [criterios anteriores](VIDEOS-01.md). No se instala, registra ni concede acceso a EVA. Este ensayo no invoca la aplicación ni prueba recuperación de archivos.

## Uso aislado

Python 3.10 o posterior, sin dependencias externas. Desde el directorio de herramientas y con un cliente MCP stdio:

- `python -I -B videos_stdio.py` inicia sin capacidad. El listado está vacío y las llamadas quedan denegadas.
- `python -I -B videos_stdio.py --fixture` permite únicamente la simulación inventada. Este indicador no autentica a nadie ni habilita datos reales. El proceso no contempla un modo operativo.
- `python -I -B videos_stdio_e2e.py` reproduce los ensayos en subprocesos con mensajes JSON-RPC delimitados por salto de línea.

La única lectura de datos del adaptador es el esquema estático adjunto. Los cinco tamaños de 37 a 1024 bytes son valores inventados sin archivos asociados. Los identificadores coinciden con los permitidos por el contrato y no resuelven entradas del inventario privado. El espacio simulado es 10 GiB más 512 bytes. No se consultan unidades, directorios de usuario ni espacio real. No hay cliente de red, shell, Tauri, WebDAV, sesión de Telegram, archivos de entrada, rutas de usuario ni credenciales.

## Comportamiento del prototipo

Tras initialize y notifications/initialized, tools/list ofrece solo td_video_status y td_video_plan en el ensayo activo. tools/call recibe name y arguments. El nombre debe coincidir con operation. El lote permanece en VIDEOS-01 porque es la versión del conjunto, no la del adaptador.

Ejemplo de argumentos ficticios para td_video_plan:

```json
{"version":1,"request_id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","operation":"td_video_plan","batch":"VIDEOS-01","scope":"local-bound","dry_run":true,"item":"V01"}
```

El resultado siempre señala fixture y dry_run verdaderos, can_execute y cleanup_authorized falsos y bytes_transferred igual a cero. El estado cuenta registros ficticios e informa la edad del corte simulado al preparar la respuesta. El plan calcula la reserva más dos veces el tamaño. Incluso con margen positivo continúa bloqueado. No existen operaciones de publicación, descarga, cambio o limpieza.

La concesión ficticia caduca a los 60 segundos de reloj monotónico. El enlace simulado incluye usuario, cliente, cuenta, carpeta, lote y revisión, además del proceso actual. Se comprueba antes de consultar el historial, incluso al repetir una petición. Si cambia o caduca, la sesión queda revocada. No se aceptan cambios de identidad por RPC. El diario en memoria se limita a un único bucle serial, 128 identificadores por sesión y líneas de hasta 8192 bytes. Una referencia repetida devuelve su instantánea y un identificador reutilizado para otra operación o archivo se rechaza. El cierre descarta la memoria. No se genera ningún recibo de respaldo. No se implementaron autenticación real, concesiones del sistema operativo, almacenamiento durable, coordinación entre procesos ni revocación externa.

## Evidencia de ensayo

Windows, Python 3.13, pruebas de proceso a proceso sobre stdio. El esquema de entrada coincide con el objeto Git de la revisión de origen. Salida 0.

- Se confirmó que el inicio normal no publica herramientas. Se rechazaron vencimiento, revocación y siete cambios de vínculo, incluidos cuenta y lote.
- Dos escenarios adicionales rechazaron la repetición de un plan válido después de vencer la sesión o cambiar de cuenta. Se simularon esos cambios en el proceso de prueba, sin credenciales ni espera real.
- Pasaron consulta, simulación, repetición idempotente y margen insuficiente. Se rechazaron 22 solicitudes inválidas, incluidas claves duplicadas, campos adicionales, operaciones incompatibles, lote ajeno, identificador reutilizado para otro elemento, ejecución real, carga, descarga, copia, movimiento, cambio de nombre y borrado.
- Los resultados corresponden a este contrato mínimo. No prueban integración con un cliente de producción, permisos reales ni restauración.

## Revisión privada sin nueva medición

No hay candidato acreditado de riesgo inferior al mínimo del lote. Entre 46 registros se habían clasificado ocho como riesgo medio y ninguno como bajo. El único de riesgo medio por debajo de 1 GiB ya pertenece al lote. Dos de los siete restantes están en el tramo superior a 1 GiB y hasta 2 GB y cinco necesitan multipartes. Los demás registros menores de 1 GiB tienen riesgo alto. La clasificación se apoya en metadatos y antigüedad, sin certeza de confidencialidad, procedencia o derechos. No sustituir el lote ni autorizar una copia por tamaño.

## Segundo cliente y capacidad

Opción técnica futura para estos documentos ordinarios: otra instalación de Telegram Drive 4.6.0 en un segundo equipo de confianza, autorizada localmente con sesión propia de la misma cuenta y acceso al canal privado. Debe descargar como archivo desde el mensaje exacto a un destino nuevo, con caché inicialmente vacía y disco físico propio, sin montar T ni acceder al origen o al almacenamiento del emisor. No copiar sesiones ni compartir secretos. Un segundo cliente en la misma unidad no resuelve el problema de capacidad.

Con los datos históricos, reservar en ese equipo al menos 3.232.601.992 bytes para cinco restauraciones conservadas. Si se presupone una copia temporal adicional del mayor archivo y 10 GiB de margen, planificar 14.947.000.693 bytes libres antes de empezar. Confirmar previamente el espacio y la política de caché reales. Si la aplicación usa más temporales, aumentar la reserva. La laptop emisora conserva originales y sigue sujeta al control de espacio de preparación. Copiar no libera espacio.

El inventario no acredita un segundo equipo disponible, su espacio, autorización ni caché independiente. Tampoco existe en el prototipo un emisor de recibos verificables. El segundo cliente deberá acreditar origen remoto, cuenta, canal, mensaje, versión, fecha, tamaño y SHA-256 recuperado frente al original. Hasta entonces no hay restauración independiente acreditada para el lote. No se solicitan secretos ni se inicia sesión. No se ejecutó ninguna operación con videos reales.
