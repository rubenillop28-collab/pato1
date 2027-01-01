# BB-8 v1.2-alphaOP · Optimización de recursos
Base: v1.1-alphaOP (OP1). Solo simulación, incluso si queda una configuración antigua de banco. Se conserva el software, los modelos, la memoria visual y las notas locales. No se requieren descargas ni dependencias nuevas. ARM64 pendiente de verificar.

## Actualización
Crea la rama v1.2-alphaOP a partir de v1.1-alphaOP en GitHub. Sube los 50 archivos extraídos a la raíz. Conserva .gitignore. Revisa cambios locales con git status --short --branch. No subas modelos, memoria, fotos, configuración privada ni CSV.
En el Beelink, desde v1.1-alphaOP:

```bash
cd ~/pato
git fetch origin
git branch -a
```

Si aparece origin/v1.2-alphaOP y el árbol está limpio:
```bash
git show origin/v1.2-alphaOP:desplegar_alpha.sh | bash
```
Comprueba primero la rama remota, ejecuta las pruebas en un directorio temporal, detiene pato, cambia a la nueva rama y verifica el panel local sin autenticación. Si falla, intenta volver a v1.1-alphaOP. Es un script local para branches limpias. No incluye instalación de paquetes. Con configuración HTTP protegida, usa el método manual.

```bash
cd ~/pato && git fetch origin &&
git rev-parse --verify origin/v1.2-alphaOP &&
sudo systemctl stop pato &&
git switch v1.2-alphaOP &&
git pull --ff-only origin v1.2-alphaOP &&
~/monitor/venv/bin/python verificar_version.py &&
sudo systemctl start pato
```

Si falla un comando, revisa su salida. Para regresar a la versión anterior:
```bash
sudo systemctl stop pato && git switch v1.1-alphaOP &&
~/monitor/venv/bin/python verificar_version.py && sudo systemctl start pato
```
CMD Windows: ssh -N -L 5001:127.0.0.1:5000 robot001@192.168.1.140. Mantén abierto y abre http://127.0.0.1:5001. Ctrl+F5.

## Novedades v1.2

El filtro BB8_FILTRO_TEMA=1 excluye expresiones de formato al puntuar recuerdos sin modificar la pregunta, y trata «para qué sirve un...» como independiente si no aparecen referencias. Se mantiene la ventana de 32 turnos. El filtro es léxico: puede omitir un recuerdo pertinente o incluir otro innecesario. Para comparar, BB8_FILTRO_TEMA=0 usa el selector v1.1. El modo v08 se conserva.
Los campos turnos_base, turnos y ahorro_caracteres comparan caracteres de historial frente a la selección anterior sobre el mismo historial. Un valor negativo indica que se añadió información para seguimiento. No son tokens ni milisegundos. La métrica prompt_tokens procede de Ollama.
BB8_PRECARGA_PRESENCIA=1 permite preparar SOLO Qwen 1.5B con una persona a la vista si no hay conversación, movimiento ni presión, sin habilitar el estudio de fondo con personas. Con 0 se recupera el criterio de presencia anterior. La preparación aún puede no completarse.
La caché de frases públicas evita esperar al proceso Piper si ya hay WAV. Las mediciones voz_espera_ms y voz_sintesis_ms corresponden al primer bloque: espera del cerrojo y síntesis residente (incluido posible inicio y comunicación). No equivalen al tiempo acústico. Los cálculos siguen usando síntesis real. Sin guardar audios del usuario.
BB8_YOLO_LIGERO=0 mantiene 416. Solo para un ensayo separado, 1 permite 352 en foco de texto con escena estable en simulación. Puede reducir precisión. Una captura ligera no permite autorizar movimiento. Sin acceso a motores físicos.

## Ensayo recomendado en un comando

Deja arrancar el servicio unos 60 s y conserva las condiciones de la prueba anterior. Desde ~/pato ejecuta:

```bash
~/monitor/venv/bin/python medir_v12.py
```

Usa el panel local sin contraseña y telemetría activa. Envía 18 mensajes de ensayo al historial de la sesión, cambia el modo a humano y recibe audio sin reproducirlo. Evita otras peticiones. El script imprime un comando scp para CMD de Windows. Ejecuta ese comando fuera del SSH. Si cambia la IP, actualízala. Comparte solo el ZIP BB8_metricas_v12_*.zip. Incluye los dos CSV de latencia y la telemetría de toda la sesión. No incluye notas, chats ni imágenes. Los nombres de las preguntas aparecen como categorías. Si la telemetría falla, conserva los CSV generados. El método por separado sigue disponible abajo.

## Reparto
BB8_REPARTO=1 (predeterminado): durante inferencia conversacional de Qwen en simulación, sin movimiento ni emergencia y con visión reciente, el perfil de escena estable espera hasta 240 ms entre operaciones con renovación máxima de intento de 500 ms y reserva adaptativa de seguridad. JPEG a 4 Hz en ese foco. Con cambios en escena o sin datos válidos se usa el ritmo anterior. Las escrituras de memoria y asociaciones visuales se aplazan a futuras capturas; las detecciones, obstáculos y supervisor continúan. Puede perderse una oportunidad transitoria de aprendizaje. No se aumenta el límite de 800 ms de visión; no se garantiza que cada inferencia acabe en plazo. Se mantiene la política de 1–2 hilos de Ollama y la recuperación de OP1, sin cambiar pools de Torch durante inferencias. No hay cuotas duras.
BB8_REPARTO=0 restaura la política visual anterior. La caída de rendimiento del robot integrado no se atribuye de forma causal a YOLO con el benchmark aislado.

## Preparación
BB8_PRECARGA_QWEN=1: una sola petición de precarga al arrancar. Requiere 3 segundos de margen CPU <55 %, RAM <68 %, temperatura disponible <70 °C, visión fresca, sin personas detectadas ni otro modelo residente o tarea activa y después de terminar preparación de voz. Usa el gestor de baja prioridad con timeout 25 s, un token, mismo presupuesto de hilos de conversación; no añade el texto al historial. Se cancela si llega una petición prioritaria o deja de estar permitida. Cierre del socket no garantiza cancelación instantánea del servidor. Puede no llegar a ejecutarse (ventana de 120 s), no protege contra cambios externos en Ollama ni garantiza que permanezca residente. Estado solicitada indica que la petición terminó, residentes del panel informa en el siguiente sondeo. BB8_PRECARGA_QWEN=0 la desactiva.
Piper: primeras frases habituales preparadas antes; reintentos acotados y cancelación ante conversación, situación incompatible o presión de RAM/temperatura. La caché permanece en RAM y no incluye respuestas privadas. Se conserva voz progresiva local; el navegador recibe WAV al finalizar el texto. No se modifica la síntesis ni se garantiza latencia acústica.
Las variables se aplican si se exportan al proceso o al override systemd. config.env.example no se carga automáticamente.

## Mediciones
Con pato activo en simulación y sin otras peticiones, espera unos 30–60 s. Evalúa el estado de precarga y la caché en el panel. Registra ambos si aún siguen pendientes. Ejecuta:
```bash
cd ~/pato
~/monitor/venv/bin/python medir_500ms.py
~/monitor/venv/bin/python medir_v11.py
python3 monitor.py --exportar --salida "rendimiento_v12_$(date +%H%M%S).csv"
```
medir_500ms conserva el benchmark anterior. medir_v11 hace cuatro preguntas abiertas distintas en dos rondas (segunda repite), sin movimiento ni sonido reproducido; añade turnos de prueba al historial. Captura identificadores de IA, primer texto, carga, tokens, generación y latencia HTTP con audio. Puede marcar inválido si una consulta no pasa por Qwen o se solapa con otra. No prueba salida acústica ni calidad automática. Resultados comparacion_integrada_*.csv.
En CMD Windows:
```cmd
scp robot001@192.168.1.140:~/pato/latencia_*.csv "%USERPROFILE%\Downloads"
scp robot001@192.168.1.140:~/pato/comparacion_integrada_*.csv "%USERPROFILE%\Downloads"
scp robot001@192.168.1.140:~/pato/rendimiento_v12_*.csv "%USERPROFILE%\Downloads"
```
rend_*_n, *_wall_ms y *_hilo_ms son contadores acumulados: llamadas, tiempo real transcurrido y CPU del hilo llamante. yolo es subconjunto de vision; no sumarlos. No incluyen CPU de workers nativos; las métricas de los árboles de proceso siguen en cpu_robot y cpu_ollama. audio mide clasificación de nivel; vosk mide AcceptWaveform (no todo el pipeline). memoria mide recordar y relacionar; JPEG mide codificaciones efectivas. rend_aplazadas cuenta ciclos con aprendizaje aplazado. Registra precarga, foco y tamaño de caché. Los eventos ia de precarga prioridad 30 deben excluirse de las estadísticas de conversación.
Para aislar el efecto del reparto/precarga: con pato detenido, ejecuta BB8_REPARTO=0 BB8_PRECARGA_QWEN=0 ~/monitor/venv/bin/python app.py en terminal separada; realiza el mismo ensayo bajo idénticas condiciones, luego Ctrl+C y sudo systemctl start pato. También puedes habilitarlos por separado. Las funciones de audio y memoria anteriores se conservan.

## Comparación Ollama vs llama.cpp
La prueba aislada anterior (10 consultas válidas por motor, 2 hilos, mismos pesos, 2 rondas) obtuvo 2.716 vs 2.712 s medios, 16.14 vs 16.06 tokens/s, RAM del sistema 27.52 vs 24.87 %. Textos idénticos dentro del ensayo. Ollama sigue como motor. Repite con el orden inverso si deseas comprobar el sesgo: con pato detenido y Ollama activo, ~/monitor/venv/bin/python comparar_motores.py --orden llama --rondas 2. Reinicia pato al terminar. No requiere recompilar si ya está instalado. No elimina modelos ni instala otro motor en producción.

## Limitaciones
185 pruebas locales, sintaxis JS y shell. Pruebas mediante dobles, no con Beelink, Jetson, cámara, Piper real ni robot físico. No se garantiza una mejora medible. La simulación obligatoria continúa. Las prestaciones de ByteTrack y profundidad siguen opcionales. Notas SQLite hasta 20, guardadas explícitamente (no inyectadas en contexto). Saludos de llegada en el panel si se habilitan. Se mantienen los anteriores controles de seguridad.
