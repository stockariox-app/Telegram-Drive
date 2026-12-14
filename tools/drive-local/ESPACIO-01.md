# ESPACIO-01 · 14 de diciembre de 2026

Diagnóstico de solo lectura. No se transfirieron videos ni se eliminaron archivos. Cero bytes liberados por la operación. No se modificó la configuración de Windows. Las cantidades están en bytes. Para las metas se usa GB decimal.

## Procedencia y método

El commit 1b979b848f1606a3d332d4a36ad91336267da034 de la rama de Jade desciende de 5ee1297. Coincidieron la referencia remota, la respuesta de GitHub y el objeto Git extraído para ejecución aislada. GitHub no verificó la firma. Se ejecutó la consulta real sobre el inventario privado de las 16:17 de Chile. Se revalidaron los 46 tamaños y fechas. Se consultaron atributos NTFS, identidad de volumen y archivo, número de enlaces y AllocationSize sin leer contenido. Se excluyeron redirecciones y marcadores de nube. No se sumaron asignaciones repetidas. Las mediciones no constituyen una instantánea atómica ni prueban espacio recuperable.

## Videos

| Vía potencial | Registros | Lógicos | Asignados únicos |
|---|---:|---:|---:|
| Hasta 50 MB, WebClient teórico | 12 | 8768771 | 8790040 |
| Más de 50 MB hasta 1 GiB, HTTP directo ensayado | 8 | 5977127845 | 5977141248 |
| Más de 1 GiB hasta 2 GB, HTTP sin validar | 9 | 12174181949 | 12174204928 |
| Más de 2 GB, multipartes bloqueado | 17 | 46304123517 | 46304153600 |
| Total | 46 | 64464202082 | 64464289816 |

46 identidades distintas, cero enlaces físicos adicionales. Un registro vacío se excluye de propuestas. La medición inicial del CSV sumaba 64464202082 bytes físicos. La asignación NTFS supera esa cifra en 87734 bytes. La identidad física no descarta copias por contenido.

| Antigüedad por modificación | Cantidad | Asignados únicos |
|---|---:|---:|
| Menos de 90 días | 18 | 33627238400 |
| 90 a 179 días | 13 | 21276381184 |
| 180 a 364 días | 8 | 9067425816 |
| 365 días o más | 7 | 493244416 |

Riesgo alto para 38 registros (48085815320 bytes) por antigüedad inferior a 90 días o clasificación incierta. Riesgo medio para 8 (16378474496). Ninguno aprobado. La antigüedad no prueba obsolescencia. Entre las 13 carpetas existentes, la propuesta preliminar asigna 18 a películas y 28 a clasificación manual por indicios del nombre. Sin evidencia suficiente para las otras once, sin mezclar marcas. El listado permanece privado.

## Conciliación

C libre antes 13105930240, después 13133688832 a las 16:36:55 de Chile. Variación positiva de 27758592 durante la consulta, sin limpieza. Ocupación final 497581539328. T mostró 510715228160 totales y 13212647424 libres durante la consulta, coherente con el volumen local y sin acreditar capacidad adicional ni cuota de Telegram.

| Ocupación actual parcial | Asignados únicos |
|---|---:|
| Descargas, incluye los videos no vacíos y una restauración | 75803225752 |
| Cachés de paquetes | 10629148720 |
| Cachés principales de navegadores | 491196464 |
| Temporales del usuario | 2712663888 |
| Aplicaciones seleccionadas, sin Telegram Drive | 17797124936 |
| Binarios de Telegram Drive | 66248704 |
| Preparación, vistas previas y streaming medidos | 0 |
| Muestras y bloques recuperados del piloto anterior | 2262843392 |
| Verificación de distribución | 107524096 |
| Muestra adicional y recibo | 1048640 |

Cobertura parcial. Se omitieron objetos protegidos, inaccesibles, sensibles o redirigidos. No se midieron datos de sesión, cachés internas de WebView, imágenes de máquinas virtuales ni almacenamiento del sistema. No sumar los videos otra vez a Descargas.

La caída comunicada de 23,3 a 12,1 GB sería 11200000000 si ambos extremos fueran decimales. No existe línea base comparable por categoría. Del piloto se identifican 2372464704 bytes creados y aún presentes, incluida la restauración de 1048576 ya contada en Descargas. Quedan 8827535296 sin atribución en esa hipótesis. Si los extremos eran GiB la caída sería aproximadamente 12025908429 bytes.

La medición exacta anterior al piloto fue 17966411776. Frente al cierre actual disminuyó 4832722944. Descontando los artefactos identificados quedan 2460258240 de variación neta sin explicar. No se atribuye el residuo a cachés, aplicaciones ni temporales sin series anteriores.

## Escenarios de espacio libre

Primer lote privado de revisión de cinco videos no vacíos, de al menos 90 días y hasta 1 GiB, ordenados por asignación. Suman 3232601992 lógicos y 3232612352 asignados. Cuatro requieren clasificación manual. Mantener al menos 10 GiB más dos veces el tamaño del archivo por operación. El piloto solo admite sintéticos.

| Meta | Falta desde el cierre | Condición teórica |
|---|---:|---|
| 30 GB | 16866311168 | El primer lote solo llegaría a 16,37 GB. Incluso contando todas las cachés y temporales medidos se llegaría a 30,20 GB con muy poco margen. |
| 50 GB | 36866311168 | Los videos de hasta 2 GB solo alcanzarían 31,29 GB libres. Harían falta otras fuentes o multipartes. |
| 75 GB | 61866311168 | Todos los videos darían un techo de 77,60 GB. Depende de multipartes y de revisar material de riesgo alto. |
| 100 GB | 86866311168 | Aun contando todos los videos faltarían 22402021352. Incluso con todas las cachés, temporales y restos de prueba medidos faltarían 6196547576. |

Son techos aritméticos sin garantía de liberación. Revisar primero cachés regenerables y temporales inactivos, conservar evidencia de restauración y excluir datos activos. Ningún traslado, descarte ni limpieza está autorizado. Requerir autorización por lote para transferir y otra posterior con recuperación verificada para limpiar.
