# Cotejo temporal opcional entre dos equipos

Este ensayo aislado no interviene en el uso normal de Telegram Drive. No transfiere archivos ni habilita al MCP. No requiere instalar paquetes. En dos consolas interactivas de Windows con Python 3.12 o 3.13, usar el mismo archivo pair_trial.py de esta revisión y arrancar juntos.

| Equipo | PowerShell en la carpeta del archivo |
|---|---|
| A emisor | `python -I -B -S .\pair_trial.py A` |
| B lector | `python -I -B -S .\pair_trial.py B` |

Intercambiar las FICHAS públicas. Leer la huella del equipo contrario en su pantalla o por una llamada independiente con una persona conocida. Escribir los cuatro grupos con guiones en la consola local. Nunca tomar la huella del mensaje que entrega la ficha. Comparar A con A y B con B en ambas consolas. A y B deben diferir. Intercambiar las PRUEBAS solo tras el cotejo y comprobar que el código de sesión final sea idéntico en los dos equipos. Ante dudas cancelar con Ctrl+C. Caduca en cinco minutos desde el primer inicio. El cierre descarta las claves efímeras y no deja permisos.

Registrar por separado la revisión, el resultado local A, el resultado local B y la declaración voluntaria de la persona que comparó las dos pantallas. No guardar códigos, huellas, fichas, pruebas ni capturas. El resultado del proceso no demuestra presencia humana, identidad permanente de hardware ni autorización en Telegram.

## Evidencia de laboratorio

En A pasaron siete casos de `python -I -B -S pair_trial_test.py -v`. Dos procesos de laboratorio coincidieron. Se rechazaron redirección en la ceremonia, SI o huella incorrecta, cancelación, caducidad en espera, reflexión o cruce de modos y reutilización de huella o prueba. La ceremonia comprueba las tres consolas de Windows antes de generar claves. El laboratorio usa un dominio y roles distintos. El desafío incluye los puntos públicos efímeros P-256 de ambos procesos, roles, fechas y vencimiento. Sin conexión a Telegram ni intervención en la app instalada.

| Resultado físico A | Resultado físico B | Confirmación humana independiente |
|---|---|---|
| Pendiente | Pendiente | Sin registrar |

## Recibos históricos

Se incorporó el criterio de [Jade 57674e3](https://github.com/stockariox-app/seguimientos-productividad/blob/57674e39af8cc0927e028df9766132f26d70e04a/docs/td-local-pilot-460/REVISION-A6747C3.md) en [v01_pair.rs](../../app/src-tauri/src/v01_pair.rs). La primera aceptación exige confianza activa, bloqueo común, cotejo remoto y cola conciliada. La consulta histórica solo lee los registros locales, con el compromiso del plan y ambas claves públicas originales aportados por el archivo de confianza, independientes del recibo. No depende del PID actual ni renueva la autorización anterior. Exige las firmas de ambas partes y exactamente los 64 bytes del recibo consumido. Un recibo idéntico devuelve AlreadyConfirmed. Falta, truncamiento, conflicto o fallo de lectura bloquean el resultado. No se repara ni sobrescribe un registro y no se abre un permiso de envío. El estado histórico no demuestra disponibilidad actual.

Se añadió la prueba Rust consumption_is_exact_and_does_not_repair_slots. En A no se compiló Rust. Sigue pendiente comprobar en B el cambio nativo y la procedencia del archivo de confianza para datos reales. No hay acceso a Telegram, transferencia ni retiro.
