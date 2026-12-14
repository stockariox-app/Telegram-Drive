# EVA y Jade · MCP local de respaldo · 14 de diciembre de 2026

Base 5bc882c. Registro de usuario td-eva-storage, transporte stdio sin puertos ni credenciales de Telegram. Cada instancia es accesible a clientes del perfil de Codex que la carga. No autentica por nombre a un agente ni concede acceso entre equipos.

## Uso en cada equipo

Usar una copia local revisada y fija en C fuera de carpetas sincronizadas, Python 3.13, Codex CLI para Windows y perfil ya configurado. Desde tools/drive-local ejecutar en PowerShell la línea del rol correspondiente. No ejecutar ambas sobre un mismo perfil.

- Origen con inventario privado, registrado y probado en A mediante .\Register-EvaStorage.ps1 -Role sender
- Segundo equipo sin inventario, pendiente de acceso local mediante .\Register-EvaStorage.ps1 -Role reader

El registro ejecuta la prueba stdio, rechaza registros distintos y verifica los argumentos guardados. Abrir una sesión que cargue el registro y comprobar td_local_status en cada cliente. Para revocar, cerrar las sesiones que lo usen y ejecutar codex mcp remove td-eva-storage en ese perfil. Mantener la copia registrada sin modificaciones hasta revisar una nueva versión.

| Herramienta | Entrada | Alcance |
|---|---|---|
| td_local_status | {} | Rol, bytes libres de C y capacidades |
| td_large_plan | {"bytes":10737418240} | Estimación para ambos roles, seis partes estándar para 10 GiB |
| td_video_inventory | {"ref":"V01"} | Solo emisor, tamaño de la instantánea y margen estimado, sin leer el video |

Modelo estándar según multipart.rs, multipart/write/local.rs y crypto/policy.rs de 4.6.0. Hasta 2.000.000.000 B en un objeto, luego partes de 1.900.000.000 B hasta 128. El cálculo cifrado usa 1.899.905.404 B por parte como estimación superior de cantidad, puede exceder 128 y requiere validación nativa. Reserva orientativa de 10 GiB más dos tamaños en origen o uno en lector. El margen no certifica una operación.

## Evidencia y pendientes

Pruebas locales en A con python -I -B eva_storage_test.py --snapshot. Pasaron 13 casos emisor y 14 lector, con límites, rechazos y 5 consultas de inventario por 3.232.601.992 B. Regresiones videos_stdio_e2e.py y td_plan_e2e.py correctas. Segundo registro idempotente y consulta usando comando y argumentos leídos de Codex correctos. Sin prueba física de B ni confirmación de sesión de EVA o Jade.

Limpieza autorizada de cachés regenerables de paquetes, Chrome y Code inactivos, metadatos pnpm y objetos sin uso de uv. C pasó de 12.997.062.656 B justo antes de limpiar a 25.367.670.784 B en la consulta del registro. Variación neta de 12.370.608.128 B, incluye actividad concurrente. Sin vaciar papelera ni tocar videos o comprobantes.

Pendiente el puente nativo de [operación sin pantalla](OPERACION-SIN-PANTALLA.md). No hay ejecución, registro de envío, identidad de canal verificada, lectura de cuota viva ni restauración. No usar WebDAV para TDMP1. Probar el motor con sintéticos después de revisión y autorización. Mantener V01 intacto y bloquear reintentos inciertos.
