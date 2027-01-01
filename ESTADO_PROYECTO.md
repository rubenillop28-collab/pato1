# Continuidad del proyecto (enero 2027)
Hardware de prueba: Beelink SER3 Ryzen 3 3200U, 2 núcleos/4 hilos, 16 GB DDR4, Linux. Futuro Jetson ARM64. Pico 2 W prevista para cuerpo; firmware/watchdog físico sin validar. Mantener BB8_MOTORES=sim, panel local con SSH.
Ramas: v0.2 gestor; v0.3 visión adaptativa; v0.4 telemetría; v0.5 latencia/servicio; v0.6 contexto selectivo.
Referencia v0.3: 413 muestras, CPU 50.08%, p95 89%, visión máxima 943 ms. v0.4: 1111 muestras (1048 activas), CPU 45.64%, visión fresca 99.8%, texto 6.69 tokens/s a 1 hilo; 9 éxitos, 3 no exitosos. v0.5: 238 muestras (236 activas), CPU 53.12%, RAM 28.14%, visión fresca 100% en muestras activas, 5 éxitos de Qwen 1.5B a 2 hilos: 9.192 tokens/s, media total 10.107 s, prefill 8.446 s, generación 1.181 s, carga 0.471 s. Un trabajo en curso al exportar. Las cargas no son equivalentes, no se ha demostrado mejora general ≥20%.
Siguiente objetivo v0.6: reducir prefill manteniendo fidelidad contextual; A/B sobre las mismas preguntas (saludo, explicación independiente, recordar un dato y seguimiento, visión). Medir contexto, tokens, primer texto, carga, CPU, temperatura y frescura visual. v0.7: comparar motores con pesos idénticos y configuración controlada.
No se afirma prueba física, no se recomienda usar en público. GitHub: conservar ramas, no subir fotos, modelos, voz, memoria, CSV ni credenciales. Para reanudar en otra conversación, compartir este documento, ZIP de última versión y último CSV.

V0.7 incorpora comparación aislada Ollama vs llama.cpp CPU; la app sigue usando Ollama. Preparar con bash preparar_motor.sh y comparar con el Python del venv tras detener pato. No se ha comprobado rendimiento real de ninguno de estos cambios.

V0.8: paquete completo y revisión de integridad previa a ejecución, ocho módulos de pruebas y mínimo 88 casos, cancelación de movimiento en tick y parada al invalidarse visión. Mantiene motores y funcionalidades de v0.7; los modelos adicionales se posponen hasta tener una base operativa y mediciones.

V0.9. Adaptación local de conversación y contexto, sin cambios de control de movimiento. La v0.8 registró cinco consultas 1.5B y dos 3B de dificultad distinta. No se puede atribuir toda la diferencia al modelo. Pendiente medir con evaluar_dialogo.py --real en ambos órdenes y CSV bajo carga real. Mantener simulación.

V0.10. Comparación previa aislada de 16 casos por perfil: 6,76 s v08 y 3,55 s adaptativo, una salida truncada en adaptativo. Nuevo perfil natural y voz por frases, 119 pruebas locales. Pendiente A/B de audio real, CPU, temperatura, calidad y frescura visual.

v0.11. Telemetría previa v0.10, sesión 0a2fabb4: siete voces humanas progresivas, un turno de pitidos, ocho muestras visuales >800 ms y un TiempoSinDatos de Qwen VL de fondo. Se añaden audio web por petición escrita, prueba de sonido, registro del destino, menor prioridad de Piper y control de carga. Falta validar en Windows y Beelink.

Optimización sobre la misma v0.11. Se reutiliza Piper con respaldo CLI, precarga de respuestas fijas en RAM, medición de texto y WAV y contador de inicio en navegador. Objetivo de 500 ms pendiente de medición física. No se acelera el modelo Qwen por este cambio.

v1.0-alpha: referencia v0.11op. La guía actual es README.md. Solo simulación. Decisión por presencia, control de carga, notas SQLite, audio, web y extensiones opcionales. 156 pruebas, validación física y mejoras de latencia pendientes.

v1.1-alphaOP: base OP1. Ensayo aislado Ollama 16.14 tok/s, llama.cpp 16.06 tok/s, misma salida, ambos 2 hilos. Se conserva Ollama. Reparto visual en escena estable, aplaza memoria mientras infiere texto, instrumentación acumulativa, preparación condicional de Qwen y voz. 171 pruebas. Ver README.md para la versión vigente. Sin validación física.

v1.2-alphaOP parte de v1.1-alphaOP. Filtro de formato, precarga con presencia, marcado de ahorro de caracteres, medidas de voz y ZIP integrado. Ver README.md. 185 pruebas locales. Sin datos físicos de esta versión.
v1.3-alphaOP añade flujo de voz web, caché de WAV numéricos, residencia adaptable, medición de flujo y ajuste de visión en simulación. Ver README.md.
v2.0 · Base v1.3-alphaOP. Panel en panel.html, memoria inmediata, audio temporal en RAM y adaptadores acústicos opcionales. Simulación obligatoria. Ver README.md.
v2.1 · Base v2.0. Precarga escalonada de tres modelos, reintentos, TTL, hilos estables y comparador. Ver README.md. Simulación.

## Preparación de la v2.2

El panel confirma los tres modelos y muestra el estado del prefijo. Tras la carga escalonada y con margen, Qwen 1.5B recibe el mismo mensaje de sistema de conversación y un saludo sintético con un máximo de un token de salida. Se usa una conversación aislada, sin hablar ni guardar el saludo. La reutilización del prefijo depende de Ollama. El resultado indica que se completó la petición. Si se observa que el modelo sale de memoria se vuelve a preparar cuando haya margen. Se permiten tres intentos por residencia. BB8_PREFIJO=0 omite este paso. En v08 también se omite.

En simulación, la política de visión puede espaciar YOLO durante el calentamiento con imagen estable y reciente, sin emergencia ni navegación. La voz progresiva puede adelantar una cláusula larga al detectar una pausa con continuación. El tiempo del primer WAV se mide en el cliente local.

Ejecuta ~/monitor/venv/bin/python medir_v22.py con la cámara del panel visible. Espera hasta tres minutos por la preparación y muestra los bloqueos. Si se agota el plazo, vuelve a intentarlo o añade --sin-espera para medir el estado actual. No fuerza un arranque frío. El CSV de rendimiento añade arranque_listo, arranque_listo_s (primera preparación desde el inicio del planificador), arranque_prefijo, arranque_prefijo_ms y arranque_motivo. Revisa las dos filas abierta en latencia. Tras los 20 ensayos comparables, cambios_v22 registra tres preguntas adicionales dirigidas a 1.5B, 3B y 1.5B, con modelo observado, carga, contexto, primer texto y HTTP. El campo cambio compara inferencias observadas de la serie. Las preguntas difieren, por lo que la diferencia total no aísla el coste de conmutación. No se envían imágenes al modelo visual en esta prueba.

## BB-8 v2.3 · Guía de la prueba

Conserva el Beelink en el mismo perfil de energía de las pruebas anteriores. Mantén el servicio en simulación. El panel sigue siendo local. La Pico 2 W todavía no está conectada.

1. Deja que termine la preparación de Qwen 1.5B y 3B. El panel enseña por separado cada prefijo. La reserva espera los tres modelos, incluido el visual, antes de preparar el texto. Una petición sintética de un token por modelo se descarta sin hablar ni guardar mensajes. Ollama decide qué parte reutilizará. Los fallos tienen espera y un máximo de tres intentos por residencia. BB8_PREFIJO_3B=0 desactiva sólo el segundo. BB8_PREFIJO=0 omite ambos. BB8_COMPACTO=0 recupera el mensaje de sistema natural anterior.
2. Para comparar con la sesión anterior sin JPEG, cierra la vista de cámara y ejecuta ~/monitor/venv/bin/python medir_v23.py. Espera hasta tres minutos por la preparación, sin enviar preguntas durante la espera. Si agota el plazo revisa el bloqueo. --sin-espera permite medir el estado actual.
3. Repite con ~/monitor/venv/bin/python medir_v23.py --camara, sin abrir otra cámara web. El medidor pide hasta dos JPEG por segundo al panel local y los descarta. El ZIP incluye cinco CSV y ensayo.json con intervalo y contadores. El archivo de rendimiento cubre la sesión del servicio, incluso si contiene una prueba anterior. Filtra utc_epoch entre inicio_epoch y fin_epoch para aislar cada pasada. El historial y las cachés cambian entre pruebas. Para comparar con más rigor, repite invirtiendo el orden y con sesiones equivalentes.
4. Compara los tiempos de carga, contexto, primer texto y primer audio. El cambio entre modelos usa preguntas diferentes. ia_cambio_hilos compara con la última operación correcta del mismo modelo. Un cambio junto a una carga lenta es una pista, no demuestra causalidad. Las instrucciones detalladas conservan la ruta 3B. La caché nueva de conversiones sólo acepta unidades fijas y números enteros. Las preguntas abiertas siguen llegando a la IA.

### Margen para la Pico 2 W

El hilo de prueba se despierta cada 50 ms sin transmitir órdenes. Se calcula el retraso p95 y máximo de hasta 200 muestras. local_omitidos cuenta los periodos completos perdidos desde el comienzo del servicio. Una muestra con un periodo perdido o tres retrasos consecutivos mayores de 15 ms activan una alerta. La actividad secundaria se frena con presión de CPU, temperatura, RAM o retrasos. Se limita la codificación JPEG, se posponen tareas y se reduce el presupuesto de nuevas inferencias si falta margen crítico. El gestor optimizado limita a dos hilos las peticiones a los modelos previstos. La recuperación de hilos exige tres segundos de margen tras presión térmica o de CPU. Las protecciones de movimiento y la parada permanecen independientes.

El planificador estima al menos 3 GiB de RAM disponible tras cada precarga de pesos y conserva el límite porcentual previo. Esto no reserva memoria ni núcleos del sistema. El retraso medido es local. Cuando exista transporte real habrá que medir retardo de ida y vuelta, pérdidas, caducidad de órdenes y parada autónoma por falta de latidos desde la propia Pico antes de activar motores.
## Cambios de v2.4

En el ensayo aislado de Qwen 1.5B con la misma pregunta y 12 tokens, las ocho peticiones a dos hilos fijos promediaron 849 ms y las ocho alternas 5409 ms, excluyendo un calentamiento por bloque. Incluso las cuatro vueltas a dos hilos promediaron 4354 ms. El CSV no separa generación de otros gastos de transporte. La comparación no predice la latencia de voz.

Con BB8_SESION_ESTABLE=1 y BB8_HILOS_ESTABLES=1 se intenta conservar el número de hilos por modelo de texto, hasta dos y dentro de los límites anteriores. Si el perfil de protección está activo tras usar dos hilos, una conversación puede esperar hasta 1,2 s para recuperarse sin bloquear la parada. En condiciones críticas no espera. Si debe usar un hilo, continúa con uno hasta pasar 45 s sin una petición completada por ese modelo. Esto puede reducir la velocidad de generación en conversaciones largas. BB8_SESION_ESTABLE=0 recupera el criterio de la v2.3. La visión ligera automática también considera el margen local en escenas estables, sólo en simulación y sin prioridad de movimiento.

Compara con la v2.3 bajo el mismo perfil de energía y carga de cámara. En el ZIP de resultados revisa ia_eventos, en particular cambio_hilos, perfil_hilos, espera_perfil_ms, carga_ms, prompt_ms y primer_texto_ms. El resumen por consola usa el intervalo de la medición para los eventos de IA. La sonda sigue siendo local, sin enlace con la Pico. Las pruebas del programa usan dobles y simulaciones. El rendimiento de esta versión debe medirse en el Beelink.
## BB-8 v2.5 · Ensayo en simulación

En GitHub crea v2.5 desde v2.4. Sube los 72 archivos en la raíz y conserva .gitignore. Usa el instalador descrito más abajo desde una copia limpia de v2.4.

Tras el arranque deja el panel activo con el vídeo pausado. Mantén el mismo perfil de energía que en la prueba anterior. Desde ~/pato ejecuta

```bash
~/monitor/venv/bin/python medir_v25.py --camara
```

El ensayo valida simulación, servicio activo y ausencia de emergencia. Si termina la espera sin preguntas, consulta el motivo. Para medir en las condiciones actuales, añade --sin-espera. Comparte el ZIP de métricas que indica el programa. El resultado depende del equipo y del contexto. Mantén desactivados los motores reales.

### Cambios

- La protección, la escucha y la visión se mantienen activas. Tras inicializar YOLO, se da prioridad a los modelos durante un máximo de 70 s antes de iniciar la preparación opcional de voz, con presupuesto de 25 s. Las tareas de estudio y profundidad se habilitan después. La fase normal permite reintentos de Qwen si faltó margen. No se garantiza que los modelos estén preparados al cambiar de fase.
- La cuadrícula 4×4 compara brillo con el último análisis. Un cambio fuerte en una zona acelera la revisión. Con imagen tranquila en simulación y sin personas detectadas ni navegación, se espacian los intentos hasta 560 ms, con renovación anticipada por antigüedad. En preparación se alternan imágenes ligeras y completas. Sólo una detección completa y reciente puede habilitar movimiento simulado. Los cambios sutiles pueden pasar inadvertidos hasta la renovación. BB8_ZONAS=0 desactiva la cuadrícula.
- Con margen continuo de cinco segundos, el gestor puede recuperar dos hilos durante la conversación. Limita la promoción anticipada a una vez cada 90 s por modelo. Conserva los bloqueos y la recuperación previa tras reposo. BB8_RECUPERAR_SESION=0 desactiva la promoción anticipada.
- El CSV incluye fase25, zonas25, ligera25, completas25 y cpu_ollama_pid. Este último muestra el consumo normalizado por PID del árbol de Ollama. Identifica procesos, no el modelo ni la causa de su actividad. Contrasta las filas de observación con el intervalo de ensayo.json, los cambios de hilos, la edad de visión, los ciclos locales omitidos y primer_texto_ms. La sonda sigue sin medir una Pico real.

