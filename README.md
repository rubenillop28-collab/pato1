# BB-8 v0.5 — latencia, telemetría y servicio (experimental)
Nueva copia de la versión 0.4; el ZIP no reemplaza los originales ni incluye la memoria o modelos del Beelink. Compatible por diseño con Linux x86-64 y Python 3.10+. ARM64 requiere instalar y verificar las dependencias nativas apropiadas; no se ha probado Jetson.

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



## Actualización 0.4 → 0.5 (sin reinstalar)
Desde GitHub, crear rama v0.5 basada en v0.4, extraer el ZIP y subir su contenido a la raíz, sustituyendo archivos homónimos. No incluir telemetría, memoria, fotos, credenciales ni modelos. Mantener los datos del Beelink.
En CMD Windows:
```cmd
ssh -L 5000:127.0.0.1:5000 robot001@192.168.1.140
```
En el Beelink, con todas las instancias manuales cerradas:
```bash
cd ~/pato
git status
git fetch origin
git switch -c v0.5 --track origin/v0.5
~/monitor/venv/bin/python -m unittest -v
```
Si ya existe rama local: git switch v0.5 y git pull --ff-only origin v0.5. Si Git avisa de cambios, detenerse y guardarlos; no usar reset --hard.
Arranque recomendado: `bash activar_servicio.sh` (como usuario normal, no sudo). Escribir SI cuando se solicite; el script hará sudo únicamente para instalar la unidad y gestionar systemd. Ejecuta las pruebas primero, conserva copia de la unidad anterior, se niega a sobreescribir drop-ins o a arrancar con puerto 5000 ocupado.
El servicio se ejecuta como tu usuario, en simulación, escucha solo en 127.0.0.1, y queda habilitado al iniciar Linux. Las actualizaciones Git se hacen manualmente; se mantiene arranque.py para uso opt-in anterior. No ejecuta instalar.sh ni pip. Para comprobar: systemctl status pato --no-pager; journalctl -u pato -n 50 --no-pager. Para detener: sudo systemctl stop pato. Para deshabilitar: sudo systemctl disable --now pato. Si la cámara/audio no tienen permisos sin sesión gráfica, revisar grupos video/audio y acceso al dispositivo; no se modifican permisos globales.
Si prefieres arranque manual, usa `BB8_MOTORES=sim ~/monitor/venv/bin/python -u app.py` con el servicio detenido. No ejecutes ambas instancias. Para volver a v0.4, detener servicio, cambiar rama, arrancar en simulación. El túnel SSH solo permite acceder al panel; ahora no es necesario mantenerlo para el proceso de aplicación.

## Cambios de rendimiento y diagnóstico
- Referencia v0.4 del usuario: 1.111 muestras, 1.048 activas tras excluir inicio/reposo: CPU 45,64%, p95 80%, RAM 27,9%, 3,26 inferencias/s; conversación CPU 60,88%; 9 trabajos OK, 2 error y 1 cancelado, todos los éxitos de texto 1.5B a 1 hilo; generación media 6,69 tokens/s. Tres trabajos terminaron al entorno de 30 s. La referencia v0.3 no tiene carga idéntica.
- v0.5: perfiles de hilos por texto, visión y plan: hasta 2 en condiciones favorables, 1 por defecto si coincide movimiento, presión CPU (muestra o EMA >=78%) o tarea de fondo. Los hilos son configurables y el presupuesto queda fijado al comenzar la petición. No es una cuota de CPU. No se toca la resolución ni precisión YOLO.
- El trabajo de fondo solo se admite con CPU <65%, visión fresca y reposo de interacción. Una vez iniciado, no se cancela por un pico aislado de CPU; se cancela por presión suavizada >=85% durante 2 s, falta de visión, interacción, RAM o temperatura. Fallos de estudio tienen 60 s de espera por objeto. Control físico y guardián no cambian.
- Mantener modelos de texto residentes 180 s tras uso si hay RAM; otros 90 s; se conserva liberación al llegar a presión y fondo descarga al terminar. No se añade precarga especulativa: se deja para después de validar latencia, con objeto de no desperdiciar CPU.
- El plazo de cada trabajo (120–180 s según función) incluye espera en cola y ejecución, y es independiente de espera sin recibir datos (90 s por defecto, configurable). La cancelación intenta cerrar el socket de esta petición mediante vigilancia, sin matar Ollama; el servidor puede seguir brevemente calculando. No se reintenta automáticamente una orden o un plan. Se distinguen cancelación, PlazoAgotado y TiempoSinDatos. Subir el timeout no hace que una IA sea más rápida.
- Se registran duración de preparación del prompt, tokens de entrada, duración de generación, tiempo al primer fragmento y al primer contenido visible; valores no enviados por Ollama se dejan vacíos. El tiempo al primer contenido incluye carga y procesamiento; no es tiempo hasta voz. Se conserva límite num_ctx 2048 y todos los ejemplos de identidad. Selector por reglas ampliado para preguntas complejas.
- Telemetría: CPU de Ollama por árbol de procesos (incluye descendientes llamados runner), normalizada sobre todos los hilos lógicos; RSS sumado, no memoria única. Los procesos inaccesibles, muy breves o no descendientes pueden faltar. Se registra cada segundo el estado de la última inferencia y los eventos nuevos que siguen en historial disponible, sin contenido de conversación. Los IDs no siempre terminan en orden; se deduplican por sesión.

## Descargar métricas
En el panel http://localhost:5000, tarjeta Telemetría: pulsa Descargar CSV para la sesión más reciente, o Ver sesiones y selecciona una anterior. No requiere abrir otra terminal. Sólo se exponen datos operativos; las rutas están protegidas por el mismo control de acceso del panel, sin permitir nombres de archivo arbitrarios. Los archivos siguen rotando (archivo actual + 3 copias de ~5 MiB). Una sesión antigua puede desaparecer al rotar. Se puede recuperar si todavía está en los registros.
Desde terminal:
```bash
python3 monitor.py --listar
python3 monitor.py --exportar --salida v05_$(date +%H%M%S).csv
python3 monitor.py --exportar --sesion ID_DE_SESION --salida recuperada.csv
```
No se sobreescriben archivos. La exportación web sincroniza rotación con el registrador; la exportación CLI concurrente puede perder alguna muestra en una rotación. Los CSV previos se pueden comparar sin cambiarlos.
```bash
python3 monitor.py --segundos 420 --salida v05_control.csv
python3 monitor.py --comparar v04_recuperado_005508.csv v05_control.csv
```
Hacer pruebas repetidas con misma iluminación, escena, preguntas, modelo, cámara, programas activos y navegador. Comparar CPU media/p95 y periodos >=85%, frescura de visión activa, respuesta por petición (deduplicar ID, usar eventos), prompt_ms, primer_texto_ms y tokens/s. No subir CSV a GitHub.
No se promete mejora de 20% hasta comparar en hardware. Se han probado sintaxis, lógica, exportación y transporte contra servidor HTTP local simulado, no Ollama real, cámara, servicio systemd real, Jetson ni hardware del robot.
