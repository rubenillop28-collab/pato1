# Estudio A/B de BB-8

## Instalación y ejecución

Crea v2.6 desde v2.5 en GitHub. Sube el contenido del ZIP a la raíz conservando .gitignore. El Beelink debe tener la rama local v2.5 que se quiere comparar y el servicio pato activo. En el repositorio limpio de v2.5 ejecuta

```bash
cd ~/pato
git fetch origin && git show origin/v2.6:desplegar_alpha.sh | bash
```

Usa el mismo perfil de energía, alimentación y ventilación. Cierra programas pesados y evita cualquier otro cliente de Ollama. El piloto de 48 consultas permite comprobar los modelos y el audio.

```bash
cd ~/pato
bash ensayo_ab.sh 1
journalctl -fu bb8-estudio
```

Cuando termine, verifica que pato está activo. El ensayo largo se inicia con el mismo procedimiento usando 8 en lugar de 1. No mezcles el piloto con la medición principal. Ctrl+C sale del visor del diario. El trabajo sigue aunque cierres SSH. Para interrumpirlo usa sudo systemctl stop bb8-estudio. La unidad temporal solicita el arranque de pato al salir. Verifica siempre con systemctl is-active pato y, si está inactivo, ejecuta sudo systemctl start pato. Límite global de 20 horas. Cada ejecución crea una carpeta local y un ZIP BB8_AB con fecha en ~/pato. El ZIP se actualiza al terminar cada tramo, incluso si falla. Comprueba completo en ensayo.json. Comparte únicamente el ZIP. En CMD de Windows

```cmd
scp robot001@192.168.1.140:~/pato/BB8_AB_*.zip "%USERPROFILE%\Downloads"
```

## Qué se controla

Durante la prueba se detiene el panel. El programa de medida corre como tu usuario en copias temporales de los dos commits locales. Usa los pesos de YOLO y Piper de ~/pato y el Ollama local del Beelink. Las preferencias BB8 personalizadas se omiten para igualar los valores predeterminados. La prueba falla si faltan pesos, cambia el perfil detectado o los identificadores de modelo, se pierde la residencia esperada o no hay margen de inicio. No ejecutes el ensayo en un servidor compartido. Se descargan de RAM los tres modelos previstos de BB-8 entre tramos sin borrar archivos. Si se detectan modelos ajenos se interrumpe la limpieza.

Cada bloque alterna qué versión va primero en cada condición. El orden de condiciones se invierte cada dos bloques. Cada tramo reinicia la aplicación, la memoria conversacional y el audio, con una preparación común de voz. Usa YOLO sobre una escena sintética de 640×480 con cambios de brillo y ruido, a unas 20 imágenes/s. No abre la cámara, el micrófono, altavoces ni puerto serie. Desactiva aprendizaje, precarga automática, conversaciones externas y servicio web. Ejercita la ruta de voz por el cliente Flask local con flujo progresivo. Los tiempos incluyen la aplicación y síntesis hasta recibir el primer WAV o el cierre, sin red ni reproducción. Para contrastar con el robot en simulación real usa después medir_v26.py --camara.

Frío significa que Ollama confirma ambos modelos de texto fuera de memoria. No se vacían cachés del sistema. En caliente se procesa un prefijo sintético con cada modelo, dos hilos y 2048 tokens de contexto, y se comprueba la residencia. Sólo los dos turnos de inicio (primero de 1.5B y primero de 3B) permiten comparar el arranque de cada modelo. El 3B va después del 1.5B. En el resto, la condición indica cómo comenzó el tramo. En cada pareja se repiten preguntas, orden y semilla. Hay reformulaciones, repeticiones literales, un tema nuevo por bloque y un seguimiento. El contexto acumulado puede diferir si las respuestas cambian.

## Interpretación

La variable principal es primer_wav_ms. resumen.csv separa condición, modelo, tipo y métrica. Delta negativo favorece v2.6. Se promedian diferencias emparejadas dentro de cada bloque y luego entre bloques. Los intervalos exploratorios del 95 % remuestrean bloques completos 2000 veces cuando hay al menos seis. Con pocos bloques no demuestran superioridad. El p95 sólo aparece desde 20 pares. Se excluyen del cálculo parejas sin dos respuestas correctas técnicamente, incluyendo recortes. Revisa también excluidos y el registro completo de errores. Una caída de latencia no justifica más recortes.

tiempos.csv contiene resultados individuales. turnos.json conserva únicamente textos de prueba y respuestas generadas para revisar exactitud, brevedad y continuidad. Las tablas de telemetría identifican cada tramo. Compara CPU, cambios de hilos, edad de visión, ciclos omitidos, ruido y zonas activas. La carga sintética no reproduce todas las situaciones de un bar ni mide una Pico real.
Extrae graficos.html del ZIP para ver las medianas de cada versión, los intervalos y las exclusiones sin conexión.
