# Integración de revocación y compatibilidad stdio

Los dos padres de este commit son a097a14 y 4344fbb. Las pruebas se ejecutan en una sola copia integrada. Sin instalación ni conexión a Telegram.

- videos_stdio.py descarta _meta de tipo objeto solo en params de tools/list y tools/call de los servidores locales previstos. Se mantienen el control de publicación, el rechazo de metadatos dentro de los argumentos de la herramienta y la exclusión de operaciones de escritura.
- native_read.py conserva la autorización de un uso, ventana de cancelación, control antes de iniciar y al publicar. Comprueba además la autorización inmediatamente al recibir la respuesta del proveedor.
- scope_stdio_e2e.py usa el adaptador con un doble que recibe probe y window. Verifica la ventana antes de registrar la inspección. El reloj de respuesta tardía avanza al recibir la consulta, sin depender del número de comprobaciones de autorización.

## Evidencia reproducible

Ejecutar desde tools/drive-local con Python en modo aislado. Todas las entradas son sintéticas.

    python -I -B scope_stdio_e2e.py
    python -I -B native_revoke_test.py
    python -I -B native_read_test.py
    python -I -B native_adapter_test.py
    python -I -B videos_stdio_e2e.py
    python -I -B td_plan_e2e.py

Resultado de la integración en Windows. Los 18 recorridos stdio pasaron. Cada rol cubre consulta local, consulta nativa ficticia, vencimiento, demora previa, revocación previa, audiencia parcial, respuesta tardía, revocación durante la consulta y revocación después de la respuesta. Antes de autorizar no se registró inspección en los casos denegados. Los casos de cancelación durante la espera y respuesta tardía registraron una única inspección y ningún resultado positivo. Los metadatos privados de prueba no aparecieron en las salidas. Pasaron también las suites de revocación (4), alcance (7), adaptación (2) y las regresiones de simulación stdio y CLI.

El transporte stdio corrió en procesos reales. El espacio, el inventario y el proveedor fueron ficticios. No acredita el motor Rust, la autenticación del anfitrión, dos equipos físicos ni una copia restaurada.
