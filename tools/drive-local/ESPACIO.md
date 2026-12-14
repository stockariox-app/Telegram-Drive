# Primera revisión de espacio en C

Ejecutar desde la carpeta de herramientas del piloto en Windows con el mismo usuario del inventario. Sólo requiere Python 3 y el informe candidatos.csv ya generado. No necesita Telegram, permisos de administrador ni acceso a las rutas inventariadas.

~~~powershell
python -B espacio.py
~~~

La consulta lee el CSV privado de DriveLocal y el espacio libre actual de C. No guarda resultados ni consulta el contenido de videos. Los valores son bytes. Comparar inventarioUtc con consultaUtc antes de usar la instantánea. Si el inventario está desactualizado, registrar esa limitación y volver a medir los candidatos localmente antes de decidir. No enviar a GitHub el CSV, rutas, identificadores ni la salida completa.

- videosC cuenta videos del inventario parcial. sinMedicion separa los de disponibilidad incierta o sin medición física. Los grupos sólo suman filas locales medibles.
- Los cuatro tramos distinguen el límite observado de WebClient, el mayor ensayo sintético de HTTP directo y el tope de PUT del servidor. El recuperador de 1 GiB fue experimental. El comando Copy del piloto sigue restringido a muestras sintéticas. El tramo superior a 2 000 000 000 bytes queda pendiente de multipartes.
- primeraRevision propone hasta cinco ID locales ordenados por tamaño físico. Se simula un archivo por vez con 10 GiB de reserva más dos veces su tamaño lógico como margen preliminar para preparación y restauración. No predice el consumo real ni autoriza una transferencia. Los identificadores sirven para cotejar el CSV localmente.
- Un tamaño físico registrado puede pertenecer a un archivo compartido por enlaces físicos. Tampoco acredita obsolescencia, duplicación ni espacio liberable. Antes de proponer una operación revisar identidad, enlaces, sincronización, confidencialidad, origen, permisos y destino. Separar ambas marcas. Los posibles duplicados requieren verificación por contenido con autorización.
- Informar a EVA y Jade sólo cantidades, totales por tramo, libre actual, fecha del inventario, omisiones y bloqueos. Mantener los originales. Para cualquier transferencia real obtener autorización del lote y para limpieza una autorización posterior sobre el listado y evidencia de restauración independiente. La consulta siempre informa cero bytes liberados.

La cuota semanal regula tráfico. El indicador del Explorador de T no acredita capacidad contratada. No sumar el almacenamiento virtual de G, H o T al espacio físico del equipo. Para probar la consulta en Linux ejecutar `python3 space_e2e.py` con un inventario ficticio.
