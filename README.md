# BB-8 v0.6 — contexto selectivo (experimental)
Nueva copia de la versión 0.5; el ZIP no reemplaza los originales ni incluye la memoria o modelos del Beelink. Compatible por diseño con Linux x86-64 y Python 3.10+. ARM64 requiere instalar y verificar las dependencias nativas apropiadas; no se ha probado Jetson.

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
La visión monocular no detecta necesariamente obstáculos desconocidos ni cubre los lados y la parte trasera; una lista vacía no garantiza espacio libre. El umbral de 0,8 s y la orden de 0,65 s son provisionales y pueden bloquear todo el movimiento si el Beelink es lento. No elevarlos para conseguir movimiento sin validar seguridad. El watchdog del host no sobrevive a un apagado, un bloqueo del SO o cable desconectado; la Pico debe detenerse aunque no reciba S. Falta integrar IMU, encoders, sensores de proximidad completos y firmware independiente. La parada del panel cancela planes/IA; audio ya en reproducción puede terminar y la cancelación Ollama no es instantánea. El rearme es explícito.
Solo tras esas verificaciones, para banco sin carga: BB8_MOTORES=banco BB8_WATCHDOG_VERIFICADO=1 BB8_PUERTO=/dev/serial/by-id/... . No se permite modo seguir/explorar físico y las órdenes por voz quedan limitadas. No se ha certificado ni probado físicamente.

## Jetson
Usar JetPack y PyTorch/torchvision compatibles con la versión concreta del sistema, en el venv antes de instalar. Probar importaciones, Vosk, Piper, cámara, y Ollama en ARM64. BB8_YOLO_DEVICE=0 permite probar CUDA cuando esté disponible; se recomienda validar y exportar a TensorRT posteriormente. No reutilizar wheels x86. Los módulos de control usan Python estándar y no dependen de CUDA.

## Límites de esta entrega
Pruebas unitarias con transporte y reloj simulados, comprobación sintáctica de los archivos. No se ejecutó el stack de cámara/voz/Ollama/Flask en este entorno (dependencias y modelos no disponibles), ni se probó en Beelink, Jetson o Pico. No hay modelos nuevos descargados: la prioridad es estabilizar el gestor antes de ampliar. Persistencia y control por color se conservan; no constituyen aprendizaje neuronal ni identificación fiable de personas. El código provisto conserva funciones experimentales que precisan validar sus tiempos, concurrencia y funcionamiento real.



## Actualización v0.5 → v0.6
Crea rama v0.6 desde v0.5, extrae el ZIP y sube los archivos a la raíz. No subas registros ni memoria. No hace falta reinstalar dependencias, modelos ni el servicio.
Si ya instalaste el servicio pato, conéctate por SSH, y ejecuta:
```bash
cd ~/pato
sudo systemctl stop pato
git status
git fetch origin
git switch -c v0.6 --track origin/v0.6
~/monitor/venv/bin/python -m unittest -v
sudo systemctl start pato
```
Si la rama local existe, git switch v0.6 y git pull --ff-only origin v0.6. Ante cambios locales, detenerse y guardarlos, no reset --hard.
Si no instalaste el servicio, detener app.py con Ctrl+C y después del cambio de rama usar bash activar_servicio.sh o arranque manual en simulación. No duplicar instancias. El panel conserva el túnel SSH (http://localhost:5000). Descargar CSV desde Telemetría. Volver a v0.5: parar servicio, cambiar rama, iniciar servicio.

## Qué cambia
- Identidad compacta y estable al principio del prompt, sin lista cambiante de objetos ni ejemplos repetidos. No se afirma que la caché KV siempre se reutilice: depende del motor y la secuencia de tokens.
- Memoria de 32 turnos por sesión (RAM, no se escribe conversación en el log). Se mantienen hasta 3 turnos recientes cuando hay posible seguimiento o dificultad y se recuperan hasta 2 coincidencias léxicas adicionales. En recuerdos explícitos se consideran hasta 6 recientes. Presupuesto por caracteres orientativo, no equivale a tokens. No se corta una pregunta ni una respuesta a mitad. No es memoria infalible: se pueden omitir antecedentes relevantes, especialmente pronombres ambiguos; evaluar calidad.
- Preguntas visuales directas conservan ruta YOLO/VL; una referencia física no cubierta adjunta observación si es fresca. No se cambia resolución, confianza, movimiento ni watchdog.
- Consultas exactas de saludo, identidad y funcionamiento local pueden contestarse sin llamar a Qwen; sin reglas amplias para hechos o acciones.
- Metadatos de contexto por petición (modo, caracteres, turnos incluidos y disponibles); contadores de rutas directas exactas, y métricas de prompt reales de Ollama. No se guardan textos de usuario en telemetría.
- BB8_CONTEXTO=0 reconstruye referencia V0.5 con identidad/ejemplos, escena y últimos 3 turnos generados. No coincide necesariamente con un estado conversacional anterior, probar desde sesión nueva con las mismas preguntas.
- Para un A/B manual: detener servicio; ejecutar BB8_MOTORES=sim BB8_CONTEXTO=0 ~/monitor/venv/bin/python -u app.py, repetir preguntas, exportar CSV; parar con Ctrl+C; repetir con BB8_CONTEXTO=1; después volver a iniciar servicio. Comparar por solicitud exitosa, mantener hilos y modelo iguales, excluir respuestas directas de la velocidad de inferencia pero incluirlas en experiencia de usuario. Medir también errores, exactitud contextual y preguntas que dependen de respuestas anteriores.
- No se cambia Ollama, ni se promete latencia o mejora del 20%. Se requiere prueba real en Beelink.
- Próxima versión v0.7: benchmark separado de llama.cpp, sin retirar Ollama.
