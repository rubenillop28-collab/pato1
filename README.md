# BB-8 v0.4 — presupuesto de CPU y telemetría (experimental)
Nueva copia de la versión 0.3; el ZIP no reemplaza los originales ni incluye la memoria o modelos del Beelink. Compatible por diseño con Linux x86-64 y Python 3.10+. ARM64 requiere instalar y verificar las dependencias nativas apropiadas; no se ha probado Jetson.

## Qué contiene
- app.py: conserva captura, reconocimiento, memoria, relaciones, seguimiento por ropa, exploración, órdenes, voz, web y añade integración con el orquestador.
- nucleo.py: detector de situación a 5 Hz, cola priorizada (5 plan, 10 interacción, 30 aprendizaje), máximo 1 petición Ollama simultánea, cola acotada, cancelación cooperativa y medición.
- seguridad.py: compuerta de movimiento, datos caducados, parada, confirmación Pico, bloqueo de emergencia y caducidad de orden. Simulación predeterminada.
- arranque.py: supervisor, actualización Git opt-in y fast-forward en repositorio limpio, solo en simulación. No usa reset --hard ni instala automáticamente requisitos nuevos. No prueba semánticamente una actualización.
- instalar.sh, requirements.txt, medir.py: instalación, dependencias (pyserial incluido), benchmark con tiempos Ollama.
- adaptativo.py: política de visión adaptativa con histéresis y caché JPEG compartida.
- monitor.py: registro CSV y comparación de V0.2, V0.3 y V0.4 sin mover el robot.
- telemetria.py: muestreo de procesos y registro automático con rotación.
- test_nucleo.py, test_adaptativo.py, test_monitor.py, test_v04.py, PRUEBAS.txt: pruebas sin descargar modelos ni usar hardware.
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
El detector evalúa emergencia, desactivación, movimiento, conversación y observación. YOLO y Vosk siguen vivos para percepción; Piper se ejecuta bajo demanda. Qwen corto y largo se seleccionan según dificultad; Qwen VL para descripción visual y estudio. Solo se ejecuta una solicitud a Ollama a la vez. TTL de 90 s para interacción si hay memoria; 0 para estudio o presión. /api/ps consulta qué modelos permanecen residentes; intenta descargar los usados por el gestor bajo presión si no hay solicitudes. Esto presupone una instancia Ollama dedicada al droide. Los pesos nunca se fusionan ni se reentrenan automáticamente.

Umbrales iniciales: RAM 85%, CPU 65% para tareas de fondo, temperatura 85 °C si el sensor existe. El fondo también exige RAM <77% (con configuración inicial), observación y imagen reciente. Son umbrales blandos de admisión, no garantías de consumo ni cuotas del SO. Los cálculos de YOLO, Ollama y Python pueden superar los límites entre muestras; una petición activa puede tardar en interrumpirse hasta recibir un fragmento o expirar el socket. El modelo en el servidor puede tardar más en liberar recursos. No cancelar procesos externos. El máximo de contexto Ollama es 2048 tokens y se solicitan 1–2 hilos según situación, configurables por entorno. Una petición activa conserva su presupuesto. Los valores no se han optimizado aún en el Beelink.

## Métricas
/estado devuelve fps de captura, vision_ms (YOLO + atributos OpenCV), inferencia_fps (inverso de ese tiempo, no rendimiento sostenido), vision_edad_ms, inferencias_sostenidas_hz (ventana de hasta 30 resultados), selector_us (solo evaluación de reglas, no incluye muestreo), memoria, CPU, temperatura y estado IA con cola, último trabajo, modelos residentes, carga_ms, tokens/s de generación y tiempo de espera/procesamiento. El panel muestra los últimos valores. No confundir latencia HTTP con latencia de inferencia.
Con el servicio detenido, medir.py usa una imagen de cámara y hace dos pruebas por tarea; reporta el tiempo total y las métricas que Ollama envía. Escribe voz.wav, no mueve motores. Registrar datos antes/después, mismo modelo, resolución, entrada y temperatura. La versión 0.4 no afirma mejoras porcentuales sin mediciones en hardware.

## Seguridad — imprescindible
El modo sim no abre el puerto serie y registra comandos. Las funciones autónomas se prueban ahí. Un modo de banco físico limitado existe para la interfaz manual, pero no activarlo hasta disponer de firmware validado con watchdog independiente y parada física que corte la potencia de los actuadores, y hasta hacer pruebas con ruedas suspendidas y sin personas cerca. No se suministró firmware Pico: no se ha verificado protocolo ni respuesta E/O. El programa solo contempla el protocolo serie USB aportado (F/B/L/R/S y ?); Wi-Fi Pico aún no está implementado. No usarlo para navegación entre personas.
La visión monocular no detecta necesariamente obstáculos desconocidos ni cubre los lados y la parte trasera; una lista vacía no garantiza espacio libre. El umbral de 0,8 s y la orden de 0,65 s son provisionales y pueden bloquear todo el movimiento si el Beelink es lento. No elevarlos para conseguir movimiento sin validar seguridad. El watchdog del host no sobrevive a un apagado, un bloqueo del SO o cable desconectado; la Pico debe detenerse aunque no reciba S. Falta integrar IMU, encoders, sensores de proximidad completos y firmware independiente. La parada del panel cancela planes/IA; audio ya en reproducción puede terminar y la cancelación Ollama no es instantánea. El rearme es explícito.
Solo tras esas verificaciones, para banco sin carga: BB8_MOTORES=banco BB8_WATCHDOG_VERIFICADO=1 BB8_PUERTO=/dev/serial/by-id/... . No se permite modo seguir/explorar físico y las órdenes por voz quedan limitadas. No se ha certificado ni probado físicamente.

## Jetson
Usar JetPack y PyTorch/torchvision compatibles con la versión concreta del sistema, en el venv antes de instalar. Probar importaciones, Vosk, Piper, cámara, y Ollama en ARM64. BB8_YOLO_DEVICE=0 permite probar CUDA cuando esté disponible; se recomienda validar y exportar a TensorRT posteriormente. No reutilizar wheels x86. Los módulos de control usan Python estándar y no dependen de CUDA.

## Límites de esta entrega
Pruebas unitarias con transporte y reloj simulados, comprobación sintáctica de los archivos. No se ejecutó el stack de cámara/voz/Ollama/Flask en este entorno (dependencias y modelos no disponibles), ni se probó en Beelink, Jetson o Pico. No hay modelos nuevos descargados: la prioridad es estabilizar el gestor antes de ampliar. Persistencia y control por color se conservan; no constituyen aprendizaje neuronal ni identificación fiable de personas. El código provisto conserva funciones experimentales que precisan validar sus tiempos, concurrencia y funcionamiento real.


## Actualización 0.3 → 0.4 sin reinstalar
Crea la rama v0.4 desde v0.3 en GitHub. Extrae el ZIP y sube su contenido a la raíz de la rama nueva, reemplazando los archivos homónimos. No subas fotos, memoria, CSV ni credenciales. No hace falta ejecutar instalar.sh, pip ni descargar modelos: requisitos idénticos. Conserva los archivos locales del Beelink y una copia de la memoria. Detén app.py con Ctrl+C en la terminal que lo ejecuta. Si se usa el servicio pato, detenerlo antes de arrancar una instancia manual.
```bash
cd ~/pato
git status
git fetch origin
git switch -c v0.4 --track origin/v0.4
~/monitor/venv/bin/python -m unittest -v
BB8_MOTORES=sim ~/monitor/venv/bin/python -u app.py
```
Si la rama local existe, usa `git switch v0.4` y `git pull --ff-only origin v0.4`.
Si Git advierte cambios locales, detenerse y guardarlos; no usar reset --hard.
El túnel SSH sigue activo mientras no se cierre esa sesión. Abrir http://localhost:5000 y comprobar V0.4.
Para volver: Ctrl+C, git switch v0.3, ejecutar app.py en sim.

## Qué cambia en el rendimiento
- Referencia proporcionada por el usuario: 413 muestras en 412,06 s; CPU media 50,08%, p95 89%, máxima muestreada 93,9%; 68 muestras >=85% (65 ejecutaban Qwen); RAM media 37,2%, temperatura media 66,3 °C. Cuatro muestras de visión >800 ms, todas en ahorro CPU. Es una sola grabación mixta, no un benchmark controlado.
- CPU suavizada: entra en ahorro tras 1 s de EMA >=78%, sale tras 3 s <=65%. Configuración en config.env.example; no se carga automáticamente, usar export o prefijos de comando.
- La conversación sin movimiento deja de forzar ritmo máximo en escena estable; objetivo de espera 100 ms. Con presión, espera hasta 250 ms, con intervalo máximo de inicio 550 ms; si la estimación de duración del ciclo amenaza la frescura, se adelanta el trabajo. No es garantía de deadline. Una inferencia bloqueada puede incumplirlo.
- Movimiento, seguimiento, exploración, modo físico de banco, emergencia y cambios visuales mantienen ritmo prioritario. La caducidad de 800 ms y orden de 650 ms no cambian. No se inventan timestamps; el guardián sigue bloqueando si los datos son antiguos.
- Qwen: 1 hilo si comparte CPU con percepción, conversación/movimiento, fondo o presión; hasta 2 en situación sin competencia aparente. Se configura antes de cada solicitud, no durante su ejecución. Esto puede ralentizar respuesta, probar con BB8_OLLAMA_HILOS_COMPARTIDOS=2 como alternativa conservando métricas. PyTorch 2 hilos, interop 1 y OpenCV 1 por defecto. Todos son presupuestos, no cuotas del SO; librerías y servidor tienen trabajo adicional.
- Vista web: 8 FPS de objetivo JPEG normales, 4 bajo presión; captura conserva resolución y objetivo de 30 FPS. No cambia YOLO 416, modelo ni umbral de confianza.
- Se mantienen todas las rutas y funciones de la versión anterior; agregados datos de procesos y métricas de hilos en /estado.
- BB8_ADAPTATIVO=0 desactiva la planificación adaptativa de visión y fija 14 FPS JPEG; no desactiva el resto de presupuestos V0.4 y no equivale a V0.3.
- No se añaden modelos de IA hasta validar estas medidas.

## Telemetría automática
Activada por defecto, una muestra por segundo, independiente del navegador. Se guarda en telemetria/rendimiento.jsonl y hasta 3 copias de ~5 MiB (unos 20 MiB totales; cada registro puede sobresalir ligeramente). La sesión cambia al reiniciar. No contiene conversación, imágenes ni lista de objetos. Protege los registros como datos operativos; no subir a GitHub.
- CPU total del sistema (ventanas de psutil de ~0,2 s); pico móvil de 1 s de esas muestras, no pico instantáneo.
- CPU del proceso de aplicación y sus hijos (incluye visión, voz, web) y grupo de procesos llamados ollama*. CPU normalizada por hilos lógicos; RSS sumado en MiB no equivale a uso de memoria único. Primer dato de CPU de un proceso es desconocido; procesos muy breves pueden no medirse. No separa YOLO de otras tareas dentro de Python.
- IDs de última inferencia y contadores acumulados de éxito/error/cancelación. Se incluyen métricas reales de la última respuesta (tokens/s, cola, carga, tiempo total y hilos); deduplicar por ID. Los contadores son por sesión. La última inferencia muestreada no captura necesariamente todos los trabajos rápidos. El campo error_tipo identifica la clase de excepción sin guardar el texto de la petición.
- BB8_TELEMETRIA=0 desactiva escritura, no las métricas de procesos del panel. Si no se puede escribir, la app sigue funcionando. La captura interna no mide latencia HTTP; ese campo queda vacío.
Para exportar la última sesión disponible (incluidas rotaciones):
```bash
cd ~/pato
python3 monitor.py --exportar --salida rendimiento_v04.csv
```
Si se exporta mientras rota el archivo, podría faltar alguna muestra. Para una descarga desde CMD de Windows (no SSH):
```cmd
scp robot001@192.168.1.140:~/pato/rendimiento_v04.csv "%USERPROFILE%\Downloads"
```

## Medición comparativa
Con el panel abierto, misma iluminación, escena, cámara, programas auxiliares y modelo:
```bash
cd ~/pato
python3 monitor.py --segundos 420 --salida v04_control.csv
python3 monitor.py --comparar rendimiento_v03.csv v04_control.csv
```
Monitor manual funciona también contra V0.2 y V0.3. Ctrl+C conserva el CSV y muestra resumen. No se sobrescriben archivos. Comparar tres repeticiones por escenario (reposo, conversación con las mismas preguntas, cambios de escena y movimiento simulado), medir latencia de respuesta y tokens/s por solicitud, p95 de edad de visión, proporción de muestras con visión fresca, CPU media y porcentaje >=85%, RAM y temperatura. La tasa de muestras altas no equivale exactamente a tiempo de saturación, ni la tasa de visión fresca prueba seguridad física. Si baja CPU pero empeora visión o conversación inaceptablemente, ajustar hilos o revertir. No se ha medido el requisito de mejora de al menos 20% para promover la versión principal.
