# P0 · Revocación de la consulta

La autorización pertenece al anfitrión local de confianza. El desafío solo correlaciona una respuesta. El anfitrión debe autenticar al cliente, establecer la política y comunicar cada revocación tanto a Scope.revoke como a Policy.revoke. La interfaz no permite seleccionar un proveedor desde MCP.

Cada autorización admite una sola consulta, incluso si hay fallo o concurrencia. El anfitrión debe llamar a Window.before_io justo antes de iniciar la lectura, vigilar Window.cancelled, interrumpir su espera y propagar la revocación al motor. El plazo monotónico pertenece al proceso local. No transmitirlo como hora de otro equipo. La ventana de cinco segundos se acorta si la autorización expira antes. El control final vuelve a consultar al anfitrión y comprueba la vigencia después de serializar, bajo exclusión mutua con la revocación local al iniciar la publicación.

El motor aplica el menor plazo entre el vencimiento y cuatro segundos. La señal watch despierta la espera nativa. La revocación y el vencimiento tienen prioridad sobre una respuesta lista. La política se vuelve a comprobar al obtener el cliente, antes de cada consulta y al devolver. Cancelar la espera no retira una petición que ya salió ni bytes ya entregados al transporte. Un proveedor síncrono que ignore la señal puede retener su hilo. Una respuesta fuera de plazo queda descartada.

Pruebas sin acceso real, ejecutadas con python -I -B desde tools/drive-local

- native_revoke_test.py cubre vencimiento o revocación antes del despacho y durante la validación, cancelación durante la espera, exclusión de una segunda consulta, respuesta tardía y revocación tras generar el resultado.
- native_read_test.py y native_adapter_test.py verifican el contrato anterior, la correlación y el decodificador.

Los resultados corresponden a proveedores ficticios y pruebas de contrato. Pendientes la compilación Rust, el anfitrión autenticado y la prueba de propagación de cancelación entre procesos. Sin cambios de instalación.
