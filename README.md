# BB-8 v0.11 | Optimización de voz local

Sube los 39 archivos extraídos a la raíz de v0.11, reemplazando los anteriores de esa misma rama. Conserva .gitignore, modelos y memoria. No hace falta reinstalar dependencias. En la terminal SSH del Beelink revisa git status --short y conserva cualquier cambio local. Con el servicio pato en simulación:

```bash
cd ~/pato && git fetch origin && git rev-parse --verify origin/v0.11 &&
sudo systemctl stop pato && git switch v0.11 && git pull --ff-only origin v0.11 &&
~/monitor/venv/bin/python verificar_version.py && sudo systemctl start pato
```

Si falla, detente y lee el mensaje. Para volver a v0.10 detén pato, cambia con git switch v0.10, verifica e inicia el servicio. En otro CMD de Windows mantén abierto ssh -N -L 5001:127.0.0.1:5000 robot001@192.168.1.140 si esa sigue siendo su IP. Entra en http://127.0.0.1:5001 y pulsa Ctrl+F5.

## Objetivo de 500 ms

El perfil natural reconoce algunas fórmulas sociales exactas más. Se reutiliza Piper en un proceso local cancelable. Si la API de Python no está disponible se intenta la CLI anterior. Las nueve frases de la lista FIJAS pueden precalcularse al arrancar en simulación, con recursos disponibles. Solo se guardan esos audios en RAM, hasta 512000 bytes por frase. No se cachean respuestas de Qwen, imágenes, órdenes ni información de la escena. El sintetizador residente necesita RAM adicional. La precarga puede no concluir si el sistema está ocupado. Para revertir esta optimización arranca el servicio con BB8_PIPER_RAPIDO=0. BB8_PREPARAR_VOZ=0 solo desactiva la preparación anticipada. config.env.example no se carga automáticamente.

Con pato arrancado en simulación, espera unos 30 segundos y deja el panel sin actividad. Ejecuta en ~/pato:

```bash
~/monitor/venv/bin/python medir_500ms.py
```

Envía 10 mensajes predefinidos y añade esos turnos a la memoria de conversación de la sesión. Cambia la voz a humana. No mueve el robot ni reproduce los WAV. Usa la interfaz local sin contraseña del servicio predeterminado. Si hay autenticación configurada usa las pruebas manuales sin desactivar tu contraseña. El CSV latencia_*.csv se guarda en ~/pato. El objetivo se evalúa sobre HTTP local hasta recibir el audio completo, sin SSH, navegador ni altavoces. Cada fila es una consulta. Comprueba por separado la primera ronda y la segunda. Evita otras preguntas simultáneas. Guarda la telemetría antes de reiniciar si quieres conservar la sesión por separado.

En el CSV de telemetría, voz_respuesta_ms es el tiempo hasta terminar el texto, voz_wav_ms hasta el primer bloque sintetizado y voz_motor puede ser cache, residente, cli o pitidos. Para Windows, selecciona Este navegador y escribe Hola sin invocación. Inicio en navegador mide hasta el primer evento playing, incluida la espera manual si se bloqueó la reproducción. No mide la salida acústica. No hay promesa de 500 ms para texto generado, voz por micrófono o preguntas de visión. Pruebas automáticas con Piper simulado, sin medir Beelink, Jetson, cámara ni robot.

## Prueba de sonido

En Conversación selecciona Este navegador y pulsa Probar sonido, con el volumen bajo. Prueba primero Sonido robot y después Voz humana. El botón utiliza un mensaje fijo sin Qwen. Si el navegador bloquea el inicio automático, pulsa reproducir en el control. Prueba también Beelink y Ambos para comprobar la salida física. Si se oyen pitidos pero falla la voz, revisa Piper, el fichero de voz y journalctl -u pato -n 50 --no-pager.

El destino solo se aplica a la prueba y las respuestas escritas normales enviadas desde esa pestaña. Para probar escribe sin decir BB-8 al principio. La palabra de activación, los avisos autónomos, las órdenes de movimiento y el micrófono siguen la ruta local previa. El micrófono es el del Beelink. El audio del navegador se entrega en la respuesta HTTP sin almacenamiento permanente en el servidor (máximo 8 MiB WAV por petición). Usa el túnel SSH. Evita el eco con auriculares. El botón Parar / cancelar detiene la reproducción de esa pestaña y solicita la parada general del servicio. No es una parada física de emergencia.

Beelink sigue siendo la salida predeterminada. En Este navegador se sintetiza toda la respuesta y se reproduce en Windows al recibirla. En Ambos suena primero en el Beelink y después en el navegador. La reproducción por frases se permite en simulación local con visión reciente y sin movimiento. La decisión al inicio del turno se aplaza a voz completa si CPU >=85 %, visión ausente o edad >=650 ms. No impone cuotas duras. El umbral de seguridad de movimiento no cambia. El proceso de Piper recibe menor prioridad si está disponible nice. Puede aumentar la latencia. El estudio visual automático admite hasta 60 s por consulta y tras agotar el tiempo aplica pausas crecientes de 2 a 15 minutos. Puede reducir la cantidad de objetos estudiados. Las preguntas visuales directas conservan su propio plazo.

Telemetría incluye voz_destino y voz_criterio. voz_aplay_ms solo existe para el reproductor local. En navegador, estado ok confirma que se preparó el audio, no que se oyera. Los tiempos no incluyen reproducción en Windows. Para comparar, repite la misma pregunta de tres frases en Beelink con anticipo activado y desactivado. Revisa voz_progresivo y voz_bloques para saber qué ocurrió. No se ha comprobado el hardware ni medido mejoras del rendimiento en esta entrega.


## Referencia de v0.10 para voz local
## Qué probar

Accede a http://localhost:5000 con el túnel SSH. Refresca la página. El panel selecciona voz humana por defecto. El selector de pitidos sigue disponible. El nuevo control Empezar a hablar por frases se aplica a mensajes escritos de conversación, sin cambiar el perfil lingüístico. La activación por palabra usa la configuración del proceso. Usa el botón Parar / cancelar para interrumpir. También cancela planes y solicita detener el movimiento. No es una parada física de emergencia. Mientras suena voz se descarta la entrada del micrófono para evitar eco, incluso durante pausas entre bloques. No se ofrece interrupción por voz a mitad de reproducción.

1. Calienta con una pregunta breve. Mantén el perfil de energía y la misma escena. Selecciona Voz humana.
2. Prueba con la casilla activada y desactivada, alternando el orden en una segunda ronda. Espera al final de cada turno.
   - Explica en tres frases cortas la diferencia entre inteligencia artificial y robótica.
   - Cuéntame en tres frases qué harías en una estación espacial.
   - ¿Por qué un robot necesita sensores? Responde en una frase.
3. En una prueba separada cancela una respuesta larga desde el panel mientras habla. Comprueba que no vuelve a sonar el resto y que acepta la siguiente pregunta.
4. Anota pausas, palabras cortadas o repetidas y fallos de memoria. Descarga el CSV desde Telemetría tras esperar dos segundos. El registro no incluye las palabras de la conversación.

Las columnas voz_id, voz_modo, voz_progresivo, voz_estado, voz_bloques, voz_frase_ms, voz_aplay_ms y voz_total_ms se actualizan por muestreo. Agrupa por sesión y voz_id, usando la última fila de cada turno. No confundas voz_id con ia_id. Pueden perderse turnos entre muestras. Los tiempos cuentan desde el inicio del turno de respuesta, excluyen la captura de voz y el reconocimiento. voz_frase_ms indica el envío del primer bloque al sintetizador. voz_aplay_ms mide el lanzamiento del reproductor, no la emisión física por el altavoz. Comprueba voz_estado por si falla el dispositivo. voz_total_ms incluye generación y reproducción, sin la pausa final contra eco. El texto web se muestra al terminar. Las respuestas locales y visuales se reproducen completas.

## Ajustes y límites

BB8_VOZ_PROGRESIVA=0 desactiva el anticipo para todo el proceso. BB8_DIALOGO=natural es el perfil nuevo. Para replicar la política anterior usa BB8_DIALOGO=adaptativo y BB8_VOZ_PROGRESIVA=0. Estas variables se pasan al proceso o al servicio. config.env.example es una plantilla, no se carga automáticamente.

El texto conversacional de Qwen se divide por puntuación, con una palabra posterior para confirmar el límite. Se anticipan hasta tres bloques y se agrupa el resto. Piper se abre una vez por bloque, por lo que puede haber pausas y más carga de CPU. No se adelantan planes, pitidos ni comandos. El modo de banco queda sin anticipo. El perfil natural amplía el margen de salida en explicaciones, pide frases breves y conserva la parte completa si Ollama indica length. Puede perder detalles, equivocarse con abreviaturas o no respetar la extensión solicitada. Una frase ya reproducida no puede retirarse si la generación falla después.

Con pato detenido, evaluar_dialogo.py --real compara adaptativo y natural exclusivamente en texto. --invertir invierte el orden y --historico recupera la comparación v0.8/v0.9. No mide la voz. El comparador de motores permanece separado. Las pruebas locales utilizan dobles de prueba y procesos de ensayo. No se ha medido el rendimiento físico, el audio real ni la calidad en Beelink o Jetson.

## Referencia técnica heredada
## Qué contiene
- app.py: conserva captura, reconocimiento, memoria, relaciones, seguimiento por ropa, exploración, órdenes, voz, web y añade integración con el orquestador.
- nucleo.py: detector de situación a 5 Hz, cola priorizada (5 plan, 10 interacción, 30 aprendizaje), máximo 1 petición Ollama simultánea, cola acotada, cancelación cooperativa y medición.
- seguridad.py: compuerta de movimiento, datos caducados, parada, confirmación Pico, bloqueo de emergencia y caducidad de orden. Simulación predeterminada.
- arranque.py: supervisor, actualización Git opt-in y fast-forward en repositorio limpio, solo en simulación. No usa reset --hard ni instala automáticamente requisitos nuevos. No prueba semánticamente una actualización.
- instalar.sh, requirements.txt, medir.py: instalación, dependencias (pyserial incluido), benchmark con tiempos Ollama.
- adaptativo.py: política de visión adaptativa con histéresis y caché JPEG compartida.
- monitor.py: registro CSV y comparación de V0.2 a V0.5 sin mover el robot.
- telemetria.py: muestreo de árboles de procesos, registro rotativo y selección de sesiones.
- inferencia.py: transporte HTTP cancelable y selector de modelo por reglas.
- activar_servicio.sh: instalación opcional del servicio en simulación, sin descargar dependencias.
- test_nucleo.py, test_adaptativo.py, test_monitor.py, test_v04.py, test_v05.py, PRUEBAS.txt: pruebas sin descargar modelos ni usar hardware.
- config.env.example: variables configurables.

## Instalar sin perder lo que ya funciona
1. Guarda una copia de tu carpeta actual incluyendo fotos, formas.jsonl, relaciones.json, descripciones.json, archivos de voz y modelos. Copia estos archivos a una rama o carpeta de ensayo; no borres la memoria ni actualices main sin revisar.
2. Detén el servicio existente antes de probar: sudo systemctl stop pato
3. Usa el venv que ya tienes:
   cd /ruta/al/proyecto
   ~/monitor/venv/bin/python -m pip install -r requirements.txt
   ollama list
   ollama pull qwen2.5:1.5b
   ollama pull qwen2.5:3b
   ollama pull qwen3-vl:2b-instruct
4. Ejecuta las pruebas: python3 -m unittest -v
5. Ejecuta en simulación: BB8_MOTORES=sim ~/monitor/venv/bin/python -u app.py
6. Abre http://127.0.0.1:5000 desde el propio Beelink. Desde otro equipo, si SSH está habilitado:
   ssh -L 5000:127.0.0.1:5000 usuario@IP_DEL_BEELINK
   Abre http://localhost:5000 en el otro equipo.
   Alternativamente, en una red privada de confianza, configurar BB8_WEB_HOST=0.0.0.0 y BB8_WEB_PASSWORD con una clave robusta. HTTP sin TLS no cifra la contraseña: preferir SSH. No exponer el servidor Flask al exterior.
7. Si faltan componentes (Piper, Vosk, Ollama), revisar y ejecutar instalar.sh desde el directorio definitivo. El instalador conserva el nombre de servicio pato y requiere acceso a Internet. Para arrancar solo tras validar: sudo systemctl start pato. Consultar journalctl -u pato -f.
8. Para volver a la versión anterior, detener pato, restaurar la copia y arrancar de nuevo.

## Gestión de IA
El detector evalúa emergencia, desactivación, movimiento, conversación y observación. YOLO y Vosk siguen vivos para percepción; Piper se ejecuta bajo demanda. Qwen corto y largo se seleccionan según dificultad; Qwen VL para descripción visual y estudio. Solo se ejecuta una solicitud a Ollama a la vez. TTL de 180 s para texto o 90 s para otras interacciones si hay memoria; 0 para estudio o presión de RAM. /api/ps consulta qué modelos permanecen residentes; intenta descargar los usados por el gestor bajo presión si no hay solicitudes. Esto presupone una instancia Ollama dedicada al droide. Los pesos nunca se fusionan ni se reentrenan automáticamente.

Umbrales iniciales: RAM 85%, CPU 65% para tareas de fondo, temperatura 85 °C si el sensor existe. El fondo también exige RAM <77% (con configuración inicial), observación y imagen reciente. Son umbrales blandos de admisión, no garantías de consumo ni cuotas del SO. Los cálculos de YOLO, Ollama y Python pueden superar los límites entre muestras; el nuevo transporte intenta cerrar el socket de la petición al cancelarla; conexión inicial limitada a 3 s. El modelo en el servidor puede tardar más en liberar recursos. No cancelar procesos externos. El máximo de contexto Ollama es 2048 tokens y se solicitan 1–2 hilos según situación, configurables por entorno. Una petición activa conserva su presupuesto. Los valores no se han optimizado aún en el Beelink.

## Métricas
/estado devuelve fps de captura, vision_ms (YOLO + atributos OpenCV), inferencia_fps (inverso de ese tiempo, no rendimiento sostenido), vision_edad_ms, inferencias_sostenidas_hz (ventana de hasta 30 resultados), selector_us (solo evaluación de reglas, no incluye muestreo), memoria, CPU, temperatura y estado IA con cola, último trabajo, modelos residentes, carga_ms, tokens/s de generación y tiempo de espera/procesamiento. El panel muestra los últimos valores. No confundir latencia HTTP con latencia de inferencia.
Con el servicio detenido, medir.py usa una imagen de cámara y hace dos pruebas por tarea; reporta el tiempo total y las métricas que Ollama envía. Escribe voz.wav, no mueve motores. Registrar datos antes/después, mismo modelo, resolución, entrada y temperatura. La versión 0.5 no afirma mejoras porcentuales sin mediciones en hardware.

## Seguridad — imprescindible
El modo sim no abre el puerto serie y registra comandos. Las funciones autónomas se prueban ahí. Un modo de banco físico limitado existe para la interfaz manual, pero no activarlo hasta disponer de firmware validado con watchdog independiente y parada física que corte la potencia de los actuadores, y hasta hacer pruebas con ruedas suspendidas y sin personas cerca. No se suministró firmware Pico: no se ha verificado protocolo ni respuesta E/O. El programa solo contempla el protocolo serie USB aportado (F/B/L/R/S y ?); Wi-Fi Pico aún no está implementado. No usarlo para navegación entre personas.
La visión monocular no detecta necesariamente obstáculos desconocidos ni cubre los lados y la parte trasera; una lista vacía no garantiza espacio libre. El umbral de 0,8 s y la orden de 0,65 s son provisionales y pueden bloquear todo el movimiento si el Beelink es lento. No elevarlos para conseguir movimiento sin validar seguridad. El watchdog del host no sobrevive a un apagado, un bloqueo del SO o cable desconectado; la Pico debe detenerse aunque no reciba S. Falta integrar IMU, encoders, sensores de proximidad completos y firmware independiente. La parada del panel cancela planes/IA; se intenta interrumpir el audio activo y la cancelación Ollama no es instantánea. El rearme es explícito.
Solo tras esas verificaciones, para banco sin carga: BB8_MOTORES=banco BB8_WATCHDOG_VERIFICADO=1 BB8_PUERTO=/dev/serial/by-id/... . No se permite modo seguir/explorar físico y las órdenes por voz quedan limitadas. No se ha certificado ni probado físicamente.

## Jetson
Usar JetPack y PyTorch/torchvision compatibles con la versión concreta del sistema, en el venv antes de instalar. Probar importaciones, Vosk, Piper, cámara, y Ollama en ARM64. BB8_YOLO_DEVICE=0 permite probar CUDA cuando esté disponible; se recomienda validar y exportar a TensorRT posteriormente. No reutilizar wheels x86. Los módulos de control usan Python estándar y no dependen de CUDA.

## Límites de esta entrega
Pruebas unitarias con transporte y reloj simulados, comprobación sintáctica de los archivos. No se ejecutó el stack de cámara/voz/Ollama/Flask en este entorno (dependencias y modelos no disponibles), ni se probó en Beelink, Jetson o Pico. No hay modelos nuevos descargados: la prioridad es estabilizar el gestor antes de ampliar. Persistencia y control por color se conservan; no constituyen aprendizaje neuronal ni identificación fiable de personas. El código provisto conserva funciones experimentales que precisan validar sus tiempos, concurrencia y funcionamiento real.



## Contexto heredado de v0.6
- Identidad compacta y estable al principio del prompt, sin lista cambiante de objetos ni ejemplos repetidos. No se afirma que la caché KV siempre se reutilice: depende del motor y la secuencia de tokens.
- Memoria de 32 turnos por sesión (RAM, no se escribe conversación en el log). Se mantienen hasta 3 turnos recientes cuando hay posible seguimiento o dificultad y se recuperan hasta 2 coincidencias léxicas adicionales. En recuerdos explícitos se consideran hasta 6 recientes. Presupuesto por caracteres orientativo, no equivale a tokens. No se corta una pregunta ni una respuesta a mitad. No es memoria infalible: se pueden omitir antecedentes relevantes, especialmente pronombres ambiguos; evaluar calidad.
- Preguntas visuales directas conservan ruta YOLO/VL; una referencia física no cubierta adjunta observación si es fresca. No se cambia resolución, confianza, movimiento ni watchdog.
- Consultas exactas de saludo, identidad y funcionamiento local pueden contestarse sin llamar a Qwen; sin reglas amplias para hechos o acciones.
- Metadatos de contexto por petición (modo, caracteres, turnos incluidos y disponibles); contadores de rutas directas exactas, y métricas de prompt reales de Ollama. No se guardan textos de usuario en telemetría.
- BB8_CONTEXTO=0 reconstruye referencia V0.5 con identidad/ejemplos, escena y últimos 3 turnos generados. No coincide necesariamente con un estado conversacional anterior, probar desde sesión nueva con las mismas preguntas.
- Para un A/B manual: detener servicio; ejecutar BB8_MOTORES=sim BB8_CONTEXTO=0 ~/monitor/venv/bin/python -u app.py, repetir preguntas, exportar CSV; parar con Ctrl+C; repetir con BB8_CONTEXTO=1; después volver a iniciar servicio. Comparar por solicitud exitosa, mantener hilos y modelo iguales, excluir respuestas directas de la velocidad de inferencia pero incluirlas en experiencia de usuario. Medir también errores, exactitud contextual y preguntas que dependen de respuestas anteriores.
- No se cambia Ollama, ni se promete latencia o mejora del 20%. Se requiere prueba real en Beelink.
- Próxima versión v0.7: benchmark separado de llama.cpp, sin retirar Ollama.

## V0.7: comparación experimental de motores (no sustituye la producción)
La aplicación continúa con Ollama y todas las mejoras v0.6. Esta versión incorpora un banco de pruebas separado de texto Qwen 2.5 1.5B con llama.cpp nativo mediante servidor local C++; no integra aún el backend directo en el planificador ni migración multimodal. No se descargan modelos nuevos. No se ha compilado llama.cpp ni se ha probado Ollama real en el entorno de entrega. No hay promesa de mejora de velocidad.
Para actualizar desde v0.6: detener pato, cambiar a la rama v0.7 (crear desde GitHub, subir contenido ZIP a raíz, fetch y switch), ejecutar pruebas, iniciar pato. Puedes probar v0.6 primero o usar v0.7 para las pruebas de contexto (mismo código de contexto). No hay que reinstalar servicio.
Preparación del motor en Beelink (independiente del repositorio):
```bash
cd ~/pato
sudo systemctl stop pato
# Si faltan herramientas instala explícitamente:
sudo apt install -y cmake build-essential git
bash preparar_motor.sh
```
El script detecta el blob local de Ollama a partir de ollama show --modelfile qwen2.5:1.5b, copia el GGUF a ~/bb8-motores/modelos, verifica la cabecera y el SHA256. Puede requerir sudo para leer el archivo de la cuenta Ollama. Si no puede identificar pesos idénticos, se detiene. No se modifican los archivos de Ollama. Requiere espacio libre para copia y compilación. Descarga código fuente desde el repo oficial ggml-org/llama.cpp, registra commit y compila para la CPU local con 2 trabajos. La compilación puede tardar varios minutos o mucho más según CPU/red; no prometer completarla antes de las 02:00. No se ejecuta con sudo. Si falla, conservar v0.6/v0.7 con Ollama, enviar salida del error.
```bash
cd ~/pato
~/monitor/venv/bin/python comparar_motores.py
```
El comparador comprueba que no hay app escuchando en puerto 5000 ni otros modelos residentes en Ollama, verifica SHA256 contra el modelo instalado, descarga solo Qwen 1.5B entre fases, arranca su propio llama-server en 127.0.0.1:18081, mide ambos motores secuencialmente y detiene su propio servidor al terminar. Ollama debe seguir como servicio (no detener ollama.service). No abrir 18081 a Internet.
Condiciones: pesos idénticos, mismo prompt ChatML en bruto, 2048 tokens de contexto máximo, 2 hilos CPU, batch 128, hasta 48 tokens de salida, temperatura 0, top-k 1, semilla 42, penalización 1, mismo orden de preguntas, calentamiento separado (ronda 0). Los motores pueden aplicar diferencias de tokenización, batching, caché y runtime; verificar tokens y respuestas. En llama.cpp la métrica prompt_n puede contar sólo el sufijo procesado, cache_n se registra por separado cuando está disponible. Ollama no siempre expone cache_n. El tiempo de arranque del servidor se registra separado y no confundir con carga modelo. CPU y RAM globales muestreadas a intervalos de 0,2 s mediante psutil, no cuotas ni atribución por proceso.
El resultado comparacion_FECHA.csv incluye respuestas de las preguntas sintéticas, coste de prompt, primer texto, tokens/s, CPU y RAM. No mide audio/visión ni velocidad completa con robot activo. Ejecutar otra vez con --orden llama para controlar sesgos de calentamiento/temperatura, mismas condiciones. Usar --rondas 2 si se desea repetir. No interpretar primera fase de calentamiento como comparación de latencia estable. Si gana un motor, aún se requiere A/B bajo carga real del droide y pruebas de calidad, seguridad y portabilidad.
Cuando termine:
```bash
sudo systemctl start pato
```
Descarga comparacion_*.csv con scp desde CMD Windows o por otro medio local; la tarjeta Telemetría del panel descarga registros de la aplicación, no los benchmarks aislados. No subas GGUF ni CSV a GitHub.
Referencias oficiales de las interfaces usadas: https://docs.ollama.com/api/generate ; https://docs.ollama.com/modelfile ; https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md ; https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md .
