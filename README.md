# Jarvis personal · versión 3.7.0

La página está en `/web/`. La ruta `/` responde con el estado de la API.

## Notas y tareas en la versión 3.7.0

Abre **Notas y tareas** en el inicio o entra en `/web/#libreta`. Elige **Nota** para guardar texto, o **Tarea** para añadir un pendiente con aviso opcional en hora de CDMX. En **Todo** se ven ambas listas. También puedes abrir `/web/#notas` o `/web/#tareas` y buscar por texto. Toca una nota o una tarea pendiente para editarla. Las notas fijadas aparecen primero en su lista.

Prueba «Jarvis, guarda una nota, el coche está en el lugar B14», «Crea una tarea llamar al taller mañana a las nueve» o «Muéstrame mis notas y tareas». Las órdenes explícitas guardan de inmediato. La libreta comparte las tareas con **Pendientes** y **Mi día**. Al reabrir una tarea se quita su aviso anterior.

Las notas permanecen en la base privada de Jarvis hasta que las elimines. Se mantienen separadas de los recuerdos, los resúmenes y el historial del modelo. La voz usa la transcripción habitual. La libreta no sincroniza con Plan de Semana. Puedes copiar texto de esa app y pegarlo en el formulario.

## Gastos en la versión 3.6.1

Abre **Gastos** junto a **Mi día** o entra en `/web/#gastos`. El registro pertenece a la cuenta privada de Jarvis. Todos los importes están en pesos mexicanos. La fecha inicial es hoy en Ciudad de México.

- **Nuevo gasto → Personal** suma el importe completo a tu gasto del mes.
- **Nuevo gasto → En pareja** pide quién pagó. Con 50 / 50, si sobra un centavo lo absorbe quien pagó. En **Personalizado** escribe cuánto te toca en pesos y Jarvis asigna el resto a tu pareja.
- **Nuevo gasto → Pagué por ella** registra dinero que adelantaste por tu pareja. El importe completo aumenta el saldo a tu favor sin sumarse a tu consumo ni al gasto compartido. **Adelantos del mes** muestra el total que adelantaste antes de descontar devoluciones. Tócalo para filtrar y añadir otro adelanto. Puedes decir «Pagué 500 por ella en farmacia» o «Ver mis adelantos». Es un registro privado del propietario. No crea cuentas ni avisa a nadie.
- **Registrar abono** anota dinero que uno ya devolvió al otro. El abono ajusta el saldo sin aumentar el gasto mensual. Jarvis no mueve dinero.
- El saldo entre los dos incluye todos los meses. **Mi gasto del mes** suma tus gastos personales y tu parte de los compartidos. **Gastos compartidos** muestra el importe completo de los gastos en pareja. Usa las flechas para cambiar de mes y toca un movimiento para editarlo o eliminarlo con confirmación.

Puedes decir o escribir «Abre mis gastos», «Gasté 350 en gasolina» o «Anota un gasto compartido de 600 pesos en cena, pagó mi novia». Las órdenes reconocidas abren un borrador y requieren tocar **Guardar gasto**. Revisa importe, fecha, concepto, categoría y quién pagó antes de confirmar.

Los importes se almacenan en centavos en la tabla `gastos` del volumen privado de SQLite. Se conservan hasta su eliminación. Los formularios y cálculos funcionan sin consultar al modelo de lenguaje. Las órdenes habladas usan la transcripción habitual de Jarvis. Los datos del registro no se incorporan automáticamente al chat, informes ni avisos.

## Rutinas de voz en la versión 3.5.5

Abre **Campana → Ajustes → Rutinas de voz** o `/web/#rutinas`. Hay dos horarios independientes todos los días, incluidos fines de semana, en Ciudad de México. En una instalación nueva están apagados hasta que el propietario los active.

- **07:00 · Buenos días** prepara el informe habitual sin ejecutar acciones de música.
- **22:00 · Resumen de tu día** incluye hasta tres títulos de la agenda principal, hasta tres asuntos prioritarios entre los últimos veinte correos filtrados de la bandeja de entrada de hoy, métricas actuales de WHOOP y clima al preparar el informe. Mantiene las preferencias de LinkedIn. Los eventos reflejan la agenda, sin inferir asistencia. También puedes pedir «Resumen de mi día» en el chat.

El proceso de Railway necesita estar encendido. Prepara el texto y sintetiza la voz con hasta cuatro minutos de anticipación. Conserva cada informe y MP3 en el volumen privado hasta 24 horas después de la entrega. El audio usa la voz elegida y consume API. Al fallar una fuente nocturna se indica cuál faltó. Los resúmenes admiten reintentos durante la primera hora tras un reinicio. Al desactivar un horario se elimina su informe almacenado.

La app desbloqueada, visible y en reposo intenta leer un informe nuevo si tiene la voz activa y el navegador permite reproducción. En **Avisos** puedes leerlo y pulsar **Escuchar**. Con las notificaciones activadas también llega un aviso genérico, incluso dentro del horario de silencio para estas dos rutinas. Ni Safari ni una notificación web pueden iniciar por sí solos una lectura con la app cerrada.

### Atajo «Jarvis diario» para iPhone

1. Abre `/web/#rutinas` y toca **Crear clave**. Copia la URL y la clave limitada, que solo se muestra al crearla. Quien tenga esa clave podrá oír los informes en la primera hora de cada entrega. Protégela, evita compartir el atajo y usa **Revocar clave** si se pierde.
2. En Atajos de Apple añade **Obtener contenido de URL**, pega la dirección HTTPS de `/rutinas/atajo`, elige POST sin cuerpo y agrega en encabezados `X-Jarvis-Rutina` con la clave, sin prefijo. Añade **Reproducir sonido** con el resultado anterior. Prueba con el iPhone desbloqueado y concede el permiso de red. Fuera de las franjas de 07:00 a 07:59 y 22:00 a 22:59 devuelve solo una prueba sin datos personales.
3. Crea dos automatizaciones personales **Hora del día** en el iPhone a las 07:00 y 22:00. Selecciona cada día, **Ejecutar inmediatamente** y el mismo atajo. iOS usa la hora local del iPhone. Ajusta si viajas. Revisa el volumen y la salida de audio, incluidos Bluetooth y CarPlay. Puede oírse con el teléfono bloqueado y en presencia de terceros. La hora de entrega indica que el servidor envió audio al atajo, sin confirmar la reproducción física.

## Vincular Spotify en la versión 3.5.4

En **Memoria → Spotify en mi iPhone**, comprueba el nombre de la cuenta y pulsa **Buscar durante 90 segundos**. En Spotify selecciona **Este iPhone** en el menú de dispositivos, pon una canción y vuelve a Jarvis. El servidor revisa Spotify Connect y el dispositivo de reproducción aunque cambies de app. Vincula automáticamente un único iPhone activo reconocido por nombre si no hay un vínculo previo. Si el nombre es personalizado o hay que cambiar un vínculo anterior, elige el teléfono manualmente. Si no hay dispositivos con la canción sonando, usa **Volver a conectar Spotify** y revisa la cuenta elegida al autorizar.

### Destino de las órdenes

Las órdenes de música de Jarvis usan exclusivamente el teléfono vinculado en Spotify Connect. La primera vez que pidas música, si aparece un solo teléfono controlable con «iPhone» en el nombre, Jarvis guarda una huella de su identificador. También puedes elegirlo en **Memoria → Spotify en mi iPhone** o en `/web/#spotify`. Spotify identifica los teléfonos por tipo y nombre, sin confirmar el sistema operativo. Si ves varios con el mismo nombre, abre Spotify en el tuyo y comprueba cuál está activo antes de elegirlo.

Si el teléfono no aparece, abre Spotify en el iPhone con la misma cuenta y pulsa **Actualizar lista**. Si Spotify cambió su identificador, vuelve a elegirlo. Jarvis descarta bocinas y dispositivos sin identificador o restringidos. La consulta de la canción actual sigue mostrando la actividad de la cuenta. Pausar y saltar requieren que la reproducción esté en el teléfono elegido. Las órdenes de reproducción requieren Spotify Premium.

Esto se aplica al chat, voz, botones y rutinas de Jarvis que soliciten música. Las acciones directas de Alexa o de la propia app de Spotify y la salida de audio de iOS (por ejemplo Bluetooth o CarPlay) se controlan por separado.

## Desbloqueo y bienvenida en la versión 3.5.2

1. Abre Jarvis desde el icono o navegador donde lo usarás. Pega el código de vinculación de un solo uso y escribe tu PIN. El código caduca a los siete días. Una vez vinculado, ese navegador acepta el PIN durante un máximo de un año. Borrar las cookies o fallar cinco veces elimina el acceso por PIN en ese navegador.
2. Toca **Activar Face ID** y confirma la llave de acceso del dispositivo. También está en **Memoria → Face ID y PIN**. El sistema puede ofrecer Face ID, huella o código local. La llave permite entrar y volver a vincular el navegador. Quitar el PIN del navegador conserva la llave.
3. Al desbloquear se reproduce una bienvenida con la voz elegida si el sonido de Jarvis está activo. Si el navegador impide el audio, toca **Escuchar bienvenida**. La app vuelve a pedir verificación al recargar o al regresar tras un minuto en segundo plano.

### Configuración del propietario

Usa HTTPS, una réplica y el origen público exacto en `JARVIS_ORIGIN` (por defecto `https://web-production-d6223.up.railway.app`). Las llaves están ligadas al dominio. En una instalación nueva, realiza una sola petición privada a `POST /acceso/configurar` con autorización Bearer de administración y JSON con el campo `pin` como cadena de cuatro dígitos. No registres el cuerpo ni la respuesta. Guarda el código temporal que devuelve en `activacion`. Esto cierra las sesiones web y cambia la función de la clave de administración en la pantalla de entrada. A partir de ahí, la clave solo vincula el navegador y hace falta el PIN para entrar. La API conserva el acceso Bearer completo para las integraciones.

Conserva el volumen y `SESSION_SECRET` en copias seguras separadas. Este secreto también protege el verificador Argon2id y cambiarlo invalida el PIN. Las llaves de acceso guardan identificadores y claves públicas en el servidor. La verificación biométrica ocurre en el dispositivo.

## Voz y CarPlay en la versión 3.5.1

En **Memoria → Voz y CarPlay** o /web/#voz, elige Cedar, Ash o Verse, ajusta el ritmo y escucha la muestra antes de guardar. El perfil inicial es Cedar a velocidad natural. El chat y la conversación continua sintetizan el texto con el perfil elegido. La voz es de IA. OpenAI Realtime puede variar algunas palabras, así que revisa el texto en pantalla si la precisión es importante. Los comandos siguen pasando por el procesamiento de Jarvis. El sintetizador recibe el texto ya preparado y no tiene herramientas. La app no envía un micrófono abierto a Realtime.

El modelo por defecto es gpt-realtime-2.1-mini. JARVIS_REALTIME_MODEL permite configurar otro modelo de Realtime compatible. Si falla antes del primer bloque de sonido, se intenta el modelo anterior gpt-4o-mini-tts mientras siga disponible. La generación consume API. Se conservan en SQLite el perfil y los saludos fijos preparados, uno por combinación de voz y ritmo. En el coche se reproduce el saludo ya guardado, sin consultas de WHOOP ni reproducción automática de Spotify.

### Atajo «Jarvis a bordo»

1. Haz la prueba con el vehículo estacionado. En Jarvis escucha una muestra, pulsa **Usar esta voz** y ve a **CarPlay → Crear clave de coche**. La clave solo se muestra una vez. Si ya existe y la sustituyes, actualiza los atajos.
2. En Atajos del iPhone crea «Jarvis a bordo». Agrega **Esperar** durante tres segundos.
3. Añade **Obtener contenido de URL** con la dirección de conexión que copia Jarvis. El método es POST, sin cuerpo. En **Encabezados** pon X-Jarvis-Car como nombre y la clave del coche como valor sin prefijo. Esta clave solo permite conectar y desconectar. Evita compartir el atajo. Usa tu propio dominio HTTPS.
4. Añade **Reproducir sonido** y selecciona la salida de **Obtener contenido de URL**. Prueba el atajo manualmente, con el iPhone desbloqueado. Acepta el acceso al dominio. En Jarvis toca **Actualizar** en la sección CarPlay para ver la última petición recibida.
5. Desactiva temporalmente la automatización anterior. En Atajos, crea la automatización personal **CarPlay → Se conecta → Ejecutar inmediatamente** y elige «Jarvis a bordo». Para apagar el modo conducción, duplica el atajo, deja solo la petición con la dirección de desconexión y asígnala a **CarPlay → Se desconecta**.
6. Si se actualiza la hora en Jarvis pero no se oye la voz, revisa la salida de audio, el volumen multimedia y prueba esperar cinco segundos. Si no llega la petición, revisa el disparador, los permisos, POST, el encabezado y la red. Como alternativa sin red, descarga el saludo MP3 en Archivos → En mi iPhone y usa Esperar → Archivo → Reproducir sonido. Este atajo local no modifica el modo conducción ni actualiza la hora de conexión.

Los nuevos endpoints POST /car/conectar y POST /car/desconectar requieren siempre la clave de coche. El primero devuelve audio/mpeg, el segundo un acuse JSON. El modo se aplica a la sesión de Atajos del servidor, que caduca tras 30 minutos sin actividad o al reiniciarse. La hora indica que Jarvis recibió la solicitud. Solo desde el coche se puede confirmar la reproducción. Se mantienen /car/start y /accion-despues para las automatizaciones anteriores. La instalación y el disparador personal requieren el iPhone. La web no es una aplicación nativa de CarPlay y no activa escucha permanente al bloquear la pantalla.

## Antes de publicar

- Mantén el repositorio privado y revisa el historial antiguo de Git. El ZIP de la aplicación web excluye los archivos personales. Las reglas de `.gitignore` solo protegen archivos nuevos. Cambiar la visibilidad o borrar archivos de la versión actual no elimina copias existentes.
- Conserva las variables de tu instalación y haz una copia del volumen de datos antes de actualizar. Prueba en un servicio independiente con sus propias claves y datos de prueba. Usa HTTPS y un solo proceso de Uvicorn con una réplica.
- Configura **JARVIS_ACCESS_KEY** en las variables del servicio. Genera un valor aleatorio con `python -c "import secrets; print(secrets.token_urlsafe(32))"` y guárdalo en tu gestor de contraseñas. Usa otro valor independiente para **SESSION_SECRET**. No subas los valores al repositorio. Sin la nueva clave la aplicación no arranca.
- La clave da acceso completo. Solo en los atajos antiguos o de acceso completo, incluye el encabezado `Authorization: Bearer TU_CLAVE` en cada petición a tu dominio de Jarvis, excepto las dos rutas nuevas que usan la clave de coche. No compartas el atajo ni envíes la clave a terceros. Rota la clave y reinicia el servicio si se divulga.
- Para la instalación actual también se necesitan `OPENAI_API_KEY`, `GOOGLE_ROUTES_API_KEY`, `GNEWS_API_KEY`, `WHOOP_CLIENT_ID`, `WHOOP_CLIENT_SECRET`, `WHOOP_REDIRECT_URI`, `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` y `SPOTIFY_REDIRECT_URI`. Configura `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` y `GOOGLE_REDIRECT_URI` para Calendar y Gmail. Comprueba que `JARVIS_MODEL` y `BRIEFING_MODEL` sean modelos disponibles en tu cuenta.
- Monta un volumen privado persistente en `/app/data`. Revisa `JARVIS_MEMORY_PATH` (por defecto `/app/data/jarvis_memory.json`), `WHOOP_TOKEN_PATH`, `SPOTIFY_CACHE_PATH` y `GOOGLE_TOKEN_PATH`. Para Google, el valor predeterminado es `token.json` en el directorio de trabajo. Conserva los archivos anteriores al modificar las rutas.
- Instala con `python -m pip install -r requirements.txt`. El Procfile ejecuta `uvicorn api:app --host 0.0.0.0 --port $PORT`. Para pruebas locales usa HTTPS o localhost por las cookies seguras y los permisos de micrófono. Carga las variables en el entorno o en un archivo local `.env`.
- Entra en `/web/` con la llave de acceso o el PIN tras vincular el navegador. Antes de configurar el PIN se admite la clave de administración. Si hace falta, autoriza las cuentas en `/spotify/login`, `/google/login` y `/whoop/login` desde el mismo navegador. Registra en cada proveedor su ruta correspondiente `/spotify/callback`, `/google/callback` o `/whoop/callback`.

## Mi día en la versión 3.5

Toca **Mi día** bajo el saludo o pregunta «¿Qué hago ahora?», «¿Cuándo tengo un hueco?» o «¿Se me empalma algo?». El plan combina los pendientes de Jarvis, los eventos de hoy del calendario principal, los conteos de Gmail de las últimas 24 horas, la recuperación de hoy y la última estimación vigente del trayecto al trabajo si activaste tráfico. La vista reutiliza hasta cinco minutos de datos de los paneles de esa sesión. **Actualizar** repite las lecturas de los paneles. Las consultas de voz también intentan obtener las fuentes que faltan. El plan se calcula con reglas en el servidor y se excluye del historial del chat.

Los cruces cubren compromisos con hora, el trayecto estimado y pendientes con vencimiento. Si uno vence durante un compromiso que empieza dentro de 30 minutos, Jarvis puede proponerte adelantar el aviso a 10 minutos antes, si aún hay tiempo y no coincide con otro bloque. Al confirmar, se vuelve a consultar Calendar y se comprueba el plazo original. Solo se modifica el aviso del pendiente. Si activas **Campana → Ajustes → Cruces de horarios**, el servidor comprueba Calendar cada cinco minutos cuando hay pendientes para las siguientes dos horas, incluso con la aplicación cerrada. El aviso solo se genera para conflictos entre esos pendientes y eventos de hoy.

Los espacios sugeridos son de 25 minutos, o de 15 cuando la recuperación es del 33 % o menos. Los eventos de todo el día no bloquean horas. Con una agenda incompleta o con 20 eventos o más se omite la propuesta de espacio. Las sugerencias no reservan el calendario ni tienen en cuenta calendarios secundarios, ubicación en tiempo real o duración de las tareas. Si una fuente falla, revisa el pie de **Mi día**.

## Centro de avisos de la versión 3.4

Abre la campana o entra en /web/#avisos. Los horarios son de Ciudad de México. Las consultas automáticas de tráfico y recuperación están desactivadas de inicio.

- **Pendientes** permite guardar tareas por voz o texto. Prueba «Recuérdame en media hora llamar a Ana», «Recuérdame revisar el presupuesto mañana a las nueve y media», «Agrega un pendiente comprar café» y «¿Qué pendientes tengo?». Una hora sin día se interpreta como la próxima vez que llegue esa hora. Para otra fecha usa el formulario. Puedes completar una tarea, posponerla 15 minutos una vez vencida o eliminarla. Reabrir una tarea completada la deja sin aviso.
- **Tráfico al trabajo** usa HOME_ORIGIN, WORK_DESTINATION y Google Routes. Elige tus días de llegada, hora y margen. Durante las dos horas previas, Jarvis revisa el trayecto en auto aproximadamente cada 15 minutos y ajusta la próxima consulta cuando se acerca la salida. Intenta avisarte 10 minutos antes de salir según el tráfico actual. No conoce tu ubicación en tiempo real. Google puede cobrar por consulta. El aviso vence a la hora de llegada.
- **Recuperación WHOOP** requiere una cuenta conectada. A partir de la hora elegida, Jarvis busca una puntuación de hoy cada 45 minutos durante un máximo de seis horas o hasta medianoche. Si está disponible, genera una recomendación general de actividad para ese día. No sustituye la orientación de un profesional.
- **Notificaciones** son opcionales en cada dispositivo. En iPhone con iOS 16.4 o posterior, abre Jarvis desde el icono de Inicio y toca **Ajustes → Activar notificaciones**. Acepta el permiso y toca **Probar**. La prueba se envía de inmediato, incluso durante el horario de silencio. Los avisos normales se agrupan al terminar el silencio si siguen vigentes y sin leer. La notificación es genérica y conduce a la bandeja privada. **Desactivar notificaciones** da de baja ese dispositivo. Cerrar sesión por sí solo conserva la suscripción.

Los avisos se revisan dentro del proceso de Uvicorn. Mantén activa una sola réplica sin suspensión y conserva el volumen. El archivo privado jarvis_alerts.sqlite3, junto a JARVIS_MEMORY_PATH, contiene pendientes, preferencias, avisos, suscripciones y la clave VAPID generada localmente. Protégelo junto con sus copias y exclúyelo de Git. Si se pierde la clave, vuelve a suscribir los dispositivos. Los avisos de tareas expiran a las 24 horas, pero las tareas permanecen hasta que las elimines. La bandeja se revisa periódicamente cuando la página está visible sin renovar la sesión. Internet, los permisos del dispositivo y la disponibilidad de los proveedores condicionan la entrega. Evita depender de Jarvis para alarmas críticas.

## Pantalla de inicio e instalación

La versión 3.4 es una aplicación web instalable. En el iPhone, abre la página en Safari, toca **Compartir** y luego **Agregar a inicio**. Si aparece la opción **Abrir como app web**, actívala y pulsa **Agregar**. Abre Jarvis desde su icono y accede con tu clave. El botón de instalación en la cabecera muestra las instrucciones y, en navegadores compatibles, el instalador del dispositivo. Se necesita conexión a internet.

Al entrar, los cuatro paneles consultan tus servicios conectados. El botón junto a la fecha actualiza los datos. Al volver a **Inicio**, los paneles vuelven a consultar datos antiguos o modificados. **Volver al chat** recupera la conversación abierta sin borrarla. El indicador de Spotify refleja el estado de la última consulta.

- **Mi agenda** muestra el evento en curso o el próximo de la jornada en horario de Ciudad de México. Al tocarlo se abre el calendario de hoy.
- **Mis correos** cuenta mensajes urgentes e importantes entre hasta ocho correos recientes sin leer de las últimas 24 horas, usando los filtros personales. Al abrirlo se consulta la lista habitual de importantes o pendientes de los últimos siete días.
- **Mi salud** muestra la recuperación y el sueño de WHOOP. El detalle incluye indicadores de esfuerzo y los datos disponibles del día.
- **Mi música** muestra la última reproducción de Spotify y abre los controles. Si no hay una canción activa, puedes reanudar la música tocando el panel que indica **Reanudar**.

Las consultas de inicio son de lectura y funcionan por separado. El servicio web no guarda datos privados para usarlos sin conexión. Si la conexión falla al abrir la aplicación, muestra un aviso con la opción de reintentar.

## Manos libres

Activa **Manos libres** cuando estés en un lugar privado. Permite el micrófono y espera a que aparezca «Te escucho». Habla normalmente. Una pausa de unos 800 ms indica el fin de cada turno. Espera a que Jarvis empiece a hablar para interrumpirlo con otra frase. Mientras aparece «Pensando…», el servidor está procesando la petición anterior.

Di «Jarvis, termina la conversación», pulsa **Finalizar** o usa Escape para apagar el micrófono. La sesión de voz termina también al ocultar la página, al perder la conexión o después de 90 segundos sin hablar mientras espera tu turno. **Finalizar** conserva el chat. **Nueva conversación** lo limpia. Detener el audio no revierte una acción que ya se envió al servidor.

El navegador usa AudioWorklet y el detector de voz de WebRTC incluido en la aplicación. Mantiene en memoria un margen de hasta 440 ms antes del habla y transmite cada turno detectado, de hasta un minuto, a Jarvis para transcribirlo con OpenAI. Las voces cercanas también pueden activar comandos. En ambientes con ruido o eco, usa audífonos o el micrófono manual. El control del altavoz silencia las respuestas. Para apagar el micrófono usa **Finalizar**.

La síntesis de voz en manos libres se recibe por bloques de audio PCM mono de 24 kHz. Se usan las mismas credenciales e integraciones de la web. La captura requiere HTTPS, acceso al micrófono, Web Audio y WebAssembly. El botón de voz manual sigue disponible en los navegadores compatibles con MediaRecorder.

## Conversación y datos

El asistente conserva hasta ocho intercambios recientes por sesión en la memoria del proceso. El texto se acorta a 800 caracteres por mensaje y 1600 por respuesta. Tras 30 minutos sin actividad la sesión vence en el servidor. Un reinicio también requiere entrar de nuevo. Usa el candado para salir cuando dejes el dispositivo. Las pestañas del mismo navegador comparten sesión. Los Atajos con la misma clave comparten su propio contexto.

**Nueva conversación** limpia el contexto de la sesión. **Memoria** permite añadir y eliminar recuerdos persistentes. Al borrar un recuerdo se limpia el contexto de todas las sesiones. Recarga las otras pestañas para actualizar lo que muestran. El asistente selecciona recuerdos por palabras relevantes y puede incluir hasta tres preferencias aunque la frase sea diferente. No guardes contraseñas aquí. Los datos de memoria se almacenan en JSON sin cifrado propio.

Los mensajes, el contexto y los recuerdos seleccionados pueden enviarse a OpenAI. Los resúmenes pueden incluir datos de tus servicios conectados. El audio también se procesa con OpenAI. El modo silencioso desactiva la voz de respuesta y deja Spotify pendiente de un toque explícito al terminar una rutina. Para abrir Maps toca el enlace de la respuesta. En Atajos envía el `accion_id` recibido a `POST /accion-despues` como JSON tras leer el resumen, solo cuando exista. El identificador dura cinco minutos y se usa una vez.

## Preferencias de la versión 3.1

En **Memoria** puedes ajustar el tono de las conversaciones y el resumen matutino, cambiar el filtro de LinkedIn y revisar o borrar cada regla. También puedes guardar preferencias por voz o por escrito. Prueba estas frases.

- «Usa un tono ingenioso», «Prefiero respuestas breves» o «¿Qué preferencias tengo?».
- «Cuando esté manejando, dame respuestas cortas». Se aplica al iniciar el modo de conducción desde CarPlay. «Ya no estoy manejando» desactiva el modo durante esa sesión.
- «Los viernes prefiero escuchar rock». «Pon mi música favorita» usa el gusto del día de la semana en hora de Ciudad de México o, en su defecto, el general.
- «Ignora los correos de avisos@example.com», «Prioriza los correos de Ana Pérez» o «Vuelve a mostrar los correos de avisos@example.com».

Una nueva regla para el mismo ajuste sustituye a la anterior. Los gustos generales sirven de contexto para las respuestas. Las reglas de correo se aplican a los mensajes recuperados y pueden usar nombres, direcciones o dominios. Una dirección completa ayuda a distinguir a personas con el mismo nombre.

## Lectura de correos

Jarvis omite los avisos de LinkedIn en las consultas habituales. Para consultarlos, pide «¿Qué correos me llegaron de LinkedIn?». Este filtro solo afecta a lo que presenta Jarvis y deja intactos los mensajes en Gmail.

Los listados de Gmail muestran asunto, remitente y vista previa. **Ver mensaje** permite leer el texto adicional disponible sin abrir imágenes ni archivos adjuntos. Se ordenan localmente por urgencia, prioridad del remitente y etiquetas de Gmail. Los asuntos urgentes e importantes se leen en orden. Los informativos solo aparecen en pantalla. Las reglas dependen del asunto, nombre, dirección y etiquetas de cada mensaje y pueden equivocarse. El resumen matutino usa solo conteos de hasta ocho correos recientes sin leer de las últimas 24 horas. Para que un Atajo de iPhone use la misma lectura, selecciona `texto_voz` al dictar la respuesta de `/comando` o `/audio`. Usa `resultado` para mostrarla en pantalla.

«Léeme completo el segundo» recupera el mensaje en la posición indicada de la última lista. «Prepara una respuesta para el primero» genera un borrador para copiar y revisar en pantalla. Gmail sigue en modo de solo lectura. Se envían a OpenAI el texto solicitado para la síntesis de voz o, para el borrador, el remitente, asunto, hasta 16 000 caracteres de ese correo y tu petición. El historial web excluye los cuerpos y borradores. Los identificadores de la lista son temporales y se descartan al borrar la conversación, salir o caducar la sesión.

## Comprobaciones

Ejecuta desde la raíz en un entorno de pruebas sin claves reales.

```sh
python -m pip install -r requirements.txt httpx
python -m unittest discover -s tests -v
node --test tests/voice.test.cjs
```

Las pruebas sustituyen los proveedores externos. Antes de pasar a producción, comprueba en tu iPhone los permisos de audio, la reproducción en Safari, las cuentas OAuth y el Atajo de CarPlay. La demo HTML independiente usa ejemplos y solo conserva recuerdos mientras la página está abierta.
