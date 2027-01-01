# BB-8 v2.6 · Optimización de recursos
Para la comparación controlada entre v2.5 y v2.6, sigue ESTUDIO.md. El medidor habitual de este README usa la cámara real y sirve de comprobación adicional.
Base: v2.5. Solo simulación, incluso si queda una configuración antigua de banco. Se conserva el software, los modelos, la memoria visual y las notas locales. No se requieren descargas ni dependencias nuevas. ARM64 pendiente de verificar.
## BB-8 v2.6 · Ensayo en simulación

En GitHub crea v2.6 desde v2.5. Sube los 78 archivos en la raíz y conserva .gitignore. Usa el instalador descrito más abajo desde una copia limpia de v2.5.

Tras el arranque deja el panel activo con el vídeo pausado. Mantén el mismo perfil de energía que en la prueba anterior. Desde ~/pato ejecuta

```bash
~/monitor/venv/bin/python medir_v26.py --camara
```

El ensayo valida simulación, servicio activo y ausencia de emergencia. Si termina la espera sin preguntas, consulta el motivo. Para medir en las condiciones actuales, añade --sin-espera. Comparte el ZIP de métricas que indica el programa. El resultado depende del equipo y del contexto. Mantén desactivados los motores reales.

### Cambios

- La protección, la escucha y la visión se mantienen activas. Tras inicializar YOLO, se da prioridad a los modelos durante un máximo de 70 s antes de iniciar la preparación opcional de voz, con presupuesto de 25 s. Las tareas de estudio y profundidad se habilitan después. La fase normal permite reintentos de Qwen si faltó margen. No se garantiza que los modelos estén preparados al cambiar de fase.
- La cuadrícula 8×6 compara brillo con el último análisis. Un cambio fuerte en una zona acelera la revisión. Con imagen tranquila en simulación y sin personas detectadas ni navegación, se espacian los intentos hasta 560 ms, con renovación anticipada por antigüedad. En preparación se alternan imágenes ligeras y completas. Sólo una detección completa y reciente puede habilitar movimiento simulado. Los cambios sutiles pueden pasar inadvertidos hasta la renovación. BB8_ZONAS=0 desactiva la cuadrícula.
- Con margen continuo de cinco segundos, el gestor puede recuperar dos hilos durante la conversación. Limita la promoción anticipada a una vez cada 90 s por modelo. Conserva los bloqueos y la recuperación previa tras reposo. BB8_RECUPERAR_SESION=0 desactiva la promoción anticipada.
- El CSV incluye fase25, zonas25, ligera25, completas25 y cpu_ollama_pid. Este último muestra el consumo normalizado por PID del árbol de Ollama. Identifica procesos, no el modelo ni la causa de su actividad. Contrasta las filas de observación con el intervalo de ensayo.json, los cambios de hilos, la edad de visión, los ciclos locales omitidos y primer_texto_ms. La sonda sigue sin medir una Pico real.

## Base de v2.5

En el ensayo aislado de Qwen 1.5B con la misma pregunta y 12 tokens, las ocho peticiones a dos hilos fijos promediaron 849 ms y las ocho alternas 5409 ms, excluyendo un calentamiento por bloque. Incluso las cuatro vueltas a dos hilos promediaron 4354 ms. El CSV no separa generación de otros gastos de transporte. La comparación no predice la latencia de voz.

Con BB8_SESION_ESTABLE=1 y BB8_HILOS_ESTABLES=1 se intenta conservar el número de hilos por modelo de texto, hasta dos y dentro de los límites anteriores. Si el perfil de protección está activo tras usar dos hilos, una conversación puede esperar hasta 1,2 s para recuperarse sin bloquear la parada. En condiciones críticas no espera. Si debe usar un hilo, continúa con uno hasta pasar 45 s sin una petición completada por ese modelo. Esto puede reducir la velocidad de generación en conversaciones largas. BB8_SESION_ESTABLE=0 recupera el criterio de la v2.5. La visión ligera automática también considera el margen local en escenas estables, sólo en simulación y sin prioridad de movimiento.

Compara con la v2.5 bajo el mismo perfil de energía y carga de cámara. En el ZIP de resultados revisa ia_eventos, en particular cambio_hilos, perfil_hilos, espera_perfil_ms, carga_ms, prompt_ms y primer_texto_ms. El resumen por consola usa el intervalo de la medición para los eventos de IA. La sonda sigue siendo local, sin enlace con la Pico. Las pruebas del programa usan dobles y simulaciones. El rendimiento de esta versión debe medirse en el Beelink.

## BB-8 v2.6 · Guía de la prueba

Conserva el Beelink en el mismo perfil de energía de las pruebas anteriores. Mantén el servicio en simulación. El panel sigue siendo local. La Pico 2 W todavía no está conectada.

1. Deja que termine la preparación de Qwen 1.5B y 3B. El panel enseña por separado cada prefijo. La reserva espera los tres modelos, incluido el visual, antes de preparar el texto. Una petición sintética de un token por modelo se descarta sin hablar ni guardar mensajes. Ollama decide qué parte reutilizará. Los fallos tienen espera y un máximo de tres intentos por residencia. BB8_PREFIJO_3B=0 desactiva sólo el segundo. BB8_PREFIJO=0 omite ambos. BB8_COMPACTO=0 recupera el mensaje de sistema natural anterior.
2. Para comparar con la sesión anterior sin JPEG, cierra la vista de cámara y ejecuta ~/monitor/venv/bin/python medir_v26.py. Espera hasta tres minutos por la preparación, sin enviar preguntas durante la espera. Si agota el plazo revisa el bloqueo. --sin-espera permite medir el estado actual.
3. Repite con ~/monitor/venv/bin/python medir_v26.py --camara, sin abrir otra cámara web. El medidor pide hasta dos JPEG por segundo al panel local y los descarta. El ZIP incluye cinco CSV y ensayo.json con intervalo y contadores. El archivo de rendimiento cubre la sesión del servicio, incluso si contiene una prueba anterior. Filtra utc_epoch entre inicio_epoch y fin_epoch para aislar cada pasada. El historial y las cachés cambian entre pruebas. Para comparar con más rigor, repite invirtiendo el orden y con sesiones equivalentes.
4. Compara los tiempos de carga, contexto, primer texto y primer audio. El cambio entre modelos usa preguntas diferentes. ia_cambio_hilos compara con la última operación correcta del mismo modelo. Un cambio junto a una carga lenta es una pista, no demuestra causalidad. Las instrucciones detalladas conservan la ruta 3B. La caché nueva de conversiones sólo acepta unidades fijas y números enteros. Las preguntas abiertas siguen llegando a la IA.

### Margen para la Pico 2 W

El hilo de prueba se despierta cada 50 ms sin transmitir órdenes. Se calcula el retraso p95 y máximo de hasta 200 muestras. local_omitidos cuenta los periodos completos perdidos desde el comienzo del servicio. Una muestra con un periodo perdido o tres retrasos consecutivos mayores de 15 ms activan una alerta. La actividad secundaria se frena con presión de CPU, temperatura, RAM o retrasos. Se limita la codificación JPEG, se posponen tareas y se reduce el presupuesto de nuevas inferencias si falta margen crítico. El gestor optimizado limita a dos hilos las peticiones a los modelos previstos. La recuperación de hilos exige tres segundos de margen tras presión térmica o de CPU. Las protecciones de movimiento y la parada permanecen independientes.

El planificador estima al menos 3 GiB de RAM disponible tras cada precarga de pesos y conserva el límite porcentual previo. Esto no reserva memoria ni núcleos del sistema. El retraso medido es local. Cuando exista transporte real habrá que medir retardo de ida y vuelta, pérdidas, caducidad de órdenes y parada autónoma por falta de latidos desde la propia Pico antes de activar motores.

Crea la rama v2.6 a partir de v2.5 en GitHub. Sube los 78 archivos extraídos a la raíz. Conserva .gitignore. Revisa cambios locales con git status --short --branch. No subas modelos, memoria, fotos, configuración privada ni CSV.
En el Beelink, desde v2.5:

```bash
cd ~/pato
git fetch origin
git branch -a
```

Si aparece origin/v2.6 y el árbol está limpio:
```bash
git show origin/v2.6:desplegar_alpha.sh | bash
```
Comprueba primero la rama remota, ejecuta las pruebas en un directorio temporal, detiene pato, cambia a la nueva rama y verifica el panel local sin autenticación. Si falla, intenta volver a v2.5. Es un script local para branches limpias. No incluye instalación de paquetes. Con configuración HTTP protegida, usa el método manual.

```bash
cd ~/pato && git fetch origin &&
git rev-parse --verify origin/v2.6 &&
sudo systemctl stop pato &&
git switch v2.6 &&
git pull --ff-only origin v2.6 &&
~/monitor/venv/bin/python verificar_version.py &&
sudo systemctl start pato
```

Si falla un comando, revisa su salida. Para regresar a la versión anterior:
```bash
sudo systemctl stop pato && git switch v2.5 &&
~/monitor/venv/bin/python verificar_version.py && sudo systemctl start pato
```
CMD Windows: ssh -N -L 5001:127.0.0.1:5000 robot001@192.168.1.140. Mantén abierto y abre http://127.0.0.1:5001. Ctrl+F5.

## Detalles de configuración
## Reserva de modelos de la v2.6

Usa la instalación normal de Ollama en 127.0.0.1:11434. El panel Memoria y modelos y el comando ollama ps indican qué modelos están en memoria. Tras iniciar, deja el robot unos minutos sin peticiones, activo y con visión reciente. Espera la confirmación del prefijo en el panel. Las mediciones no descargan pesos. Si falta un modelo, comprueba los nombres exactos con ollama list.

El orden es qwen2.5:1.5b, qwen2.5:3b y qwen3-vl:2b-instruct. Se consulta /api/tags cada minuto y /api/ps cada cinco segundos. Una petición vacía a /api/chat prepara el modelo sin generar una conversación ni enviar fotos. El primer contexto y las imágenes todavía necesitan procesamiento. Se comprueba la residencia real tras la petición. El gestor solicita keep_alive de 30 minutos con margen y vuelve a comprobar si hace falta precargar tras caducar. Ollama decide qué cabe. No se modifican sus límites globales. La reserva no es exclusiva ni garantiza RAM física.

Se esperan tres comprobaciones seguidas con CPU menor del 65 %, media inferior al 60 %, temperatura medida inferior a 70 °C, sin movimiento ni emergencia, con visión fresca y voz libre. La estimación requiere dejar al menos 3 GiB y 27 % de RAM libres tras sumar 1,2 veces el tamaño local y 768 MiB. Es una estimación, no una cuota dura. El gestor conserva la cancelación, descarga de modelos usados bajo presión y límites previos de recursos. Las preguntas tienen preferencia sobre las cargas. Se reintenta tras 15 a 300 s, y se pausa cinco minutos si parece que un modelo expulsó a otro. Con modelos externos residentes se espera. Cerrar la petición no garantiza que Ollama cese el trabajo al instante.

Opciones del proceso:
- BB8_PRECARGA_QWEN=0 desactiva todo el ciclo de precarga. BB8_PRECARGA_PRESENCIA=0 la inhibe ante personas.
- BB8_TTL_RESIDENTE=30m fija el plazo solicitado. BB8_OLLAMA_TTL_TEXTO explícito prevalece. BB8_RESERVA_MODELOS=0 recupera los plazos anteriores para consultas, independientemente de la precarga.
- BB8_HILOS_ESTABLES=1 intenta conservar dos hilos por defecto para precarga y conversación. Bajo presión sostenida, temperatura, RAM, movimiento o visión antigua vuelve a la política protectora anterior. BB8_HILOS_ESTABLES=0 recupera la selección adaptativa. El estudio de fondo sigue con presupuesto reducido.
- Se limita la codificación JPEG con alta carga y se permite anticipar una primera cláusula antes de conectores en frases largas. El anticipo depende de la puntuación, la carga y la visión. No equivale al inicio acústico.

medir_v26.py conserva los 20 ensayos más tres preguntas de cambio y cinco CSV. Muestra automáticamente la comparación con el último ZIP v2.5 de la misma carpeta si existe. Para comparar manualmente, ejecuta ~/monitor/venv/bin/python comparar_v21.py anterior.zip nuevo.zip con los nombres reales. Incluye recortes y los señala por separado. Una carga de al menos 500 ms es una señal de posible recarga, no una prueba. Revisa reserva_residentes, reserva_estado, reserva_hilos y reserva_ram_libre en la telemetría.

Ensayo adicional opcional, solo si quieres aislar los hilos tras el ensayo normal, sin usar el robot ni otros clientes Ollama. Cambia temporalmente el estado de la caché. Se ejecuta en una subshell que intenta restaurar el servicio al salir. No mide la carga de cámara ni reproduce sonido.

```bash
cd ~/pato
( sudo systemctl stop pato && { trap 'sudo systemctl start pato' EXIT; ~/monitor/venv/bin/python comparar_v21.py --hilos; } )
```

Usa dos hilos constantes frente a alternancia 1/2 en orden ABBA, idéntico texto y modelo, cuatro peticiones medidas por bloque más una de calentamiento excluida. El CSV hilos_v21 se genera aparte. Comprueba systemctl is-active pato al terminar, especialmente si se pierde la conexión.

El panel está en panel.html y debe quedar junto a app.py. Se sirve desde Flask. Tras actualizar, recarga con Ctrl + F5. La salida de voz predeterminada del panel pasa al navegador, con opción de elegir Beelink o ambos. Pausar vídeo solo detiene la vista previa del panel. La detección sigue activa. Los gráficos muestran hasta 60 muestras del navegador. La sección Rendimiento permite descargar la sesión.

### Conversación y recursos
- BB8_MEMORIA_V2=1 selecciona el último turno para referencias breves conocidas, con un turno de anclaje si hay una cadena de pronombres. No modifica la ventana de 32 intercambios. En preguntas ambiguas puede equivocarse de referente. Con 0 se recupera la política de v1.3.
- BB8_PAUSA_NATURAL=1 permite adelantar la primera cláusula antes de algunas conjunciones. Mantiene el límite de cuatro bloques y los criterios previos de carga. Puede haber pausas o una frase incompleta al cancelar. No se garantiza anticipo en una sola frase.
- BB8_AUDIO_RAM=1 reutiliza WAV de texto idéntico durante diez minutos en este proceso. Puede contener voz sintetizada con información privada. No conserva el micrófono en caché ni exporta estos audios. Presupuesto máximo de 512 entradas y 256 MiB o 5 % de la memoria disponible, lo que sea menor. Se vacía desde el 60 % de RAM usada, al quedar 2 GiB o menos disponibles o al desactivar el robot. En Memoria y modelos puedes vaciar esta caché manualmente. Desactivar con 0. Las cachés numérica y fija son independientes. No se reutilizan decisiones, órdenes ni detecciones.
- Los ajustes son variables del servicio. El fichero de ejemplo no se carga automáticamente. Ninguna extensión descarga pesos al arrancar.

### Extensiones opcionales
El núcleo sigue usando Vosk, Piper, YOLO, OpenCV, Qwen y Ollama. ByteTrack y profundidad ONNX conservan sus ajustes. Para el primer ensayo deja las extensiones nuevas apagadas.
- BB8_SILERO=1 requiere que el módulo silero_vad con load_silero_vad y pesos locales ya funcione en el entorno. Muestra el máximo de probabilidad de voz por ventana. No sustituye a Vosk.
- BB8_YAMNET_ONNX=/ruta/modelo.onnx requiere onnxruntime, un modelo con una entrada float32 de 16000 muestras mono a 16 kHz, forma [16000] o [1,16000], primera salida de puntuaciones por clase y /ruta/modelo.onnx.txt con una etiqueta por línea. Otros formatos requieren conversión externa.
- Ambos son adaptadores experimentales sin pesos adjuntos. La captura se comparte con Vosk. El análisis adicional se omite con carga, reproducción local, movimiento o falta de margen. Las etiquetas no autorizan acciones. Revisar Atención en el panel para ver disponibilidad. No se han comprobado estos modelos reales ni la arquitectura Jetson.
- Para reproducir la prueba de la brújula, ejecuta medir_v26.py sin otra conversación en marcha y con la pestaña visible. Compara turnos, prompt_ms, primer_texto_ms y primer_wav_cliente_ms. El adelanto mide la distancia al fin del flujo local, no el sonido físico. Si no aumentan las codificaciones JPEG, no asumas que se midió la carga de vídeo.
## Cambios de v1.3

En el panel elige Navegador, voz humana y Empezar a hablar por frases. Solicita dos frases. La primera puede sonar durante la generación de la segunda. Se usa NDJSON por POST /voz con flujo y anticipar en true. Los clientes anteriores siguen recibiendo JSON. Si el navegador no admite TextDecoderStream, desmarca el anticipo. El audio anticipado ya escuchado no se puede retirar si falla el resto. Con CPU de 85 % o superior, visión antigua o movimiento, puede llegar un solo bloque. Parar cancela el turno. El flujo de navegador no reproduce en el Beelink.

BB8_CACHE_NUMEROS=1 guarda en RAM WAV de uno a tres dígitos, hasta 128 entradas y 8 MiB en total, además de las frases fijas. Se vacía al 70 % y vuelve a admitir entradas por debajo del 60 %. Desactivar con 0. No se almacenan preguntas ni respuestas generadas en esa caché. Los campos rend_wav cuentan exclusivamente esta caché adicional.

BB8_YOLO_LIGERO=auto permite 352 solo con CPU de al menos 85 % y media de al menos 75 %, en las condiciones de foco de v1.2. Con reparto activo y CPU instantánea o media desde 82 % se limita la codificación JPEG a 2 Hz en simulación. Para comparar, conserva la misma iluminación, escena, perfil de energía y panel con cámara en ambas rondas.

medir_v26.py conserva las 18 preguntas anteriores sin anticipar y añade dos consultas por flujo sobre una brújula. El cuarto fichero flujo_v26 mide llegada del primer WAV al cliente local y fin del flujo, sin medir altavoces. Se marca recortada cuando Ollama informa de límite de tokens. El resumen excluye recortes y errores, por lo que hay que comparar también las tasas de finalización. Las mediciones no puntúan la calidad de la respuesta. El ensayo cambia el historial y el modo de voz. No se envían audios ni conversaciones en el ZIP de métricas.
## Novedades v1.2

El filtro BB8_FILTRO_TEMA=1 excluye expresiones de formato al puntuar recuerdos sin modificar la pregunta, y trata «para qué sirve un...» como independiente si no aparecen referencias. Se mantiene la ventana de 32 turnos. El filtro es léxico: puede omitir un recuerdo pertinente o incluir otro innecesario. Para comparar, BB8_FILTRO_TEMA=0 usa el selector v1.1. El modo v08 se conserva.
Los campos turnos_base, turnos y ahorro_caracteres comparan caracteres de historial frente a la selección anterior sobre el mismo historial. Un valor negativo indica que se añadió información para seguimiento. No son tokens ni milisegundos. La métrica prompt_tokens procede de Ollama.
BB8_PRECARGA_PRESENCIA=1 permite preparar los tres modelos con una persona a la vista si no hay conversación, movimiento ni presión, sin habilitar el estudio de fondo con personas. Con 0 se recupera el criterio de presencia anterior. La preparación aún puede no completarse.
La caché de frases públicas evita esperar al proceso Piper si ya hay WAV. Las mediciones voz_espera_ms y voz_sintesis_ms corresponden al primer bloque: espera del cerrojo y síntesis residente (incluido posible inicio y comunicación). No equivalen al tiempo acústico. Los cálculos repetidos pueden reutilizar el audio numérico.
BB8_YOLO_LIGERO=0 mantiene 416. El valor 1 permite 352 en foco de texto con escena estable en simulación. Puede reducir precisión. Una captura ligera no permite autorizar movimiento. Sin acceso a motores físicos.

## Ensayo recomendado en un comando

Deja arrancar el servicio unos 60 s y conserva las condiciones de la prueba anterior. Desde ~/pato ejecuta:

```bash
~/monitor/venv/bin/python medir_v26.py
```

Usa el panel local sin contraseña y telemetría activa. Envía 23 mensajes de ensayo al historial de la sesión, cambia el modo a humano y recibe audio sin reproducirlo. Evita otras peticiones. El script imprime un comando scp para CMD de Windows. Ejecuta ese comando fuera del SSH. Si cambia la IP, actualízala. Comparte solo el ZIP BB8_metricas_v26_*.zip. Incluye los cuatro CSV de latencia y la telemetría de toda la sesión. No incluye notas, chats ni imágenes. Los nombres de las preguntas aparecen como categorías. Si la telemetría falla, conserva los CSV generados. El método por separado sigue disponible abajo.

## Reparto
BB8_REPARTO=1 (predeterminado): durante inferencia conversacional de Qwen en simulación, sin movimiento ni emergencia y con visión reciente, el perfil de escena estable espera hasta 240 ms entre operaciones con renovación máxima de intento de 500 ms y reserva adaptativa de seguridad. JPEG a 4 Hz en ese foco. Con cambios en escena o sin datos válidos se usa el ritmo anterior. Las escrituras de memoria y asociaciones visuales se aplazan a futuras capturas; las detecciones, obstáculos y supervisor continúan. Puede perderse una oportunidad transitoria de aprendizaje. No se aumenta el límite de 800 ms de visión; no se garantiza que cada inferencia acabe en plazo. Se mantiene la política de 1–2 hilos de Ollama y la recuperación de OP1, sin cambiar pools de Torch durante inferencias. No hay cuotas duras.
BB8_REPARTO=0 restaura la política visual anterior. La caída de rendimiento del robot integrado no se atribuye de forma causal a YOLO con el benchmark aislado.

## Preparación
Piper: primeras frases habituales preparadas antes; reintentos acotados y cancelación ante conversación, situación incompatible o presión de RAM/temperatura. La caché dinámica puede incluir frases privadas durante diez minutos. Se conserva voz progresiva local; el navegador puede recibir cada frase por separado. No se modifica la síntesis ni se garantiza latencia acústica.
Las variables se aplican si se exportan al proceso o al override systemd. config.env.example no se carga automáticamente.

## Mediciones
Con pato activo en simulación y sin otras peticiones, espera unos 30–60 s. Evalúa el estado de precarga y la caché en el panel. Registra ambos si aún siguen pendientes. Ejecuta:
```bash
cd ~/pato
~/monitor/venv/bin/python medir_500ms.py
~/monitor/venv/bin/python medir_v11.py
python3 monitor.py --exportar --salida "rendimiento_v26_$(date +%H%M%S).csv"
```
medir_500ms conserva el benchmark anterior. medir_v11 hace cuatro preguntas abiertas distintas en dos rondas (segunda repite), sin movimiento ni sonido reproducido; añade turnos de prueba al historial. Captura identificadores de IA, primer texto, carga, tokens, generación y latencia HTTP con audio. Puede marcar inválido si una consulta no pasa por Qwen o se solapa con otra. No prueba salida acústica ni calidad automática. Resultados comparacion_integrada_*.csv.
En CMD Windows:
```cmd
scp robot001@192.168.1.140:~/pato/latencia_*.csv "%USERPROFILE%\Downloads"
scp robot001@192.168.1.140:~/pato/comparacion_integrada_*.csv "%USERPROFILE%\Downloads"
scp robot001@192.168.1.140:~/pato/rendimiento_v26_*.csv "%USERPROFILE%\Downloads"
```
rend_*_n, *_wall_ms y *_hilo_ms son contadores acumulados: llamadas, tiempo real transcurrido y CPU del hilo llamante. yolo es subconjunto de vision; no sumarlos. No incluyen CPU de workers nativos; las métricas de los árboles de proceso siguen en cpu_robot y cpu_ollama. audio mide clasificación de nivel; vosk mide AcceptWaveform (no todo el pipeline). memoria mide recordar y relacionar; JPEG mide codificaciones efectivas. rend_aplazadas cuenta ciclos con aprendizaje aplazado. Registra precarga, foco y tamaño de caché. Los eventos ia de precarga prioridad 30 deben excluirse de las estadísticas de conversación.
Para aislar el efecto del reparto/precarga: con pato detenido, ejecuta BB8_REPARTO=0 BB8_PRECARGA_QWEN=0 ~/monitor/venv/bin/python app.py en terminal separada; realiza el mismo ensayo bajo idénticas condiciones, luego Ctrl+C y sudo systemctl start pato. También puedes habilitarlos por separado. Las funciones de audio y memoria anteriores se conservan.

## Comparación Ollama vs llama.cpp
La prueba aislada anterior (10 consultas válidas por motor, 2 hilos, mismos pesos, 2 rondas) obtuvo 2.716 vs 2.712 s medios, 16.14 vs 16.06 tokens/s, RAM del sistema 27.52 vs 24.87 %. Textos idénticos dentro del ensayo. Ollama sigue como motor. Repite con el orden inverso si deseas comprobar el sesgo: con pato detenido y Ollama activo, ~/monitor/venv/bin/python comparar_motores.py --orden llama --rondas 2. Reinicia pato al terminar. No requiere recompilar si ya está instalado. No elimina modelos ni instala otro motor en producción.

## Limitaciones
321 pruebas locales, sintaxis JS y shell. Pruebas mediante dobles, no con Beelink, Jetson, cámara, Piper real ni robot físico. No se garantiza una mejora medible. La simulación obligatoria continúa. Las prestaciones de ByteTrack y profundidad siguen opcionales. Notas SQLite hasta 20, guardadas explícitamente (no inyectadas en contexto). Saludos de llegada en el panel si se habilitan. Se mantienen los anteriores controles de seguridad.
