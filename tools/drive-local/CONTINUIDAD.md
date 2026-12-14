# Continuidad en Windows · Telegram Drive 4.6.0

Revisión de ingeniería del 14 de diciembre de 2026 sobre [6f6d2d0](https://github.com/stockariox-app/Telegram-Drive/commit/6f6d2d0e443ce0677a942516839a7b1678c457e0). Esta rama aporta dos consultas locales de lectura. No instala el inicio de sesión, conecta clientes, inicia Telegram ni habilita transferencias. El anfitrión V01 sigue separado.

## Decisiones de diseño

Referencia estudiada [Xerife TeleDisco 5d97a34](https://github.com/XerifeTech-code/xerife-teledisco/tree/5d97a342b9ca3a53d279598e8ca21e336e0a74d3). Implementación propia, sin incorporar código, binarios ni sesiones de terceros. Consultar su [licencia](https://github.com/XerifeTech-code/xerife-teledisco/blob/5d97a342b9ca3a53d279598e8ca21e336e0a74d3/LICENCA.txt) antes de cualquier cambio de alcance.

| Referencia | Aplicación en nuestro proyecto | Estado |
|---|---|---|
| main.js y src/engine.js recuperan la sesión al entrar en Windows | Un inicio por perfil y espera acotada. Ante sesión revocada pedir autenticación local. Nunca iniciar otra copia ante un envío incierto. | Propuesta. Se implementa diagnóstico bajo demanda. |
| src/sync.js organiza referencias y concilia índices | Conservar el motor de tres estados de [Folder Sync](../../SYNC_GUIDE.md). Separar carpetas de trabajo de archivos históricos. Las bajas locales de un archivo histórico nunca deben propagarse al respaldo. | Motor existente. Probar con carpetas y canal exclusivos de ensayo, propagación de borrados y equivalencia por tamaño desactivadas. |
| src/mount.js permite limitar caché o prescindir de ella | Medir antes de cada archivo. Evitar otra caché completa en C. Mantener T para consulta y usar el motor nativo para objetos grandes. | Estimación local. Sin instalar rclone ni WinFsp. |

## Consultas para un cliente local autorizado

Para probar en un proceso privado sin sustituir registros existentes, usar como transporte stdio Python con argumentos `-I -B -S continuity.py` desde esta carpeta, en una copia íntegra y revisada de la rama. El perfil local controla quién puede abrir el proceso. No autentica agentes ni expone un servicio remoto. Cerrar el proceso revoca la consulta de esa sesión. No aceptar parámetros de rutas, destinos, permisos ni nombres de cliente.

- `td_startup_status` admite `{}`. Devuelve tiempo de actividad de Windows, presencia de la letra T, estado consultable de WebClient y bytes disponibles en C. T puede pertenecer a otra asignación. WebClient detenido puede responder a inicio bajo demanda. Una advertencia requiere revisión. Incluso con cero advertencias siguen falsos startup_verified y mount_verified.
- `td_folder_plan` admite por ejemplo `{"sizes":[2000000000,2000000001,10737418240]}`. Mantiene orden y tamaños repetidos. Cuenta 1, 2 y 6 partes de datos estándar respectivamente. Las dos últimas entradas exceden el límite de [sincronización](../../app/src-tauri/src/sync_engine/executor.rs). Separarlas para [TDMP1](../../Docs/TDMP1_FORMAT.md). Para cada archivo reutiliza el modelo de [EVA-STORAGE](EVA-STORAGE.md) de 10 GiB más dos tamaños al emitir o uno al restaurar. Consultar en cada equipo y usar solo el déficit de su rol. No sumar márgenes ni presumir espacio ya liberado. Repetir con espacio vigente antes de cada operación. Validar aparte cuota, caché, manifiestos y cifrado.

## Prueba de aceptación pendiente en A y B

1. Conservar la configuración actual. En una ventana de reinicio autorizada, registrar versión, perfil, modo de lectura de B, pendientes y espacio antes de salir. Al volver a iniciar sesión comprobar sin intervención si se abre una única instancia de la versión verificada. Confirmar arranque con evidencia del sistema, incluso ante inicio rápido. No deducirlo del tiempo activo.
2. Consultar el estado al entrar y, si la red tarda, a los 15, 30 y 60 segundos. Confirmar en el anfitrión local el propietario del puerto, bucle local exclusivo, asignación exacta de T y lectura de un testigo de ensayo. Con letra ocupada, sesión caducada o equipo sin conexión conservar la cola y detener toda escritura. B debe seguir en solo lectura. No imprimir enlaces ni sesiones.
3. Con cada cliente realmente conectado, comprobar listado, ambas consultas y denegación de inventario y escritura desde este proceso. Cerrar una sesión y comprobar que las demás permanecen independientes. El registro de un cliente no prueba el de otro.
4. Para validar Folder Sync usar solo un entorno sintético autorizado. Probar edición simultánea, red ausente, reanudación y exclusión explícita al superar el límite. Una copia de archivo histórico debe quedar fuera de cualquier mapa que pueda volver a descargarla o propagar su eliminación.
5. Mantener un único emisor y conciliar operaciones pendientes antes de reintentar. Para cada clase, exigir recuperación desde B del objeto exacto sin caché compartida, resultado Saved nuevo, bytes y SHA-256 por lectura independiente y recibo autenticado vinculado a la operación. En multipartes verificar también orden e integridad por parte y total. Una prueba ordinaria no habilita multipartes. Conservar originales hasta la verificación individual y autorización aplicable. Medir espacio neto tras cada retiro autorizado.

## Regresión

Desde esta carpeta ejecutar `python -I -B -S continuity_e2e.py`. Cinco recorridos MCP con procesos reales y señales de Windows simuladas cubren T presente o ausente, fallo de observación, servicio detenido o desconocido, reserva insuficiente, frontera de tamaño, repetidos y rechazo de solicitudes ajenas al contrato. Revisar también scope_stdio_e2e.py, videos_stdio_e2e.py y td_plan_e2e.py. Ninguno acredita Windows, Telegram o un reinicio real.
