# BB-8 v0.3 — visión adaptativa (experimental)
Nueva copia de la versión 0.2; el ZIP no reemplaza los originales ni incluye la memoria o modelos del Beelink. Compatible por diseño con Linux x86-64 y Python 3.10+. ARM64 requiere instalar y verificar las dependencias nativas apropiadas; no se ha probado Jetson.

## Qué contiene
- app.py: conserva captura, reconocimiento, memoria, relaciones, seguimiento por ropa, exploración, órdenes, voz, web y añade integración con el orquestador.
- nucleo.py: detector de situación a 5 Hz, cola priorizada (5 plan, 10 interacción, 30 aprendizaje), máximo 1 petición Ollama simultánea, cola acotada, cancelación cooperativa y medición.
- seguridad.py: compuerta de movimiento, datos caducados, parada, confirmación Pico, bloqueo de emergencia y caducidad de orden. Simulación predeterminada.
- arranque.py: supervisor, actualización Git opt-in y fast-forward en repositorio limpio, solo en simulación. No usa reset --hard ni instala automáticamente requisitos nuevos. No prueba semánticamente una actualización.
- instalar.sh, requirements.txt, medir.py: instalación, dependencias (pyserial incluido), benchmark con tiempos Ollama.
- adaptativo.py: política de visión adaptativa con histéresis y caché JPEG compartida.
- monitor.py: registro CSV y comparación de V0.2 y V0.3 sin mover el robot.
- test_nucleo.py, test_adaptativo.py, test_monitor.py, PRUEBAS.txt: pruebas sin descargar modelos ni usar hardware.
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

Umbrales iniciales: RAM 85%, CPU 75% para tareas de fondo, temperatura 85 °C si el sensor existe. El fondo también exige RAM <77% (con configuración inicial), observación y imagen reciente. Son umbrales blandos de admisión, no garantías de consumo ni cuotas del SO. Los cálculos de YOLO, Ollama y Python pueden superar los límites entre muestras; una petición activa puede tardar en interrumpirse hasta recibir un fragmento o expirar el socket. El modelo en el servidor puede tardar más en liberar recursos. No cancelar procesos externos. El máximo de contexto Ollama es 2048 tokens y se solicitan 2 hilos; ajustables editando nucleo.py. Los valores no se han optimizado aún en el Beelink.

## Métricas
/estado devuelve fps de captura, vision_ms (YOLO + atributos OpenCV), inferencia_fps (inverso de ese tiempo, no rendimiento sostenido), vision_edad_ms, inferencias_sostenidas_hz (ventana de hasta 30 resultados), selector_us (solo evaluación de reglas, no incluye muestreo), memoria, CPU, temperatura y estado IA con cola, último trabajo, modelos residentes, carga_ms, tokens/s de generación y tiempo de espera/procesamiento. El panel muestra los últimos valores. No confundir latencia HTTP con latencia de inferencia.
Con el servicio detenido, medir.py usa una imagen de cámara y hace dos pruebas por tarea; reporta el tiempo total y las métricas que Ollama envía. Escribe voz.wav, no mueve motores. Registrar datos antes/después, mismo modelo, resolución, entrada y temperatura. La versión 0.3 no afirma mejoras porcentuales sin mediciones en hardware.

## Seguridad — imprescindible
El modo sim no abre el puerto serie y registra comandos. Las funciones autónomas se prueban ahí. Un modo de banco físico limitado existe para la interfaz manual, pero no activarlo hasta disponer de firmware validado con watchdog independiente y parada física que corte la potencia de los actuadores, y hasta hacer pruebas con ruedas suspendidas y sin personas cerca. No se suministró firmware Pico: no se ha verificado protocolo ni respuesta E/O. El programa solo contempla el protocolo serie USB aportado (F/B/L/R/S y ?); Wi-Fi Pico aún no está implementado. No usarlo para navegación entre personas.
La visión monocular no detecta necesariamente obstáculos desconocidos ni cubre los lados y la parte trasera; una lista vacía no garantiza espacio libre. El umbral de 0,8 s y la orden de 0,65 s son provisionales y pueden bloquear todo el movimiento si el Beelink es lento. No elevarlos para conseguir movimiento sin validar seguridad. El watchdog del host no sobrevive a un apagado, un bloqueo del SO o cable desconectado; la Pico debe detenerse aunque no reciba S. Falta integrar IMU, encoders, sensores de proximidad completos y firmware independiente. La parada del panel cancela planes/IA; audio ya en reproducción puede terminar y la cancelación Ollama no es instantánea. El rearme es explícito.
Solo tras esas verificaciones, para banco sin carga: BB8_MOTORES=banco BB8_WATCHDOG_VERIFICADO=1 BB8_PUERTO=/dev/serial/by-id/... . No se permite modo seguir/explorar físico y las órdenes por voz quedan limitadas. No se ha certificado ni probado físicamente.

## Jetson
Usar JetPack y PyTorch/torchvision compatibles con la versión concreta del sistema, en el venv antes de instalar. Probar importaciones, Vosk, Piper, cámara, y Ollama en ARM64. BB8_YOLO_DEVICE=0 permite probar CUDA cuando esté disponible; se recomienda validar y exportar a TensorRT posteriormente. No reutilizar wheels x86. Los módulos de control usan Python estándar y no dependen de CUDA.

## Límites de esta entrega
Pruebas unitarias con transporte y reloj simulados, comprobación sintáctica de los archivos. No se ejecutó el stack de cámara/voz/Ollama/Flask en este entorno (dependencias y modelos no disponibles), ni se probó en Beelink, Jetson o Pico. No hay modelos nuevos descargados: la prioridad es estabilizar el gestor antes de ampliar. Persistencia y control por color se conservan; no constituyen aprendizaje neuronal ni identificación fiable de personas. El código provisto conserva funciones experimentales que precisan validar sus tiempos, concurrencia y funcionamiento real.

## Actualización 0.2 → 0.3 sin reinstalar
Crea una rama v0.3 desde tu rama v0.2 en GitHub. Sube el contenido de esta carpeta a la raíz del repositorio (no la carpeta contenedora). No subas fotos, memoria ni credenciales. No hace falta ejecutar instalar.sh, pip ni descargar modelos: los requisitos son idénticos. Conserva los archivos locales del Beelink. Desde la sesión SSH que está ejecutando app.py, Ctrl+C para terminarlo, luego:
```bash
cd ~/pato
git status
git fetch origin
git switch -c v0.3 --track origin/v0.3
~/monitor/venv/bin/python -m unittest -v
BB8_MOTORES=sim ~/monitor/venv/bin/python -u app.py
```
Si la rama ya existe, usar git switch v0.3 y git pull --ff-only. Si Git avisa de cambios locales, detenerse y guardarlos antes de cambiar de rama; no usar reset --hard. El túnel SSH sigue activo mientras no se cierre esa sesión. Abrir http://localhost:5000 y comprobar el título V0.3. Volver a la rama anterior si hay un problema.

## Qué cambia en el rendimiento
- Detección ligera de cambios: diferencia absoluta media sobre una imagen de 80×60 niveles de gris, respecto de la última imagen analizada correctamente. Umbral experimental: 4 niveles de intensidad. No es detección semántica ni sensor de seguridad. Las variaciones pequeñas pueden no superar el umbral; siempre se reintenta periódicamente.
- CPU media suavizada: entra en ahorro después de 1 s por encima de 85%, sale tras 3 s por debajo de 72%. En escena estable se espera hasta 0,20 s después de una inferencia, o 0,40 s bajo presión; se acota el intervalo de reintento a 0,60/0,85 s desde el inicio anterior (si no hay inferencia bloqueada). Los valores son objetivos, no garantías de latencia.
- Si hay una escena cambiante, una petición, desplazamiento, emergencia o modo físico de banco, se usa el ritmo sin reducción adaptativa de detecciones (espera de 0,02 s tras completar). La caducidad de visión de 0,8 s no cambia. Si el primer intento tarda demasiado o el robot carece de datos recientes, el movimiento se bloquea, incluso en simulación. No se debe aumentar la caducidad para ahorrar CPU.
- El vídeo web reutiliza JPEG durante un intervalo: objetivo de 10 fps normales y 5 con presión; no se reduce la frecuencia de captura. La caché reduce codificaciones redundantes entre clientes, no garantiza el ahorro. Cajas antiguas no se dibujan en nuevos JPEG. La interfaz puede mostrar el último fotograma mientras hay un fallo; comprobar edad y estado.
- El panel muestra modelos de Ollama ejecutando, en cola, preparados (residentes), no residentes o desconocidos si la consulta falla. No residente no significa desinstalado. YOLO/Vosk/Piper no se incluyen en el listado Ollama.
- BB8_ADAPTATIVO=0 permite desactivar la política de inferencia para una comparación aislada. La caché permanece activa (14 fps objetivo). No es exactamente V0.2.
- Aún no incorporamos ByteTrack, Depth Anything, YAMNet, Silero VAD ni descarga predictiva: se añadirán después de evaluar el margen de CPU y RAM.

## Medición comparativa
Copia monitor.py al Beelink mientras corre la V0.2, sin sustituir el resto de archivos. Desde otra terminal, con el panel abierto:
```bash
cd ~/pato
python3 monitor.py --segundos 60 --salida v02_reposo.csv
```
Después de instalar la V0.3, repite con la misma cámara, iluminación, escena, navegador, clientes conectados, otras aplicaciones y modelo YOLO:
```bash
python3 monitor.py --segundos 60 --salida v03_reposo.csv
python3 monitor.py --comparar v02_reposo.csv v03_reposo.csv
```
Los CSV se crean en modo exclusivo para no sobrescribir mediciones antiguas. Usa nombres distintos para pruebas con movimiento visual, simulación de navegación y conversación. Haz tres repeticiones por escenario y compara CPU media/p95, RAM, temperatura, inferencias sostenidas, edad y porcentaje de muestras con visión fresca, latencia HTTP y respuesta del modelo. Los tokens/s y tiempos de respuesta de una petición se consultan en /estado; monitor.py repite la última métrica y no debe usarse para promediar tokens/s por solicitud. Una merma de CPU a costa de detección insuficiente no es una mejora. Si la escena estable usa menos CPU pero las pruebas de navegación no mantienen el rendimiento previo, no promover la versión. No se ha medido el requisito del 20% de mejora.
