# Guía de usuario de Tablerond

## Su primer debate

1. Elija **Añadir proyecto** y seleccione una carpeta que los participantes puedan leer. Para una primera prueba, use una carpeta vacía.
2. Elija **Nuevo chat** (Ctrl+N) y escriba una pregunta. Pruebe con «Propón dos formas de organizar mis notas. Indica una ventaja de cada una».
3. Seleccione los participantes. **Preguntar a todos** funciona con un solo modelo. Para un debate, elija al menos dos puestos.
4. Revise los destinatarios y pulse **Iniciar**. En cualquier momento puede pausar, añadir contexto o detener.

Ejecute `python run.py --demo --open` para probar respuestas simuladas sin gastar cuota de ningún modelo. Las operaciones con archivos y la apertura de páginas web adjuntas son reales incluso en la demostración.

Tablerond guarda cada chat en `.tablerond/`, dentro del proyecto. Añada esa carpeta a su `.gitignore`.

## La ventana

El panel izquierdo tiene tres pestañas: **Chats**, **Biblioteca** y **Equipos**. **Configuración** está debajo de ellas y arriba a la derecha. Cuando el panel es estrecho, las pestañas muestran solo iconos; sitúe el cursor sobre uno para ver su nombre. En el centro, los documentos abiertos aparecen en pestañas: chats, conversaciones de la biblioteca, equipos y esta guía. El panel **Detalles**, a la derecha, tiene dos pestañas para el chat abierto: **Participantes** y **Chat**, con su modo, presupuesto y herramientas. Arrastre los bordes entre paneles para cambiar su tamaño, u oculte y muestre un panel desde **Ver**.

- El campo de búsqueda de arriba (Ctrl+K) busca en los chats de sus proyectos o, si está abierta la pestaña **Biblioteca**, en todas las fuentes conectadas.
- **Ver → Vista dividida** (Ctrl+\\) muestra dos documentos lado a lado. Haga clic con el botón derecho en una pestaña para elegir **Mover al otro lado**, **Abrir en una ventana nueva** o **Cerrar las demás pestañas**. Ctrl+W cierra la pestaña actual.
- El menú **Ver** también incluye **Ampliar**, **Reducir** y **Tamaño real** (Ctrl+0), **Tema** y **Restablecer disposición**.
- El menú **Ayuda** abre esta **Guía** (F1) y **Acerca de Tablerond**, que indica la carpeta de datos.

**Configuración** (el engranaje de arriba a la derecha) muestra primero los ajustes más usados y guarda cada cambio al instante. En **General** se elige el **Idioma** (cambia tras reiniciar), el **Tema** y las **Notificaciones**. Las notificaciones están desactivadas de forma predeterminada. **Sin el texto del mensaje** solo avisa de que un chat se ha detenido o le necesita; **Con el texto del mensaje** muestra también la respuesta.

Si queda trabajo en marcha al cerrar la ventana, Tablerond le pregunta si quiere **Seguir en segundo plano** en la bandeja o **Detener y salir**. Vuelva a abrirlo desde el icono de la bandeja.

La misma aplicación funciona también como una página en su navegador. Elija **Archivo → Abrir la versión de navegador** o inicie Tablerond con `--browser`. En la página, el panel izquierdo es una barra lateral y el panel **Detalles** se abre con el botón de paneles. Una versión descargada abre la página por sí sola cuando la ventana no puede iniciarse.

## Conectar un modelo

Una CLI es un programa instalado en su ordenador. Una API permite que Tablerond se ponga en contacto directamente con un modelo. Ambas pueden participar en el mismo chat.

- Tablerond busca Claude Code, Codex CLI y otras CLI conocidas. Abra **Configuración → Participantes** para verlas. Pulse **Iniciar sesión** si una CLI lo necesita; el código de la página se escribe en el campo que muestra Tablerond. **Probar** comprueba que la CLI responde.
- Si no se encontró una CLI, pulse **Buscar de nuevo** o use **Examinar…** junto a **Ruta de la CLI** para elegir el programa. **Buscar automáticamente** deshace esa elección. La ruta se aplica a cada puesto, plantilla y chat que use la CLI.
- En **Modelo**, elija un modelo o escriba su identificador. Algunas CLI ofrecen también **Esfuerzo**. Los puestos adicionales pueden usar modelos distintos.
- **Añadir CLI** conecta otro programa de línea de comandos que lea la petición desde la entrada estándar. **Configuración de Gemini** rellena los datos de la CLI de Gemini.
- Para una API, elija **Añadir API**. Seleccione el servicio y la región que emitieron su clave. Escriba el identificador exacto del modelo y compruebe el destino. Pegue la clave solo en el campo **Clave de API**. **Configuración → Proveedores de API** muestra sus perfiles.
- Para Ollama o LM Studio, inicie un servidor local de confianza y elíjalo en **Añadir API**. Compruebe que el servidor no reenvíe datos a la nube.

**Recordar la clave en este equipo** usa la protección de su sistema operativo. Úsela solo con una cuenta de usuario de confianza. Si no, la clave dura hasta que Tablerond se detenga. **Borrar clave** elimina también la clave guardada.

Guardar un perfil no envía ninguna solicitud. **Probar** puede costar dinero. Una suscripción a una aplicación de chat puede no incluir acceso a la API.

**Configuración → Actualizaciones de CLI** compara las CLI instaladas con sus versiones públicas. **Comprobar todas** lee solo información pública de versiones. Puede activar una comprobación **Al iniciar y cada 24 horas**. Tablerond nunca instala actualizaciones: eso queda de su mano.

## Elegir qué compartir

Seleccione **Acceso al proyecto** para un participante de API. Compruebe la carpeta y el modelo. Sus elecciones se aplican a este perfil en este proyecto.

- **En cada solicitud** le permite leer el texto exacto antes de cada envío. Si lo rechaza, no se envía nada.
- **Una vez por chat** es la opción predeterminada. Confirme de nuevo después de detener, bifurcar o reiniciar.
- **Debate libre** permite que el perfil seleccionado responda sin preguntarle cada vez. Aun así, respeta los límites de gasto.

De forma predeterminada, solo se comparte el texto del chat. Active por separado los archivos y páginas web, o los cambios de Git, en **Compartir también**. Las respuestas y las citas pueden contener información de un archivo, aunque el archivo en sí esté excluido. Cambiar el acceso no recupera los datos ya enviados.

Cuando una solicitud espera su decisión, el chat muestra **Revisión pendiente**. Abra **Revisar solicitud** para leer el texto y elija **Enviar una vez** o **Rechazar**.

## Dirigir un debate

**Nuevo chat** pide el **Proyecto**, el **Tema** y los participantes. Una **Plantilla** rellena una tarea habitual, como una revisión de código. **Roles y puestos** da un rol a un participante, añade un segundo puesto del mismo modelo o quita uno. **Más opciones · idioma, ritmo y presupuesto** contiene:

- **Modo**: **Debate** deja que los participantes se respondan entre sí; **Ronda a ciegas** recoge primero opiniones por separado y después inicia el debate; **Preguntar a todos** mantiene las respuestas independientes.
- **Idioma del debate**, que puede ser distinto del idioma de la interfaz.
- **Búsqueda en la web** para las CLI que la admiten, y **Respuestas breves** de 150 palabras como máximo.
- **Pausa automática tras** un número de respuestas seguidas, y un **Presupuesto** para todo el chat.

Mientras el chat está en marcha, escriba en el cuadro de abajo y pulse Ctrl+Enter para enviar. Escriba `@Codex` (u otro nombre) para preguntar a un solo participante. **Pausar** deja que terminen las respuestas en curso, **Continuar** reanuda y **Detener** interrumpe el debate y conserva su historial. **Responder ahora**, en la ficha de un participante, le pide que responda a continuación.

Cada mensaje tiene sus propias acciones: **Citar**, **Fijar**, **Volver a responder**, **Crear una rama desde aquí** y **Copiar**. **Mensajes fijados** y **Decisiones**, arriba, reúnen lo importante. **Resumen** pide a un participante que recoja las decisiones y los siguientes pasos. **Veredicto** pide a un **Árbitro** que decida cada punto en disputa. Compruebe quién recibirá la conversación.

Los cambios de participantes en el panel **Detalles** se aplican desde la siguiente respuesta. La pestaña **Chat** de ese panel también cambia el modo y el ritmo de un chat en marcha, muestra la **Carpeta de materiales** y ofrece **Cambiar nombre** y **Eliminar chat**. Un chat eliminado pasa a `.trash` en el proyecto y se puede restaurar desde allí.

## Compartir materiales

Use el clip junto al cuadro de mensaje para **Adjuntar archivos**, **Adjuntar un archivo del proyecto** o **Adjuntar una página web**. Al crear un chat, **Debatir cambios de Git…** añade los cambios sin confirmar o la diferencia entre una confirmación o rama y otra rama. Revise su selección antes de enviar. No escriba contraseñas ni claves privadas en los mensajes ni en los adjuntos.

Los participantes de API directa no tienen acceso a la carpeta del proyecto ni a las imágenes. Reciben el texto permitido, que incluye hasta los últimos 60 000 caracteres de debate y materiales. Una CLI puede leer archivos del proyecto. Use solo comandos de confianza.

El texto que no ha enviado se conserva como borrador en cada chat.

## Controlar los costes

Empiece con un límite diario de llamadas bajo. Un perfil reparte su cupo entre puestos y chats. Las llamadas de prueba, los resúmenes y los veredictos también cuentan.

Abra **Nombre, límites y precios** para fijar **Llamadas al día**, **Máximo de tokens de salida** y los dos precios por millón de tokens. Un token es un fragmento pequeño de texto. Un **Límite diario en USD** necesita estos precios. En **Más opciones · idioma, ritmo y presupuesto**, el **Presupuesto** limita todo el chat. El panel **Detalles** muestra las llamadas de hoy, la estimación de hoy y el tamaño de la última solicitud y, para algunas CLI, los límites restantes del plan.

Los importes en dólares son estimaciones. Antes de enviar, Tablerond reserva espacio para la respuesta completa. Si se desconoce el uso, la estimación se mantiene. Detener una solicitud puede no evitar un cargo. Fije también un límite con el proveedor.

## Planes, tareas y exportación

Después de un **Resumen**, **Tareas** en la pestaña **Chat** enumera los pasos acordados. **Guardar PLAN.md** los escribe en el proyecto; Tablerond pregunta antes de sobrescribir un archivo existente. **Crear incidencias en GitHub** usa la CLI de GitHub (`gh`) y pregunta antes de crear nada.

**Exportar**, en la pestaña **Chat**, guarda el chat como **Transcripción (.md)**, **Página (.html)** o **Datos (.json)**, y guarda aparte el último resumen o veredicto. Revise el texto exportado antes de compartirlo.

## Revisar los cambios propuestos

El modo de trabajo está desactivado de forma predeterminada. Actívelo en **Configuración → Modo de trabajo**. Claude Code y Codex CLI pueden entonces editar directamente una rama de Git aparte: elija **Implementar**, seleccione el **Responsable** y añada **Instrucciones (opcional)**. Los perfiles de API aptos pueden solicitar las herramientas de Tablerond en una copia separada, con o sin Git.

Mientras el responsable trabaja y después, **Cambios** en la pestaña **Chat** muestra la rama. **Revisar cambios** muestra la comparación completa. **Descargar todas las diferencias** la guarda.

- **Conservar rama** guarda una confirmación en la rama separada.
- **Aplicar a la carpeta de trabajo** lleva los cambios a su carpeta de trabajo sin confirmarlos.
- **Descartar** elimina los cambios separados.

Abra **Copias de trabajo** en un chat o en la ficha de un miembro del equipo. Enumere las rutas relativas de los archivos UTF-8 existentes y nuevos. Seleccione por separado las rutas con permiso de escritura y las herramientas. Git parte de la última confirmación y excluye las ediciones locales. Compruebe el destinatario, la solicitud y la operación propuesta. Las comprobaciones siguen reglas fijas de texto o JSON. La compilación crea un ZIP del código fuente. Revise todas las páginas de la comparación antes de aplicar o exportar.

Si Git informa de un problema, inspeccione la copia de trabajo antes de volver a intentarlo.

## Equipos

Abra **Equipos → Equipo nuevo**. Elija un **Arquitecto**, describa el **Objetivo** y enumere los **Criterios de aceptación · uno por línea**. Añada colaboradores con sus encargos, o auditores para una **Revisión independiente**. Un equipo puede empezar **De un debate**: seleccione archivos UTF-8, decisiones y adjuntos de texto de un chat guardado y revise el material copiado.

En **Política de dotación**, elija **El propietario aprueba la dotación** o **El arquitecto puede contratar**. Empiece con una ejecución supervisada. En **Permisos avanzados, límites y revisión**, enumere las rutas permitidas y quién puede escribir, por ejemplo S1. Fije permisos distintos para ediciones, pruebas y compilaciones de ZIP. Dé copias separadas a las tareas en paralelo. Fije un límite de llamadas común.

**Comprobar disponibilidad** no hace llamadas a ningún modelo. **Vista previa de la solicitud** muestra el texto exacto y el destinatario. **Enviar esta solicitud una vez** autoriza una sola llamada. **Ejecutar un lote** autoriza varias solicitudes con límites de tiempo, de paralelismo y de llamadas. Los perfiles de API locales y en la nube comparten los límites diarios con los chats. Las conexiones CLI no pueden trabajar en un equipo hasta que se puedan aislar sus acciones integradas. Antes de una prueba de protocolo, compruebe el destinatario. **Comprobar el protocolo de herramientas** usa datos desechables y puede costar tres llamadas.

Como propietario puede usar **Pausar**, **Congelar** a un miembro o una rama, **Convocar una reunión**, **Devolver para su revisión** o **Aceptar el informe**. Una pregunta o sugerencia deja el trabajo entregado como está. Una indicación reabre las tareas afectadas. **Cambiar el mandato** edita la política de un equipo en marcha. Compare los candidatos, explique cualquier cambio en las pruebas y verifique la versión elegida. Registre los defectos confirmados para mejorar futuras comparaciones.

**Observador** muestra los encargos y el historial de decisiones. **Previsión y uso** separa las estimaciones del uso registrado; una previsión nunca aumenta el límite. **Bandeja de entrada** reúne lo que requiere su atención. Aceptar el informe deja su proyecto sin cambios. Confirme por separado cualquier traspaso de archivos.

## Registros del equipo y simulación

La aceptación crea un punto de control local. Los puntos de control grandes pueden tener varias partes. Tras un reinicio, revise los intentos interrumpidos y use **Tomar el control** antes de reanudar. **Nueva ejecución** empieza de nuevo tras una aceptación o una detención; **Copiar la plantilla** inicia un equipo aparte con los mismos miembros.

**Memoria del equipo** guarda decisiones y habilidades para ejecuciones posteriores. En **Puntos de control y copias de seguridad**, seleccione lo que desea conservar. Los puntos de control locales no están cifrados. **Descargar copia de seguridad cifrada** pide una contraseña de al menos 12 caracteres; guárdela por separado. Las copias hechas en la ventana y en la página son intercambiables. **Importar a un archivo independiente** abre una copia sin cambiar el equipo activo.

En la demostración, **Simulación de equipo**, en la pestaña **Equipos**, recorre una ejecución completa con participantes de prueba y sin llamadas a modelos.

## Biblioteca de chats

La pestaña **Biblioteca** reúne chats de Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (una exportación de Takeout) y Antigravity. Tablerond solo lee las fuentes.

**Conectar una fuente** muestra primero una vista previa. No se añade nada hasta que seleccione proyectos y confirme. Para cada fuente, elija cómo se conserva: **Solo índice (leer la fuente cuando haga falta)**, **Copia (instantánea fija)** o **Espejo (actualizado, con versiones)**. **Desconectar** pregunta antes; **Conectar de nuevo** restablece el enlace.

Explore **Por proyecto** o **Por fuente**. Cree una **Carpeta nueva…** y use **Mover a…**, **Fijar**, **Archivar** o **Mover a la papelera**. La papelera tiene **Restaurar**, **Restaurar todo** y **Vaciar la papelera…**. **Detalles** muestra el proyecto, la fuente, las fechas, las **Versiones** y los **Chats relacionados**. Las **Sugerencias de proyectos** y los **Enlaces sugeridos para revisar** esperan su decisión.

**Buscar en la biblioteca** encuentra palabras con la búsqueda **Exacta**. **Por significado** encuentra conversaciones relacionadas aunque las palabras sean distintas; necesita el modelo local (véase Componentes opcionales). **Ambas** las combina. **Actualizar el índice de búsqueda** lo reconstruye.

**Exportar…** guarda un chat, una carpeta, un proyecto, una fuente, resultados de búsqueda o toda la biblioteca como **Página web (HTML)**, **Markdown**, **JSON** o **Archivo portátil**. **Para** elige cuánto se incluye: **Yo (todo)**, **Compartir (solo texto visible)** o **Traspaso (texto, decisiones, siguiente paso)**. Un archivo portátil puede llevar contraseña. **Restaurar un archivo…** comprueba primero el archivo y después restaura en proyectos nuevos o existentes. Para copias modificadas, elija **Conservar la mía**, **Conservar ambas** o **Añadir como versión nueva**. **Deshacer esta restauración** la revierte.

**Continuar en Tablerond…** convierte los chats seleccionados en un chat nuevo en pausa con su siguiente pregunta. Los mensajes antiguos se marcan como historial y no se envía nada hasta que usted escriba. **Abrir en…** ofrece el original, una rama o una conversación nueva con contexto en Codex, Claude Code, Antigravity, Gemini CLI o Gemini Apps, según lo que admita el cliente. De forma predeterminada abre un borrador sin enviar con el contexto listo para pegar; **Enviar como primera solicitud…** necesita su aprobación.

## Componentes opcionales

Algunas funciones necesitan software adicional. Tablerond lo descarga por sí mismo cuando elige **Instalar** en **Configuración → Componentes opcionales** o donde una función lo pida:

- Archivos protegidos con contraseña (unos 4 MB);
- Búsqueda por significado, solo en su ordenador (unos 500 MB);
- La ventana de escritorio (Qt) cuando se ejecuta desde el código fuente (unos 80 MB); las versiones descargadas ya la incluyen.

Los archivos proceden solo de orígenes fijados de antemano y se comprueban antes de usarse. Una descarga interrumpida continúa donde se quedó, y puede detenerla. **Instalar desde una carpeta…** funciona sin internet: ejecute `python run.py --components` para ver los archivos que debe copiar. **Versión anterior** vuelve a la versión previa y **Quitar** elimina el componente.

## Dónde están sus datos

Los chats están en `.tablerond/`, dentro del proyecto. Excluya esa carpeta de Git. Al eliminar un chat, su carpeta pasa a `.trash` en ese mismo lugar. Los borradores, las claves, la configuración y los equipos se guardan en la carpeta de datos de la aplicación; **Acerca de Tablerond** indica dónde está. Mantenga esa carpeta en privado.

Quitar un proyecto de la lista detiene sus chats y conserva sus archivos. Si Tablerond no puede verificar localmente el chat guardado, aún puede leer el historial. Los participantes CLI inician sesiones nuevas y la búsqueda en la web está desactivada.

Antes de mover una copia portátil a otro ordenador, cierre Tablerond. Puede que tenga que volver a escribir las claves guardadas. Las carpetas de proyecto y los modelos se trasladan por separado.

## Cuando algo falla

- **Sin respuesta** — compruebe si hay una solicitud pendiente, una pausa, un inicio de sesión por rehacer o un límite alcanzado.
- **CLI no encontrada** — pulse **Buscar de nuevo** o elija el programa con **Examinar…**.
- **Clave no disponible** — desbloquee el almacén de claves del sistema y busque de nuevo. Si hace falta, escriba la clave otra vez.
- **HTTP 401 o 403** — compruebe el proveedor, la región y la credencial.
- **HTTP 429** — revise los límites de frecuencia y de gasto de su proveedor antes de volver a intentarlo.
- **La ventana no se inicia** — la versión descargada abre en su lugar la versión de navegador. Desde el código fuente, instale la ventana de escritorio en **Componentes opcionales** o use `--browser`.
- **Página bloqueada** — vuelva a abrir Tablerond desde su lanzador. No comparta el enlace de inicio privado.
