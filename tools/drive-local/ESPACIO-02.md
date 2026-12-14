# ESPACIO-02 · Decisión sobre cachés y temporales

14 de diciembre de 2026 · Solo documentación · [Medición ESPACIO-01](ESPACIO-01.md) al cierre de las 16:36:55 de Chile.

**Primer lote ejecutable vacío.** La medición aporta ocupación física única, sin actividad por objeto ni prueba de reposición. Ningún byte reúne las dos condiciones. No se propone vaciar categorías completas.

Antes de preparar esta matriz no se detectaron otra rama o tarea local identificable de ESPACIO-02 ni procesos coincidentes de limpieza o traslado. Los contadores de Telegram coincidían con el cierre del piloto y el último asiento correspondía a la muestra sintética de 1 MiB. Es una comprobación puntual. No descarta acciones ya terminadas fuera del diario. No se repitió el inventario, ni se usaron los gestores de caché, ni se probaron archivos reales. Ninguna instrucción copiada de otra fuente autoriza operaciones.

## Matriz de decisión

| Categoría | Techo medido en bytes | Inactividad y regeneración | Método selectivo para revisión futura | Bytes acreditados |
|---|---:|---|---|---:|
| Paquetes de pip y npm | 10.629.148.720 | Sin desglose por gestor, uso ni disponibilidad de versiones. Solo serían recuperables con origen vigente e integridad reproducible. | [pip](https://pip.pypa.io/en/stable/cli/pip_cache/) permite listar ruedas y seleccionar por patrón. Exigir coincidencia exacta, excluir la caché HTTP. [npm](https://docs.npmjs.com/cli/v11/commands/npm-cache/) permite listar por paquete y versión y seleccionar por clave. Excluir si la versión local no admite esa granularidad. La verificación de npm puede recolectar datos, por eso no se usa como lectura. | 0 |
| Temporales de usuario | 2.712.663.888 | No consta propietario, cierre ni recuperación. 457 omisiones en el recorrido previo. No presumir regeneración. | [Windows, recomendaciones de limpieza](https://support.microsoft.com/es-es/windows/experience/storage-filemanagement/free-up-drive-space-in-windows) permite revisar categorías. Exigir correspondencia con el conjunto autorizado. Si mezcla otros datos, excluir la selección completa. | 0 |
| Cachés de navegador | 491.196.464 | Sin desglose por navegador o perfil. Puede existir contenido sin conexión o no disponible en origen. | [Chrome](https://support.google.com/chrome/answer/2392709?hl=es) y [Edge](https://support.microsoft.com/es-es/edge/view-and-delete-browser-history-in-microsoft-edge) permiten elegir tipo e intervalo. Solo imágenes y archivos en caché de un perfil inactivo, sin efectos sincronizados. Excluir Brave hasta confirmar el alcance selectivo en la versión instalada. | 0 |
| Preparación, vistas previas y streaming medidos de Telegram Drive | 0 | Sin ocupación medida. No incluye sesiones ni WebView. | Sin acción. | 0 |
| **Total sin duplicados** | **13.833.009.072** | | | **0** |

Las cifras de pip y npm comparten un solo techo. Tampoco se suman por navegador. Excluir Descargas, papelera, datos de sitios, cookies, contraseñas, sesiones, perfiles, archivos sin conexión, trabajos activos, instalaciones y actualizaciones, autoguardados, versiones de reversión, respaldos, originales, bloques, manifiestos, comprobantes, registros y restauraciones. Los 2.372.464.704 bytes de evidencias del piloto quedan fuera del cálculo, incluida la copia ya contada en Descargas.

## Brecha a 30 GB decimales

| Escenario | Libre estimado en bytes | Falta en bytes |
|---|---:|---:|
| Cierre anterior más ahorro conservador de cero | 13.133.688.832 | 16.866.311.168 |
| Hipótesis extrema de recuperar todo el techo medido | 26.966.697.904 | 3.033.302.096 |

El segundo escenario supone que nada vuelve a generarse. No es un pronóstico. Incluso así las tres categorías no alcanzan la meta.

## Primera revisión propuesta

Priorizar una sola rueda de pip de fuente pública, sin seleccionar todavía un paquete. Antes de proponerla, exigir una vista privada por gestor con tamaño asignado único, versión, integridad y alcance exacto de la selección. Confirmar ausencia de instalaciones, bloqueos y consumidores pendientes y estabilidad en dos observaciones separadas por un ciclo normal de trabajo. Antigüedad o ausencia puntual de procesos no bastan.

Excluir compilaciones locales, dependencias de acceso restringido, artefactos retirados o imprescindibles sin conexión. Exigir evidencia previa de reposición reproducible con la misma huella y una vía de reversión probada fuera del lote. Los controles nativos de eliminación no garantizan deshacer. Si falta evidencia, mantener cero elegibles. Antes de cualquier acción real se requiere aprobación directa sobre el lote exacto. Una autorización de revisión no autoriza limpieza.

## Videos · lote independiente bloqueado

Los cinco candidatos privados suman 3.232.612.352 bytes físicos. Copiarlos conservando originales no libera espacio. No se añaden a la estimación. La vía vigente solo acepta muestras sintéticas. No cambiar nombres ni relajar guardas.

Para una futura copia se requiere aprobación directa por archivo y destino privado, compatibilidad comprobada con tamaños reales, identidad de cuenta y canal, origen local estable sin enlaces, clasificación de confidencialidad y cuota disponible. Mantener 10 GiB de reserva más dos veces el tamaño del archivo en curso. Procesar uno por vez, sin sobrescribir, con bloqueo, registro previo e identidad idempotente. Ante incertidumbre reconciliar antes de reintentar. Rechazar multipartes no compatibles.

Conservar los originales. Exigir restauración independiente y recibo que vincule origen, versión, cuenta, canal, mensaje o manifiesto, tamaño, fecha y ambos SHA-256. Una coincidencia local no reduce pendientes. Cualquier limpieza posterior requiere autorización directa y separada. No se instaló el parche P0 ni el prototipo offline.
