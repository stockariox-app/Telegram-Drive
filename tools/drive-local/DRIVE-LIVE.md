# Telegram Drive 4.6.0 · Habilitación local en Windows

## Operación actual

En A quedó registrado un servidor adicional de consulta por stdio, td-drive-live. El registro conserva td-eva-storage. El comando real registrado respondió a initialize y a la consulta de la carpeta 05. El MCP iniciará en los clientes que carguen ese perfil de Codex. Un agente remoto no adquiere por ello acceso al equipo. El emisor es el único equipo que puede consultar el lote de Descargas. No hay opciones de escritura remota en este registro.

| Herramienta | Argumentos | Alcance |
|---|---|---|
| td_live_folders | {} | Presencia de las 13 carpetas conocidas en el montaje |
| td_live_files | {"folder":"05"} | Referencia opaca por sesión, tamaño y clase por extensión |
| td_live_search | {"folder":"05","category":"video"} | Filtro por clase de extensión |
| td_live_metadata | ref de la misma sesión | Revalidación de ficha sin leer contenido |
| td_organize_preview | {"folder":"05"} | Vista previa de organización sin cambios |
| td_live_analysis | {"folder":"05"} | Agrupación y coincidencias de tamaño para revisión |
| td_live_videos | {} | Solo A. Metadatos de la lista privada y alternativas de espacio |
| td_live_scope | {} | Estado de la interfaz nativa optativa. Devuelve verified_build_required si falta la huella de distribución revisada |

La vista montada puede omitir TDMP1, cifrados e historial. No usarla para demostrar ausencia de intentos, identificar audiencia o autorizar retiros. Hasta 1000 elementos por directorio, primer nivel, sin nombres, rutas, contenido ni consultas de shell. Las referencias expiran con el proceso.

Registro independiente y optativo desde este directorio en Windows para un perfil aprobado. En A ya existe. En B verificar primero compatibilidad de Python aislado y Codex CLI. Elegir un solo rol por equipo. El script usa un conjunto fijo de nueve archivos del árbol ba1600a, revisado para lectura. Se detiene ante conflicto. La opción -UpgradeReadOnly solo acepta la entrada anterior exacta de 6caea421 sin huella de distribución y con el mismo rol, ejecutable y argumentos. El registro no habilita la aplicación nativa. Para revocar, cerrar clientes de ese perfil y ejecutar `codex mcp remove td-drive-live`.

```powershell
.\Register-DriveLive.ps1 -Role reader
```

## Aceptación Windows en B

No compilar en A. No interrumpir una compilación existente ni repetir un resultado del mismo código. B usa Rust y MSVC aislados, C local, Cargo.lock fijado y sin instalación global nueva. Desde la raíz, para cada cambio pertinente y un proceso a la vez, ejecutar las regresiones dedicadas.

```powershell
cargo test --locked --offline --manifest-path app/src-tauri/Cargo.toml --features native-e2e --test native_e2e v01_history::archived_receipt_is_exact_and_read_only_across_restarts -- --exact --test-threads=1
cargo test --locked --offline --manifest-path app/src-tauri/Cargo.toml --features native-e2e --test native_e2e v01_quota:: -- --test-threads=1
```

El controlador native-e2e se limita a datos sintéticos. La compilación de distribución se hace aparte con el frontend del mismo commit compilado desde el lock y mediante Tauri en release, sin native-e2e. Excluir el controlador, binarios debug y distribuciones conectadas a devUrl. Examinar procedencia, SHA-256 del ejecutable final, versión, configuración y dependencias locales, y comprobar una reversión en entorno aislado antes de instalar. Conservar el ejecutable anterior y verificar la cuota guardada antes y después. No copiar sesiones entre equipos ni reemplazar el perfil. Un resultado de Cargo de pruebas por sí solo no autoriza reemplazo.

## Consulta de cuenta y audiencia

El candidato se activa solo al primer arranque del binario revisado con un único argumento `--td-mcp-read-sender` o `--td-mcp-read-reader`. No lanzar una segunda instancia. Se limita a una tubería local de Windows por proceso, máximo 8 consultas en 15 minutos, sin TCP, REST, tarea programada ni cambio del montaje. Rechaza clientes remotos, exige el mismo inicio de sesión de Windows y diferencia los roles en el protocolo. Eso no autentica a Jade o EVA como agentes distintos. La respuesta solo permite descubrir el destino. No crea una concesión para envío.

El archivo local reviewed-image.sha256 del cliente debe contener únicamente la huella hexadecimal minúscula verificada por el responsable del build. Se provisiona fuera de Git tras verificar la distribución. Nunca aprender el valor del proceso a comprobar. La consulta de MCP descarta el compromiso privado y siempre mantiene hosts_matched en falso.

Una vez habilitados ambos binarios, usar en consolas locales `python -I -B -S pair_scope.py A` y `python -I -B -S pair_scope.py B` desde el paquete de cotejo revisado, con su propia copia verificada de la huella. Seguir [el cotejo presencial](PAIR-TRIAL.md) con esos dos comandos en lugar de pair_trial. Las dos respuestas se ligan al mismo desafío derivado de ECDH, cuenta y canal con audiencia privada. Pueden coincidir aunque haya cola o historial, que deben evaluarse por separado. No guardar desafíos, credenciales, compromisos ni códigos. La confirmación humana se registra aparte. La prueba expira y no da permisos de escritura.

## Límites antes de V01

El emisor debe validar la identidad NTFS y el SHA-256 congelados, canal final autorizado y cola e historial conciliados, cuota y espacio suficiente. El receptor necesita sesión propia, caché independiente, destino nuevo y verificación por mensaje y documento exactos. Falta enlazar las firmas y la renovación revocable de ambos anfitriones a Trust y Approval con una política de uso único. El canal de pruebas no sustituye el destino de los videos. No activar envíos con una identidad, un canal o una respuesta de laboratorio. La cuota anticipada cubre solo V01 ordinario y no amplía el presupuesto inicial de pruebas.

El primer video multipartes requiere el motor TDMP1 nativo. WebDAV omite manifiestos y no admite cargas por encima de 2.000.000.000 bytes. No se instalará Xerife sobre T. El manifiesto, cada parte y el SHA-256 del archivo restaurado en B deben coincidir antes de considerar una copia verificable. El inventario no autoriza borrados. No se retira un original por un indicador Completed, una miniatura ni una coincidencia de tamaño.

## Verificación de distribución

El verificador independiente funciona en modo aislado de Python en Windows. Con --baseline comprueba el ejecutable 4.6.0 conocido y lee exclusivamente los contadores agregados del gestor semanal. En A coincidieron la versión x64 y la huella original. La cuota persistida era 1.099.511.627.776 B con 1.190.293.885 B de subida y 1.672.279.397 B de descarga. No son los saldos de prueba. Verificar que no retrocedan los contadores dentro del mismo período.

Con --candidate y el SHA-256 esperado de una distribución ya revisada, comprueba el candidato local td-drive-release/app.exe bajo el perfil, el original, producto, versión y arquitectura sin ejecutar ni instalar. La coincidencia criptográfica por sí sola no da procedencia al hash recibido. Requiere que B y el revisor acrediten independientemente el artefacto. Tras una actualización verificada, --pin-installed con esa misma huella exige la copia anterior en td-drive-release/previous/app.exe, el nuevo binario instalado, el candidato, el paquete de consulta y la cuota de 1024 GiB. Solo crea las huellas de confianza locales si no había otra distinta. No hay renovación automática, cambio de sesión ni despliegue por MCP.

## Primer resultado de B

En B, para 6caea421, pasó un recorrido de historial sintético con reinicio del controlador y lectura idempotente. El ejecutable de desarrollo se compiló sin native-e2e pero sin frontend integrado. SHA-256 del ejecutable de desarrollo 550ee573be970897c6b7abd37c7c79c4631ceeeb954f52ff1a28b8fe4a1c6f6a. Exclusión expresa en el verificador de publicación probada en A. Se añadió una guarda previa a la creación de la tubería en modo debug o native-e2e para la siguiente revisión. Ninguna de las dos comprobaciones sustituye la procedencia y la revisión independientes de una versión de distribución.

## Antes y después de una actualización verificada

release_readiness.py es de solo lectura. En ambos equipos se requiere verificar independientemente el artefacto, disponer de la copia de reversión original y comprobar que la aplicación se cerró normalmente. No acabar el proceso por fuerza ni lanzar una segunda instancia. El control --before SHA256 con Python aislado requiere el binario original conocido, versión candidata, paquete de lectura y ausencia de huellas conflictivas. Conservar localmente la semana y ambos contadores de la respuesta. Tras la actualización verificada y la fijación de ambas huellas, --after SHA256 YYYY-MM-DD SUBIDA_B DESCARGA_B exige una sola instancia del candidato, la misma semana y contadores que no hayan retrocedido. Si cambia la semana o la línea base, se requiere revisión. El control por sí solo no instala, no detiene procesos ni valida la procedencia. Comprobar después por separado el montaje T, el catálogo y el acceso directo existente.
