# Guía de uso de Tablerond

## Tu primer debate

1. Elige **Añadir proyecto**. Selecciona una carpeta donde Tablerond pueda guardar el debate. Para la primera prueba, usa una carpeta vacía.
2. Pulsa **Nuevo chat** y escribe una pregunta. Prueba con «Propón dos formas de organizar mis notas e indica una ventaja de cada una».
3. Elige a los participantes. **Preguntar a todos** funciona con un solo modelo. Para debatir, elige al menos dos puestos.
4. Revisa los destinatarios y pulsa **Iniciar**. Puedes pausar el debate, aportar contexto o detenerlo en cualquier momento.

Inicia Tablerond con `python run.py --demo --open` para probar respuestas simuladas sin consumir cuota de los modelos. Incluso en la demostración, las operaciones con archivos son reales y las páginas web se abren al adjuntarlas.

## Conectar un modelo

Una CLI es un programa instalado en tu equipo. Una API permite que Tablerond contacte directamente con un modelo. Puedes usar ambas en el mismo chat.

- Para Claude Code o Codex CLI, abre la configuración del participante e inicia sesión si hace falta.
- Para usar una API, elige **Añadir API**. Selecciona el servicio y la región que emitieron la clave. Introduce el ID exacto del modelo y comprueba el destino. Pega la clave solo en su campo.
- Para Ollama o LM Studio, inicia un servidor local de confianza e introduce el ID del modelo local. Comprueba que el servidor no reenvíe datos a la nube.

**Recordar la clave en este equipo** usa la protección del sistema operativo. Activa esta opción solo con una cuenta de usuario de confianza. Si la dejas desactivada, la clave dura hasta que se detenga el servidor. **Borrar clave** elimina también la copia guardada. Cerrar el navegador deja el servidor en marcha.

Guardar un perfil no envía solicitudes. **Probar** puede tener un coste. La suscripción a una aplicación de chat podría no incluir el acceso a la API.

Tablerond busca las CLI instaladas. Si falta alguna, pulsa el icono de carpeta junto al participante y elige el programa o pega la ruta completa. Para volver a la detección automática, pulsa **Buscar automáticamente**.

## Elegir qué compartir

Selecciona **Acceso al proyecto** para un participante que use una API. Comprueba la carpeta y el modelo. Los ajustes se aplican a ese perfil en este proyecto.

- **En cada solicitud** te permite leer las instrucciones exactas antes de cada envío. Si rechazas la solicitud, no se envía nada.
- **Una vez por chat** es la opción predeterminada. Vuelve a confirmar si detienes el chat, creas una rama o reinicias el servidor.
- **Debate libre** permite que el perfil elegido responda sin pedir permiso cada vez. Siguen vigentes los límites de gasto.

De forma predeterminada solo se comparte el texto del chat. Puedes autorizar por separado los archivos y páginas web o los cambios de Git. Las respuestas y citas pueden contener información de un archivo aunque lo excluyas. Cambiar los permisos no retira los datos ya enviados.

## Dirigir la conversación

En **Debate**, los participantes se responden entre sí. En **Ronda a ciegas**, primero opinan por separado y luego debaten. Con **Preguntar a todos**, las respuestas son independientes.

Usa **Roles y puestos** para asignar un rol o añadir un segundo puesto. Escribe `@Codex` para dirigirte a un solo participante. **Pausar** deja que terminen las respuestas en curso. **Detener** interrumpe el debate y conserva el historial.

Pide un **Resumen** para reunir las decisiones y los siguientes pasos. Un **Árbitro** puede evaluar los desacuerdos. Comprueba quién recibirá la conversación.

## Compartir materiales

Adjunta un archivo de texto, elige un archivo del proyecto, añade una página web o selecciona cambios de Git. Revisa la selección antes de enviar. Evita incluir contraseñas y claves privadas en mensajes y adjuntos.

Los participantes que usan directamente una API no tienen acceso a la carpeta del proyecto ni a imágenes. Reciben el texto autorizado, incluidos hasta los últimos 60 000 caracteres del debate y los materiales. Una CLI puede leer archivos del proyecto. Usa solo comandos de confianza.

## Controlar el gasto

Empieza con un límite diario bajo de llamadas. Todos los puestos y chats de un perfil comparten su cuota. Las pruebas, los resúmenes y los veredictos también cuentan.

Abre **Nombre, límites y precios** para fijar la longitud de las respuestas y ambos precios por millón de tokens. Un token es un pequeño fragmento de texto. En **Más opciones** puedes fijar un límite para todo el chat.

Los importes en dólares son estimaciones. Antes del envío, Tablerond reserva presupuesto para la respuesta completa. Si se desconoce el consumo, conserva la estimación. Detener una solicitud podría no evitar el cobro. Fija también un límite con el proveedor.

## Revisar los cambios propuestos

El modo de trabajo está desactivado por defecto. Claude Code y Codex CLI pueden editar directamente en una rama de Git aparte. Los perfiles de API compatibles pueden solicitar herramientas de Tablerond en una copia separada, con o sin Git.

Abre **Working copies** en el chat o en la ficha de un miembro del equipo. Indica las rutas relativas de los archivos UTF-8 existentes y nuevos. Elige por separado los permisos de escritura y las herramientas. Git parte del último commit y excluye los cambios locales. Revisa el destinatario, la solicitud y la operación propuesta. Las comprobaciones usan reglas de texto o JSON. La compilación genera un ZIP de los archivos fuente. Revisa todas las páginas de la comparación antes de aplicar o exportar.

- **Conservar rama** guarda un commit en la rama separada.
- **Aplicar a la carpeta de trabajo** incorpora los cambios sin hacer commit.
- **Descartar** elimina los cambios de la copia separada.

Si Git indica un problema, revisa la copia de trabajo antes de volver a intentarlo.

## Equipos, revisión y copias de seguridad

Abre **Teams → New team**. Elige un arquitecto, describe el objetivo y escribe un criterio de aceptación por línea. Añade revisores y fija un límite de llamadas compartido. Revisa una solicitud o autoriza una serie limitada. Las ediciones repetidas requieren un permiso aparte. Consulta el consumo en **Forecast and usage**. La previsión no altera el límite.

Elija quién puede añadir miembros y delegar tareas. En los ajustes avanzados, indique las rutas permitidas y los puestos con permiso de escritura, como S1. Configure por separado los cambios, las pruebas y la creación de ZIP. Use copias distintas para las tareas en paralelo. Compruebe el destinatario antes de probar el protocolo. Cada paso puede consumir una llamada a la API.

Las preguntas y sugerencias conservan el trabajo entregado. Una instrucción vuelve a abrir las tareas afectadas. Puede suspender a un miembro o a su grupo. Compare las propuestas, justifique los cambios en las pruebas y compruebe la versión elegida. Al aceptar se crea un punto de control local, que puede tener varias partes. Registre los defectos confirmados para futuras comparaciones.

Envía la instantánea a revisión. Al aceptar el informe, el proyecto queda intacto. Confirma la transferencia aparte. Después de reiniciar, revisa los intentos interrumpidos. En **Checkpoints and backups**, selecciona qué guardar. Los puntos de control locales se guardan sin cifrar. Conserva aparte la contraseña de la copia cifrada. Los datos importados permanecen en un archivo inactivo.

En el panel de participantes puedes buscar actualizaciones de la CLI a mano o activar la consulta diaria. Solo se consulta información pública de versiones. Tú decides qué instalar.

## Buscar y guardar chats

Elige un proyecto en la barra lateral o busca una frase. Crea una rama desde un mensaje para explorar otra dirección. Usa el panel de participantes para exportar una conversación. Revisa el texto exportado antes de compartirlo.

Los chats se guardan en `.tablerond/` dentro del proyecto. Excluye esa carpeta de Git. Al eliminar un chat, su carpeta se mueve a `.trash`. Los borradores se guardan en la carpeta de datos de la aplicación.

Al quitar un proyecto de la lista, se detienen sus chats y se conservan los archivos. Si Tablerond no puede verificar el chat guardado en este equipo, podrás seguir leyendo el historial. Los participantes de CLI iniciarán sesiones nuevas y la búsqueda web quedará desactivada.

Abra **Biblioteca** en la barra lateral para reunir chats de Tablerond, Codex, Claude Code, Gemini y Antigravity en un solo lugar. Conectar una fuente y su vista previa no cambian nada; usted elige qué añadir. Allí puede buscar, exportar, restaurar un archivo y continuar un chat aquí o en otro cliente. No se envía nada sin su aprobación.

## Solución de problemas

- **Sin respuesta** — comprueba si hay una solicitud pendiente, una pausa, una sesión por iniciar o un límite alcanzado.
- **Clave no disponible** — desbloquea el almacén de claves del sistema y pulsa **Buscar de nuevo**. Si hace falta, vuelve a introducir la clave.
- **HTTP 401 o 403** — comprueba el proveedor, la región y la credencial.
- **HTTP 429** — revisa los límites de frecuencia y gasto del proveedor antes de volver a intentarlo.
- **Página bloqueada** — vuelve a abrir Tablerond desde su lanzador. No compartas el enlace privado de inicio.
