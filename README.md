# v1.0-alpha OP1 · optimización experimental · simulación
Para actualizar la alpha ya instalada, conserva una copia del commit anterior y sube los archivos extraídos a la raíz de la misma rama v1.0-alpha. El asistente desplegar_alpha.sh es solo para quien todavía está en v0.11op. Desde v1.0-alpha, con el árbol limpio y sin cambios locales, ejecuta:

```bash
cd ~/pato && git fetch origin && test "$(git branch --show-current)" = v1.0-alpha &&
git diff --quiet && git diff --cached --quiet && git branch respaldo-alpha-antes-op1 HEAD &&
sudo systemctl stop pato && git pull --ff-only origin v1.0-alpha &&
~/monitor/venv/bin/python verificar_version.py && sudo systemctl start pato
```

Si falla después de crear el respaldo, comprueba git status. Para volver al respaldo local sin borrar commits:

```bash
cd ~/pato && sudo systemctl stop pato && git switch respaldo-alpha-antes-op1 &&
~/monitor/venv/bin/python verificar_version.py && sudo systemctl start pato
```

Prueba tras 30 s sin actividad con medir_500ms.py. Recoge latencia y telemetría. OP1 omite la copia anterior de la misma pregunta independiente sin borrar el historial. Permite dos hilos en conversación ligera si el ahorro sigue activo pero las mediciones se han recuperado. Puede incrementar los picos de CPU. No garantiza una mejora. Para aislar los cambios, con el servicio detenido, en ~/pato ejecuta por separado cada línea y detén con Ctrl+C entre ensayos. Usa otra sesión SSH para las mediciones. No ejecutes ambas instancias a la vez.

```bash
BB8_DEDUP_CONTEXTO=1 BB8_RECUPERAR_HILOS=0 ~/monitor/venv/bin/python app.py
BB8_DEDUP_CONTEXTO=0 BB8_RECUPERAR_HILOS=1 ~/monitor/venv/bin/python app.py
```

Ambas opciones a 0 reproducen la política anterior. Ambas a 1 son el valor predeterminado. Al terminar reinicia con sudo systemctl start pato. Las referencias a 156 pruebas describen la alpha original. OP1 añade seis.

# BB-8 v1.0-alpha · Beelink Linux · solo simulación

## Actualizar desde v0.11op

Guarda una copia de tu memoria local y configuración. En GitHub crea v1.0-alpha a partir de v0.11op. Extrae y sube los 44 archivos a la raíz de la nueva rama. Conserva .gitignore. No subas modelos, notas, fotos, credenciales ni CSV. Esta entrega parte del ZIP optimizado, no se ha cotejado con posibles cambios que hayas hecho en GitHub.

En el Beelink, con ~/pato en v0.11op y el servicio pato habitual sin contraseña HTTP, usa este bloque. No hace falta detenerlo antes. El asistente revisa el código en un directorio temporal, usa sudo para gestionar el servicio, cambia de rama y verifica el panel. Si algo falla tras detenerlo intenta volver a v0.11op y arrancarla. No modifica la unidad ni instala dependencias. Parte del supuesto de que quieres el servicio encendido. Si no estás en v0.11op se detendrá antes del cambio.

```bash
cd ~/pato && git status --short --branch && git fetch origin &&
git show origin/v1.0-alpha:desplegar_alpha.sh | bash
```

Con contraseña HTTP usa el método manual y verifica el panel con tus credenciales. Si hay cambios locales, resuélvelos antes, sin forzar ni borrar archivos. Con la rama recién creada en remoto:

```bash
cd ~/pato && git fetch origin && sudo systemctl stop pato &&
git switch v1.0-alpha && ~/monitor/venv/bin/python verificar_version.py &&
sudo systemctl start pato
```

Para volver manualmente:

```bash
cd ~/pato && sudo systemctl stop pato && git switch v0.11op &&
~/monitor/venv/bin/python verificar_version.py && sudo systemctl start pato
```

En CMD de Windows mantiene abierto el túnel si ya lo tienes. Si necesitas uno nuevo, ejecuta ssh -N -L 5001:127.0.0.1:5000 robot001@192.168.1.140 y visita http://127.0.0.1:5001 con Ctrl+F5. En caso de fallo ejecuta journalctl -u pato -n 40 --no-pager.

## Qué probar

1. Activa los saludos del panel. Sal del encuadre 6 segundos y vuelve. Se confirma presencia con 3 capturas diferentes y se evita repetir el saludo durante 120 s. Saludo escrito durante 10 s solo en reposo atento, sin órdenes ni síntesis automática. La primera detección estable también cuenta. Varias personas simultáneas cuentan como una llegada de grupo. No se identifica a las personas.
2. Prueba «¿Cuántas personas ves?» y «¿Cómo te sientes?» en el chat. Son respuestas locales sobre el estado, no emociones reales. Las notas son independientes del chat. Guarda, consulta tras reiniciar y borra con confirmación. Se guardan en texto claro en ~/.local/share/pato-alpha/notas.sqlite3, hasta 20 de 200 caracteres, sin envío a Ollama ni al CSV. Evita información sensible. La memoria visual anterior sigue operativa.
3. Observa el nivel del micro y su actividad. La clasificación por energía y picos no distingue voz, música o eventos específicos. No hay un modelo de sonidos nuevo. Vosk sigue escuchando en el Beelink.
4. Si CPU ≥85 %, RAM ≥75 % o temperatura ≥75 °C durante 2 s se reduce el presupuesto de hilos en nuevas peticiones y se bloquea el estudio en segundo plano. Se recupera tras 8 s por debajo de 65 %, 68 % y 70 °C respectivamente, si hay sensor. Son políticas de carga, no cuotas ni mediciones de vatios. También se detiene el estudio al detectar personas. No se baja la prioridad del supervisor de movimiento.
5. Pulsa Probar sonido con Este navegador. La telemetría alpha_web_ms mide hasta el evento playing, no la emisión acústica. Cuenta una vez por pareja sesion y alpha_web_id mayor que cero. Es el último evento recibido de cualquier pestaña, el muestreo puede omitir eventos. La espera de reproducción manual también cuenta.
6. Ejecuta las pruebas de latencia de abajo y después ~/monitor/venv/bin/python evaluar_alpha.py latencia_*.csv. Compara las preguntas abiertas por separado y descarga también el CSV del panel. Solo dos muestras abiertas por ejecución. Usa mismo perfil energético, cámara, voces y carga. No se ha demostrado una mejora del 20 %.

## Extensiones opcionales

Todo arranca con los modelos existentes de v0.11op. config.env.example es una referencia, no se carga solo. Para un ensayo opcional con el servicio detenido, en ~/pato ejecuta BB8_BYTETRACK=1 ~/monitor/venv/bin/python app.py. Los identificadores de pista se muestran en el panel. Requiere que tu instalación de Ultralytics tenga las dependencias de tracking. Si falla vuelve a detección normal. El seguimiento de movimiento simulado sigue usando la ropa. Ctrl+C y sudo systemctl start pato restauran la configuración del servicio.

BB8_DEPTH_ONNX admite una ruta local a un modelo compatible con OpenCV DNN, entrada RGB NCHW 518x518 normalizada con media y desviación ImageNet y salida de mapa único. No se incluyen pesos. El índice del centro se normaliza entre percentiles 5 y 95 del mismo mapa. Su sentido depende del modelo. No equivale a metros, ni participa en seguridad. Una muestra como máximo cada 10 s en segundo plano, sin personas detectadas. Una inferencia nativa iniciada puede continuar aunque se retire el permiso y se descarte el resultado. Desactivado de serie.

La salida física está bloqueada aun si se configura banco. Se conserva el código de transporte previo para desarrollo. Sin firmware de Pico validado, control de equilibrio ni pruebas físicas. Se mantiene Ollama, con el comparador de llama.cpp separado. No se ha validado ARM64 ni el arranque completo con cámara y voz. La actualización automática de arranque.py, opcional y apagada de serie, apunta a v1.0-alpha. El servicio normal ejecuta app.py directamente.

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


## Gestión de IA
El detector evalúa emergencia, desactivación, movimiento, conversación y observación. YOLO y Vosk siguen vivos para percepción; Piper se ejecuta bajo demanda. Qwen corto y largo se seleccionan según dificultad; Qwen VL para descripción visual y estudio. Solo se ejecuta una solicitud a Ollama a la vez. TTL de 180 s para texto o 90 s para otras interacciones si hay memoria; 0 para estudio o presión de RAM. /api/ps consulta qué modelos permanecen residentes; intenta descargar los usados por el gestor bajo presión si no hay solicitudes. Esto presupone una instancia Ollama dedicada al droide. Los pesos nunca se fusionan ni se reentrenan automáticamente.

Umbrales iniciales: RAM 85%, CPU 65% para tareas de fondo, temperatura 85 °C si el sensor existe. El fondo también exige RAM <77% (con configuración inicial), observación y imagen reciente. Son umbrales blandos de admisión, no garantías de consumo ni cuotas del SO. Los cálculos de YOLO, Ollama y Python pueden superar los límites entre muestras; el nuevo transporte intenta cerrar el socket de la petición al cancelarla; conexión inicial limitada a 3 s. El modelo en el servidor puede tardar más en liberar recursos. No cancelar procesos externos. El máximo de contexto Ollama es 2048 tokens y se solicitan 1–2 hilos según situación, configurables por entorno. Una petición activa conserva su presupuesto. Los valores no se han optimizado aún en el Beelink.

## Métricas
/estado devuelve fps de captura, vision_ms (YOLO + atributos OpenCV), inferencia_fps (inverso de ese tiempo, no rendimiento sostenido), vision_edad_ms, inferencias_sostenidas_hz (ventana de hasta 30 resultados), selector_us (solo evaluación de reglas, no incluye muestreo), memoria, CPU, temperatura y estado IA con cola, último trabajo, modelos residentes, carga_ms, tokens/s de generación y tiempo de espera/procesamiento. El panel muestra los últimos valores. No confundir latencia HTTP con latencia de inferencia.
Con el servicio detenido, medir.py usa una imagen de cámara y hace dos pruebas por tarea; reporta el tiempo total y las métricas que Ollama envía. Escribe voz.wav, no mueve motores. Registrar datos antes/después, mismo modelo, resolución, entrada y temperatura. La versión 0.5 no afirma mejoras porcentuales sin mediciones en hardware.

## V0.7: comparación experimental de motores (no sustituye la producción)
La aplicación continúa con Ollama y todas las mejoras v0.6. Esta versión incorpora un banco de pruebas separado de texto Qwen 2.5 1.5B con llama.cpp nativo mediante servidor local C++; no integra aún el backend directo en el planificador ni migración multimodal. No se descargan modelos nuevos. No se ha compilado llama.cpp ni se ha probado Ollama real en el entorno de entrega. No hay promesa de mejora de velocidad.
Preparación del motor en Beelink (independiente del repositorio):
```bash
cd ~/pato
sudo systemctl stop pato
# Si faltan herramientas instala explícitamente:
sudo apt install -y cmake build-essential git
bash preparar_motor.sh
```
