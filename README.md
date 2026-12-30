# Router IA para Mac

Router IA organiza conversaciones por proyecto y reparte tareas entre Codex, Claude, Gemini y modelos locales. Incluye un panel de escritorio en Tk y una interfaz web embebida que se abre en el navegador.

Este proyecto se publica bajo la [licencia MIT](LICENSE).

## Inicio rápido

Necesitas Go 1.27.4 o posterior. Python 3.12 con Tk y Pillow hace falta solo para el panel de escritorio. La interfaz web funciona con el binario de Go.

```sh
cp agentes.example.json agentes.json
go build -o router .
./router -web
```

`./router -web` sirve la interfaz en `127.0.0.1`, genera un token de sesión y abre el navegador. Para no abrir el navegador automáticamente:

```sh
./router -web -no-open
```

Para el panel de escritorio:

```sh
python3 -m pip install -r requirements.txt
python3 -I panel.py
```

Instala e inicia sesión en las CLI que vayas a utilizar. La configuración inicial usa `codex`, `claude` y `agy`. Para probar sin utilizar las suscripciones, activa **Simular** en la web o marca **Simular sin IA** en el panel antes de enviar el primer mensaje.

Después de compilar también puedes abrir **Router IA.app** dentro de esta carpeta. Mantén todos los archivos juntos. El lanzador usa `.venv/bin/python3` si existe y, si no, el `python3` del PATH.

## Interfaz web

La interfaz web muestra las conversaciones, el proyecto activo, las respuestas de cada agente y el diff propuesto antes de guardar un archivo.

![Interfaz web de Router IA en tema oscuro](docs/web-dark.png)

En modo simulación cada agente propone un archivo de ejemplo. Revisa el diff y pulsa **Guardar archivo** o **Descartar**.

![Chat web con respuestas simuladas y diff de archivos](docs/web-chat.png)

El tema claro y el panel de ajustes permiten revisar agentes, modelos, instrucciones compartidas y consultas MCP.

![Ajustes de Router IA en tema claro](docs/web-light.png)

## Primer inicio desde GitHub

1. Escribe en **General** sin seleccionar carpeta. Para trabajar en un proyecto existente, escribe por ejemplo `Trabaja en /ruta/al/proyecto y actualiza el README`. Usa comillas si la ruta contiene espacios. También puedes pegar la ruta en su propia línea.
2. Elige el orquestador y marca los agentes. Puedes incluir al director. La opción **Automático** delega la elección entre los permitidos en agentes.json. El director usa el primero para planificar. Puedes escribir otro identificador compatible.
3. Escribe la tarea. **Simular sin IA** prueba la interfaz y propone archivos de ejemplo que puedes guardar de verdad. Por defecto las sesiones reales están activas al enviar. Marca la simulación antes de enviar si solo quieres probar el panel.
4. Revisa los cambios y guarda o descarta cada archivo. El verde indica adiciones y el rojo eliminaciones. La escritura es individual. Evita cambios simultáneos. Usa control de versiones.
5. Si una sesión vence, **Iniciar sesión** abre la CLI oficial en Terminal. macOS puede pedir permiso para controlar Terminal. Completa el acceso con tu cuenta personal.

## Trabajar sin selector de carpetas

El panel inicia en **General**. Las conversaciones se guardan en la base local y no se crea un proyecto para chatear. Al indicar una carpeta existente en un mensaje de General, el chat se vincula a ella con su historial. Al cambiar desde otro proyecto mediante una ruta se inicia un chat independiente. **Chat sin carpeta** vuelve a General.

El panel adjunta el README si lo mencionas y también archivos de texto o código compatibles nombrados mediante rutas relativas. Para otros archivos usa **Archivos**. No se comparte la carpeta completa. Las propuestas de escritura requieren revisión individual. En General solo se muestran respuestas de texto.

Si el mensaje comienza con «Crea un proyecto» en General, se prepara una carpeta nueva con nombre único en `~/Documents/Codex` al enviar en modo real. Para trabajar en un destino específico usa una carpeta existente.

El archivo **AGENTS.md** junto al panel reúne las reglas de Ponytail y Clean Code. El panel las lee en cada envío y las incluye en las instrucciones compartidas con el director y los agentes.

## Respuestas más rápidas

Para una consulta sencilla, elige **Codex** como orquestador y marca únicamente **Codex** en Agentes. Con un único modelo disponible, el router envía la solicitud directamente a esa IA. También funciona con otros proveedores si eliges un modelo concreto. Cuando toca actualizar el resumen del chat se conserva la fase de planificación.

Con varios agentes, cada respuesta aparece en el chat en cuanto está lista. El router espera a que terminen todos para comprobar conflictos antes de ofrecer cambios de archivos. Si un agente falla, puedes leer las respuestas recibidas aunque el turno quede marcado con error.

## Conversaciones por proyecto

**Abrir carpeta** identifica el proyecto por su ruta. La barra lateral permite volver a un proyecto anterior, abrir una conversación o empezar otra con **Nueva conversación**. El primer mensaje da nombre al chat. Los borradores se mantienen al cambiar de conversación mientras el panel esté abierto. Una tarea en cola vuelve al chat desde el que se envió.

**Ajustes y actividad** reúne los modelos, instrucciones, MCP, cuotas, límites y el registro de ejecución. Estos ajustes se comparten entre las conversaciones. Para continuar con otra IA basta con seleccionarla antes del siguiente envío.

El historial de texto se guarda en .cola.sqlite junto a la aplicación, sin cifrado adicional. No compartas esa base de datos. Las IA seleccionadas reciben el resumen guardado del chat actual y los mensajes recientes. Los textos largos pueden abreviarse. La simulación, los errores y las tareas pendientes no se incluyen en ese contexto.

El historial muestra los nombres de archivos y la cantidad de imágenes. Si necesitas que la IA vuelva a ver una imagen, adjúntala otra vez. Los archivos que sigan en el campo **Archivos** se leen de nuevo en cada envío. La aplicación no indexa automáticamente la carpeta del proyecto.

### Resumen automático

Al enviar un nuevo mensaje real, si hay 12 intercambios completados aún sin resumir o unos 12 000 caracteres de contexto reciente, el director actualiza el resumen junto con el plan. No se hace una llamada adicional. Se conservan normalmente los cuatro intercambios más recientes por separado, menos si son largos y siempre al menos el último. Los historiales extensos se procesan en bloques sucesivos.

El director combina la memoria previa con los intercambios antiguos para conservar objetivos, preferencias, decisiones, archivos, avances y pendientes. Los agentes reciben la versión actualizada. La aplicación no borra mensajes al resumir. Si el plan es válido pero falta el resumen o supera los 2400 caracteres, se conserva la memoria anterior y se reintenta al planificar. Puedes comprobar las actualizaciones en **Ajustes y actividad → Actividad**.

**Ver resumen** muestra la memoria guardada del chat o un ejemplo identificado si aún no existe. El resumen consume tokens dentro del presupuesto del director y puede omitir detalles. El ahorro depende de la longitud de los mensajes y del número de agentes. Reitera las condiciones críticas en el mensaje actual.

## Proveedores

La configuración predeterminada usa Codex, Claude Code y Antigravity (Gemini). Las CLI se ejecutan en directorios temporales con un entorno reducido sin variables de claves API. Respetan las cuentas y políticas que tengan configuradas. Revisa el uso adicional en tus planes. No hay tope estricto de tokens en CLI y cada llamada incluye contexto interno. Si falla una sesión, la tarea se detiene sin recurrir a la API. Para trabajar solo en local elige local en ambos roles, con tu servidor compatible activo y el modelo instalado.

Las instrucciones editadas en pantalla valen para la tarea. Para conservarlas usa **Editar agentes.json** y reabre el panel. En mcp puedes configurar consultas stdio como {"inventario":{"comando":["/ruta/servidor"],"herramienta":"listar","argumentos":{}}}. Un servidor MCP se ejecuta con los permisos y entorno de tu usuario. Usa configuraciones de confianza. La tarea, adjuntos y resultados MCP se comparten con los participantes. No envíes secretos.

## Terminal opcional

Desde esta carpeta ejecuta `./router -demo "Crear un blog"` o `./router -director codex -equipo claude,gemini "Proponer una arquitectura"`. Añade -leer con rutas relativas separadas por comas y -aplicar para confirmar escrituras. La configuración anterior de API está en api.json. Solo se utiliza si la eliges expresamente con -config api.json y puede generar cargos.

Compila con Go 1.27 usando `go build .`. Ejecuta `go test ./...` y `python3 -m unittest discover -v` para pruebas sin consumo. También puedes usar `make test`. La prueba opcional `ROUTER_LIVE=1 go test -run TestLive -count=1` consume cuota de Claude y Gemini.

## Presupuesto de tokens

El panel actualiza el consumo al terminar cada llamada, incluida la planificación. Acumula entrada y salida según los datos del proveedor, incluidos los tokens de caché cuando se informan. Si falta la cifra, ≈ indica que el acumulado contiene una estimación de texto visible. Las llamadas fallidas sin datos de uso pueden quedar fuera.

Escribe el máximo acumulado de cada proveedor y pulsa **Guardar límites**. Vacío equivale a sin límite y 0 lo excluye. Los límites y consumos se conservan en consumo.json hasta que pulses **Reiniciar**. Usa una sola ventana. El registro solo abarca tareas de este panel y no equivale al saldo de tu suscripción. La simulación no cobra tokens.

Antes de llamar se estima el tamaño del texto y se aparta una reserva configurable en agentes.json para el contexto interno. El orquestador recibe el margen estimado y decide el reparto. Si el director se queda sin saldo después de planificar, su trabajo pasa al agente con mayor margen. Si falta saldo para planificar, selecciona otro director. Una llamada CLI en curso puede exceder el límite. El router bloquea las siguientes llamadas hasta que haya presupuesto.

## Cuotas de las suscripciones

Pulsa **Consultar suscripciones** para ver el porcentaje restante y el próximo reinicio de cada ventana en la hora del Mac. Son datos de la última consulta. El consumo externo también puede modificarlos. Las suscripciones no indican un saldo exacto en tokens.

**Repartir según cuota** consulta las sesiones seleccionadas antes de cada ejecución real desde el panel. Se usa la ventana con menos saldo y se da hasta un 10 % de preferencia relativa si esa ventana se reinicia durante las próximas 24 horas. Los pesos indican al director qué proporción de trabajo asignar. El consumo efectivo depende del modelo y de la tarea. Se respetan los límites locales aunque se renueve la suscripción. Los proveedores locales no tienen cuota de suscripción y reciben un peso base de 100.

Si falta una lectura o hay una cuota agotada, ese proveedor queda fuera. Si ocurre con el director, se elige al agente disponible con mayor peso. Sin agentes disponibles se detiene la tarea. Desactiva el reparto por cuota para usar solo el presupuesto local. El modo simulado no consulta suscripciones.

Fuentes: Codex app-server account/rateLimits/read, Antigravity agy usage --json y la pantalla /usage de Claude Code. Los cambios de formato o idioma de Claude pueden impedir la lectura. El panel no lee credenciales directamente. Las consultas no envían archivos de proyecto.

### Reserva por suscripción

Con **Repartir según cuota** activo, ajusta **Reserva %** junto a cada suscripción y pulsa **Guardar límites**. El valor inicial es 20. Se aceptan enteros de 0 a 100. El 0 permite usar toda la cuota y el 100 deja esa IA en pausa. La reserva se guarda en consumo.json y se conserva al reiniciar el contador de tokens.

Con una reserva del 20 % y un saldo del 35 %, el reparto usa los 15 puntos disponibles por encima de la reserva. Si cualquier ventana llega al 20 % o menos, el proveedor queda fuera. En cada nueva tarea se comprueba de nuevo. Vuelve a participar cuando todas sus ventanas superan el umbral y su límite local lo permite. Si el director también ejecuta, se vuelve a comprobar después de planificar. Una llamada en curso puede cruzar el umbral. Desactivar el reparto según cuota desactiva la reserva.

## Cola automática y adjuntos

Pega texto o una captura con **⌘V** en la caja de tarea. También puedes usar **Pegar** o **+ Imagen**. Quita una miniatura con ×. Envía con **Enter** o **⌘ + Enter**. Usa **Shift + Enter** para insertar otra línea. Hasta cinco imágenes por tarea, convertidas a PNG con un máximo de 2048 píxeles por lado y 5 MB cada una. Se comparten con el director y los agentes elegidos. En local necesitas un modelo con visión.

Con **Repartir según cuota** activo y la simulación desactivada, si ningún agente elegido tiene saldo verificable suficiente, la tarea espera. El panel vuelve a consultar en el próximo reinicio comunicado más cinco segundos o en cinco minutos, lo que ocurra antes. La hora por sí sola no autoriza el envío. Se comprueban la cuota, las reservas y los límites locales guardados. Usa **Cola** para consultar, reintentar o quitar tareas. Las tareas interrumpidas durante su ejecución requieren revisión para evitar duplicarlas.

Mantén el panel abierto y el Mac despierto para ejecutar sin intervención. Puedes minimizarlo. Si lo cierras, la espera continúa al volver a abrirlo. El panel procesa una tarea a la vez. Si hay cambios de archivos, la cola espera tu aprobación o descarte. El router no ejecuta automáticamente instrucciones propuestas por los modelos.

La cola guarda en .cola.sqlite el texto, las imágenes, las rutas y la configuración de la tarea en tu Mac, sin cifrado adicional. No compartas ese archivo. Los archivos de proyecto se leen al ejecutar, y las consultas MCP se vuelven a ejecutar si hay que volver a planificar. Usa solo consultas sin efectos secundarios. Las tareas completadas o retiradas se eliminan de la cola.

## Licencia

Router IA se distribuye bajo la licencia MIT. Consulta el archivo [LICENSE](LICENSE).
