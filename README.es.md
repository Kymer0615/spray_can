<p align="center">
  <img src="docs/images/icon.png" width="112" alt="Icono de la app Spray Can">
</p>

<h1 align="center">Spray Can</h1>

<p align="center">
  <strong>Haz clic en cualquier cosa de tu pantalla sin tocar el ratón.</strong><br>
  Etiquetas para cada control, una cuadrícula para todo lo demás y OCR privado en el dispositivo para el texto que queda entre medias.
</p>

<p align="center">
  Funciona en macOS y Ubuntu · Gratuito y de código abierto (MIT) · 100 % en el dispositivo
</p>

<p align="center">
  🌐 <a href="README.md">English</a> · <a href="README.zh-Hans.md">简体中文</a> · <a href="README.zh-Hant.md">繁體中文</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a> · <strong>Español</strong>
</p>

```sh
brew install --cask kymer0615/tap/spray-can              # macOS
git clone https://github.com/Kymer0615/spray_can && spray_can/linux/install.sh   # Ubuntu
```

![Spray Can etiquetando una ventana y haciendo clic en un archivo](docs/images/element-demo.gif)

## Cómo funciona

1. Pulsa **⇧⌘J**. Cada botón, enlace, fila y campo recibe una etiqueta corta justo al lado de su texto.
2. Escribe la etiqueta. El puntero salta hasta allí.
3. Pulsa **Return** para hacer clic; púlsalo **dos veces** para hacer doble clic o **mantenlo** para hacer clic derecho.

Sin ratón, sin trackpad y sin buscar el cursor por la pantalla. Spray Can funciona igual en **macOS** (14 y posteriores) y en **Ubuntu** (GNOME on Wayland).

## Lo más destacado

<table>
<tr>
<td width="50%" valign="top">

### Etiquetas que no estorban
Cada etiqueta se coloca junto al texto de su elemento, nunca encima del texto o el icono en el que vas a hacer clic. Una sola etiqueta por elemento, incluso en listas y barras de herramientas muy densas.

<img src="docs/images/elements.png" alt="Etiquetas junto a cada elemento en una ventana de archivos">

</td>
<td width="50%" valign="top">

### Colores por etiqueta
Las etiquetas cercanas reciben colores claramente distintos y cada elemento se sombrea con el mismo color, así que cada etiqueta se empareja con su elemento de un vistazo. Escribe una letra y solo quedan las coincidencias. Cinco esquemas de colores, incluido uno apto para daltonismo.

<img src="docs/images/color-coding.png" alt="Colores de etiquetas antes y después de escribir una letra">

</td>
</tr>
<tr>
<td width="50%" valign="top">

### Una cuadrícula para todo lo demás
Lienzos, juegos, escritorios remotos, iconos sin etiqueta: pulsa **⇧⌘K** y llega a cualquier punto de cualquier pantalla.

<img src="docs/images/grid.png" alt="Etiquetas de cuadrícula cubriendo la pantalla">

</td>
<td width="50%" valign="top">

### Arrastra y haz capturas de pantalla
Pulsa **Space** para mantener pulsado el botón, escribe una segunda etiqueta para arrastrar hasta allí y vuelve a pulsar **Space** para soltar. Incluso maneja la herramienta de capturas del sistema.

<img src="docs/images/screenshot-demo.gif" alt="Hacer una captura con etiquetas de cuadrícula y Space">

</td>
</tr>
</table>

Y además:

- **Ve lo que la Accesibilidad pasa por alto.** El OCR opcional en el dispositivo etiqueta el texto visible en las apps que no exponen sus controles, en varios idiomas a la vez.
- **Modo de desplazamiento suave.** **⌃J** y luego **HJKL** o las flechas, con suavidad ajustable; cualquier otra tecla sale del modo y llega a la app. También funciona en VS Code y otras apps de Electron.
- **Respeta tus atajos.** ⌘C, ⌘V, ⌘W, el lanzador de apps y los demás atajos que Spray Can no usa siguen funcionando mientras las etiquetas están en pantalla.
- **Te sigue.** Cambia de pestaña, de ventana o de app (incluso con ⌘Tab) y aparecen etiquetas nuevas.
- **Nativo en cada sistema.** Una app en Swift y AppKit en macOS (Liquid Glass en macOS 26, interfaz en seis idiomas) y una extensión de GNOME Shell en Ubuntu.

## Cuatro modos

| Modo | Atajo | Para qué sirve |
| --- | --- | --- |
| **Elementos** | ⇧⌘J | Botones, enlaces, filas, campos y texto OCR |
| **Cuadrícula** | ⇧⌘K | Cualquier punto de cualquier pantalla |
| **Libre** | ⇧⌘L | Mover el puntero en pasos pequeños o de celda completa |
| **Desplazar** | ⌃J | Desplazamiento con HJKL, medias páginas, inicio y final |

Todos los atajos globales se pueden cambiar en Ajustes. Los atajos se escriben con las teclas del Mac; en Ubuntu, ⌘ es la tecla Super y los atajos predeterminados son ⇧Ctrl/⇧Super+J, K, L y Super+J, así que con [Toshy](https://github.com/RedBearAK/toshy) funcionan las mismas teclas físicas. Consulta [linux/README.md](linux/README.md).

**Dictado:** mantén ⌥Space, habla y suelta; las palabras se escriben donde está el cursor (Esc cancela). La voz se reconoce en tu ordenador: modelos de voz de Apple en macOS 26 y posterior, Whisper en Ubuntu. En un Mac con Apple silicon puedes cambiar a Whisper en **Ajustes → General → Dictado**: una descarga única de 630 MB, más precisa (sobre todo en chino), que detecta el idioma sola y también funciona en macOS 14 y 15.

## Chuleta

| Tecla | Acción |
| --- | --- |
| Escribe una etiqueta | Lleva el puntero hasta ella |
| **Return** | Clic · dos veces rápido: doble clic · mantener: clic derecho |
| `]` / `[` / `\` | Clic derecho / clic central / doble clic |
| **Space** o `=` | Mantener pulsado el botón para arrastrar; otra vez para soltar |
| Flechas · ⌥ flechas | Mover el puntero un poco · una celda completa |
| ⇧ flechas | Desplazar |
| **Esc** | Borrar las letras escritas y luego salir |

La lista completa, con las combinaciones de Emacs y vi, está en [SHORTCUTS.md](docs/SHORTCUTS.md).

## Hazlo tuyo

Los ajustes varían un poco entre sistemas: macOS tiene todo lo de abajo; Ubuntu cubre atajos, colores, tamaño de las etiquetas, cuadrícula, desplazamiento, clics y OCR.

![Ajustes de Apariencia](docs/images/appearance.png)

- Posición, tamaño y desplazamientos de las etiquetas, y fondos con Liquid Glass o lisos
- Colorear etiquetas con cinco esquemas, sombreado de elementos y opacidad del sombreado
- Suavidad del desplazamiento y dónde espera el puntero en el modo de desplazamiento
- Hacer clic en cuanto la etiqueta está completa, y Return dos veces para doble clic
- OCR activado o desactivado, y sus idiomas de reconocimiento
- Ajustes por app: OCR activado o desactivado, más tiempo límite de análisis para apps lentas y accesibilidad completa al abrir para apps basadas en Chromium como Spotify, en **Ajustes → Apps** o **Esta app** en la barra de menús
- **Análisis de apps:** comprueba lo bien que Spray Can lee las apps que elijas y aplica sugerencias tras revisar sus riesgos, como la accesibilidad mejorada para apps web (se prueba primero y solo se mantiene si ayuda)
- Todos los atajos globales, además de las teclas de vi opcionales

## Instalación

### macOS

```sh
brew install --cask kymer0615/tap/spray-can
open "/Applications/Spray Can.app"
```

Actualiza con `brew update && brew upgrade --cask kymer0615/tap/spray-can`; desinstala con `brew uninstall --cask spray-can` (las preferencias se conservan). También puedes descargar el ZIP universal desde [Releases](https://github.com/Kymer0615/spray_can/releases) y mover **Spray Can.app** a Aplicaciones.

Spray Can solicita:

1. **Accesibilidad**: para detectar controles, capturar las teclas de navegación y mover, hacer clic, arrastrar y desplazar.
2. **Grabación de pantalla** (opcional): solo para el OCR en el dispositivo y para encontrar el texto junto al que van las etiquetas.

Las versiones están **firmadas con el certificado propio del proyecto y no están notarizadas**. El mismo certificado firma todas las versiones, así que macOS conserva los permisos de Spray Can al actualizar (desde la 0.1.7). Si macOS bloquea el primer arranque, ve a **Ajustes del Sistema → Privacidad y seguridad → Abrir igualmente**. Los archivos de cada versión y sus sumas de comprobación SHA-256 están versionados; consulta las [instrucciones de publicación](docs/RELEASING.md).

### Ubuntu (GNOME on Wayland)

```sh
git clone https://github.com/Kymer0615/spray_can
spray_can/linux/install.sh
```

Sin sudo. El script configura el asistente en `~/.local/share/spray-can/` (entorno de ejecución y modelos de OCR: versión para GPU con NVIDIA y para CPU en los demás casos) e instala la extensión de GNOME Shell; después cierra la sesión, vuelve a entrar y ejecuta `gnome-extensions enable spraycan@kymer0615.github.io`. GNOME Shell 46–50 en Wayland; las sesiones X11 no son compatibles. No hace falta conceder ningún permiso. El asistente activa el interruptor de accesibilidad del escritorio para que Chromium, Electron y Firefox expongan sus controles; las apps de Chrome y Electron pueden necesitar además `--force-renderer-accessibility`. Detalles, notas sobre Toshy y solución de problemas: [linux/README.md](linux/README.md).

## Privacidad

Todo se ejecuta en tu ordenador. El OCR se ejecuta en local (Apple Vision en macOS, RapidOCR con PP-OCRv5 en Ubuntu); las capturas se procesan en memoria y se descartan justo después del análisis. Sin registros de capturas, sin analíticas, sin inferencia en la nube y sin cuenta. Si activas **Preparar las etiquetas de texto con antelación**, Spray Can también lee la ventana activa aproximadamente un segundo después de cambiar a ella (solo con el equipo conectado a la corriente), de la misma forma, y guarda el resultado solo en memoria. El **análisis de apps** lee una vez las ventanas de las apps elegidas, solo cuando lo inicias. El **dictado** usa el micrófono solo mientras mantienes su atajo; la grabación se elimina tras transcribirla y el texto nunca se registra. Lo único que Spray Can descarga por su cuenta es el modelo opcional de Whisper, desde Hugging Face, cuando pulsas **Descargar**.

## OCR

El OCR lee **varios idiomas a la vez**.

En macOS usa Apple Vision. Elige los idiomas y ordénalos en **General → Idiomas de reconocimiento de texto**. Los idiomas que comparten sistema de escritura (inglés, francés, español…) se leen juntos; cada sistema de escritura adicional (chino, japonés, coreano…) añade una pasada sobre la misma captura, así que el análisis tarda un poco más. De forma predeterminada, Spray Can selecciona los idiomas preferidos del sistema más el inglés. El reconocimiento lee solo la ventana de destino, y **General → Objetivos → Preparar las etiquetas de texto con antelación** (desactivado de forma predeterminada) puede leerla por adelantado para que las etiquetas de texto aparezcan al instante.

En Ubuntu usa PP-OCRv5 a través de RapidOCR (desactivado de forma predeterminada; actívalo en las preferencias). Con una GPU NVIDIA ejecuta el modelo de servidor, más grande, en la GPU (unos 0,2–0,3 s por ventana); si no, el modelo móvil en la CPU (1–2 s). El chino y el inglés se leen en una sola pasada.

El OCR detecta dónde está el texto, no si es clicable, así que una etiqueta de texto puede apuntar a un encabezado. Para iconos sin etiqueta y lienzos personalizados, usa la cuadrícula. Consulta [VALIDATION.md](docs/VALIDATION.md) para ver el estado de compatibilidad y pruebas.

## Compilar desde el código fuente

macOS: requiere **Xcode 26+**.

```sh
scripts/test.sh            # core tests + localization check
scripts/build.sh           # universal Release build
scripts/install-local.sh
```

Más herramientas: `scripts/render-docs.sh` (imágenes del README), `scripts/snapshot-labels.sh` (etiquetas sobre una ventana real), `scripts/integration-test.sh`, `swift scripts/ocr-smoke.swift`, `python3 scripts/check-localizations.py`. `SprayCanCore` contiene la máquina de estados de la sesión, la colocación de etiquetas y otra lógica pura; `Sources/SprayCanApp` contiene la app, la captura de eventos, la detección y las superposiciones. Consulta [AGENTS.md](AGENTS.md) y las [notas de arquitectura](docs/ARCHITECTURE.md).

Ubuntu: `linux/` contiene la extensión de GNOME Shell y el asistente en Python. Pruebas del asistente: `cd linux/helper && ~/.local/share/spray-can/venv/bin/python -m pytest`. `linux/extension/dev/` ejecuta un GNOME Shell aislado y sin interfaz gráfica para pruebas de extremo a extremo que nunca tocan tu sesión. Consulta las [notas de diseño de Linux](linux/docs/DESIGN.md).

## Estado

En macOS, Spray Can 0.1.26 funciona en macOS 14 y posteriores. El núcleo de navegación se ha sometido a pruebas de estrés con 1000 ciclos rápidos de activación, y un entorno de pruebas nativo completó 60 ciclos de clic con elementos y cuadrícula sin clics fallidos ni fugas de entrada. Las apps de terceros, varias pantallas, la pantalla completa y las versiones anteriores de macOS aún se están validando; consulta [VALIDATION.md](docs/VALIDATION.md).

La versión para Ubuntu (0.1.0) es nueva. Supera 37 pruebas del asistente y 32 comprobaciones de extremo a extremo en un GNOME Shell aislado, y se ha probado en Ubuntu con GNOME 50. Los monitores múltiples con escalado mixto, las apps Flatpak y las versiones de GNOME anteriores a la 50 aún se están validando.

## Comunidad

Se agradecen [incidencias e ideas de funciones](https://github.com/Kymer0615/spray_can/issues), pruebas y [contribuciones](https://github.com/Kymer0615/spray_can/pulls), sobre todo en cobertura de Accesibilidad, validación del OCR, diseño de interacción, documentación y pruebas con distintas apps.

<p>
  <a href="https://buymeacoffee.com/ziyang"><img src="docs/images/buymeacoffee.png" width="28" alt="Invítame a un café"></a>
  Si Spray Can te resulta útil, puedes <a href="https://buymeacoffee.com/ziyang">invitarme a un café</a>. El apoyo es opcional y nunca desbloquea funciones.
</p>

## Créditos

Implementación original e ilustraciones, publicadas bajo la [MIT License](LICENSE). Inspiración para el flujo de trabajo: [Scoot](https://github.com/mjrusso/scoot) · [Vimac](https://github.com/nchudleigh/vimac). No se incluye código fuente ni recursos visuales de ninguno de los dos proyectos.
