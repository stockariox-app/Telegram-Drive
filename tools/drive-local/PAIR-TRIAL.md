# Cotejo temporal de dos laptops

## Una orden por equipo

Desde la carpeta que contiene **pair_trial.py** de esta misma revisión, abrir PowerShell en cada equipo. Solo se necesita ese archivo y Python 3.12 o 3.13 de Windows. No instalar nada. Tener ambas pantallas a la vista o una llamada de voz independiente. Iniciar los dos en el mismo momento.

| Pantalla | Orden |
|---|---|
| A · emisor | `python -I -B -S .\pair_trial.py A` |
| B · lector | `python -I -B -S .\pair_trial.py B` |

En el asistente, intercambiar solo el código público FICHA de cada pantalla, sin la etiqueta. Se puede transcribir mirando la otra pantalla. No hay que compartir datos de cuenta. En COTEJO, comparar A con A y B con B, incluidos los cuatro grupos de cada huella. Las dos huellas de un mismo par deben ser distintas entre sí. Si coinciden en ambas pantallas y la hora es vigente, escribir SI en las dos. Intercambiar las PRUEBAS de uso único solo en las dos consolas. El resultado válido exige OK A y OK B. Ante discrepancia cancelar con Ctrl+C. Caduca a los cinco minutos desde el primer inicio. No usar las huellas de pruebas anteriores.

Este procedimiento no usa el canal Telegram elegido ni altera su destino. Solo comprueba que dos procesos efímeros controlan sus respectivas claves. La comparación humana vincula las pantallas de ese momento. No acredita hardware permanente, identidad de Telegram, permisos de EVA o Jade, ni una copia recuperada. No pegar fichas o pruebas en informes, chats o repositorios. Basta informar si ambas pantallas coincidieron y si se obtuvo OK en las dos.

## Evidencia reproducible y alcance

El programa no admite ejecución sin rol explícito y opciones de aislamiento. Usa ECDH P-256 de Windows CNG con claves nuevas en memoria, exporta solo el punto público y calcula confirmaciones HMAC diferenciadas por rol sobre la pareja ordenada. No lee perfiles, accede a red ni escribe credenciales. No instala un servicio ni registra confianza en la aplicación. Las pruebas usan dos procesos en el mismo Windows y automatizan la comparación exclusivamente en datos de ensayo.

Con python -I -B -S pair_trial_test.py pasaron cinco casos. Dos procesos distintos completaron las confirmaciones. Se rechazaron entradas sin rol o adicionales, reflexión de rol, negativa humana, reflexión de prueba, fichas vencidas, futuras y malformadas. Falta el cotejo presencial en las dos laptops. Ningún identificador productivo se incluyó en las pruebas.

## Recibos históricos

Se incorporó el criterio de [Jade 57674e3](https://github.com/stockariox-app/seguimientos-productividad/blob/57674e39af8cc0927e028df9766132f26d70e04a/docs/td-local-pilot-460/REVISION-A6747C3.md) en [v01_pair.rs](../../app/src-tauri/src/v01_pair.rs). La primera aceptación exige confianza activa, bloqueo común, cotejo remoto y cola conciliada. La consulta histórica solo lee los registros locales, con el compromiso del plan y ambas claves públicas originales aportados por el archivo de confianza, independientes del recibo. No depende del PID actual ni renueva la autorización anterior. Exige las firmas de ambas partes y exactamente los 64 bytes del recibo consumido. Un recibo idéntico devuelve AlreadyConfirmed. Falta, truncamiento, conflicto o fallo de lectura bloquean el resultado. No se repara ni sobrescribe un registro y no se abre un permiso de envío. El estado histórico no demuestra disponibilidad actual.

Se añadió la prueba Rust consumption_is_exact_and_does_not_repair_slots. En A no se compiló Rust. Sigue pendiente comprobar en B el cambio nativo y la procedencia del archivo de confianza para datos reales. No hay acceso a Telegram, transferencia ni retiro.
