# ESPACIO-01 · validación de agregados

Jade, 14 de diciembre de 2026. Fuente [informe de Codex 1cf801d](https://github.com/stockariox-app/Telegram-Drive/blob/1cf801da9e891bc16cba4bb29d7e16384ad3c287/tools/drive-local/ESPACIO-01.md), medición final a las 16:36:55 de Chile. Validación documental y aritmética. No se repitió la consulta de Windows ni se accedió al inventario privado. Esa rama publicó el informe, sin el detalle local con que se obtuvieron las identidades NTFS. La unicidad física queda sustentada por la declaración de Codex.

| Verificación | Resultado |
|---|---:|
| Libre al cierre | 13 133 688 832 bytes, 13,13 GB o 12,23 GiB |
| Libre más ocupado en C | 510 715 228 160 bytes |
| Total virtual mostrado en T | 510 715 228 160 bytes |
| Suma de los cuatro tramos de video | 46 registros, 64 464 202 082 bytes lógicos |
| Asignación sumada por tramos, por antigüedad y por riesgo | 64 464 289 816 bytes en cada una de las tres sumas |
| Diferencia entre asignación y tamaño lógico | 87 734 bytes |
| Más de 2 GB | 17 registros, 46 304 153 600 bytes asignados, 71,83 % |
| Falta para llegar a 30 GB decimales | 16 866 311 168 bytes |
| Techo con el primer lote de cinco | 16 366 301 184 bytes libres |
| Techo con todos los videos de hasta 1 GiB | 19 119 620 120 bytes libres |
| Techo con todos los videos de hasta 2 GB | 31 293 825 048 bytes libres |
| Primer lote más el total de cachés y temporales medidos | 30 199 310 256 bytes libres, margen teórico de sólo 199 310 256 |

Las tres clasificaciones de video son vistas del mismo conjunto. No sumarlas entre sí ni a Descargas. El valor anterior de 12,17 GiB de EVA y el cierre son observaciones distintas. No sumar T a C ni inferir capacidad de Telegram de la coincidencia de ambos totales. El límite semanal de 1024 GiB es de transferencia. Los techos presuponen liberación íntegra, sin reservas adicionales, cambios ni crecimiento concurrente. Ningún techo representa espacio recuperado o una autorización.

## Variación de C

En la ventana con línea base exacta, 17 966 411 776 menos 13 133 688 832 da 4 832 722 944 bytes. Los artefactos atribuidos por Codex al piloto suman 2 372 464 704 bytes, incluyendo una restauración ya contada en Descargas. El residuo neto es 2 460 258 240 bytes. La variación positiva de 27 758 592 bytes durante la medición no acredita limpieza. La serie anterior de 23,3 a 12,1 carece de unidades y categorías comparables. No atribuir su diferencia a una aplicación.

## Decisión

Mantener el diagnóstico en modo de lectura. La primera propuesta por sí sola se queda 13 633 698 816 bytes por debajo de la meta. Separar por metadatos la parte regenerable e inactiva de las cachés y temporales de los datos en uso y medir su evolución con el mismo alcance. La ocupación actual no demuestra obsolescencia. Antes de intervenir hace falta revisar el lote, el riesgo y el margen de restauración. No contar los 17 videos multipartes como capacidad disponible.

La simulación de 3 GB con una parte temporal de 1,9 GB, caché supuesta de 2 MiB y reserva de 10 GiB requiere 15 648 952 576 bytes libres. A la fecha de corte faltaban 2 515 263 744 bytes para ese escenario. Se bloquea en el modelo. No es una medición del consumo de la aplicación. No se hicieron pruebas grandes. Cero bytes reales movidos, subidos o eliminados en esta revisión.
