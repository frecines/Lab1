# Módulo QAQC

Aplicación de escritorio para el control de calidad (QAQC) de muestras, con dos módulos:
**Operación mina** (blastholes: blancos, duplicados, estándares, control externo, ratio de
inserción e informe Word) y **Perforación diamantina** (campañas de sondajes).

La interfaz es web (HTML/CSS/JS) dentro de una ventana nativa con **pywebview** (usa
Microsoft Edge WebView2, que ya viene con Windows 10/11); los cálculos y gráficos los hace
Python (pandas + matplotlib).

## Interfaz y control de fecha

La barra de opciones (páginas del módulo) está a la **derecha** y arriba hay una **cinta de accesos
directos** (cambiar proyecto, abrir carpeta, importar, procesar, parámetros, gráficos, Excel, informe
Word…). La interfaz usa siempre el tema claro.

`FECHA_LIMITE` (en `qaqc_config.py`) bloquea la aplicación con el texto «Falta algunos componentes».
La fecha de referencia se toma de **internet** (cabecera `Date` de Microsoft, Google, Cloudflare y
Wikipedia, `qaqc_licencia.py`), por lo que atrasar el reloj de la PC no permite seguir usándola. Sin
conexión se usa la fecha de la PC pero nunca una anterior a la última fecha ya vista en el equipo
(`%APPDATA%\ModuloQAQC\codbase.dat`, firmado). Para ampliar el plazo, cambiar `FECHA_LIMITE`.

## Base de datos SQLite (trabajo en red)

Cada proyecto tiene una base `05_Base_de_datos/qaqc.db` (SQLite, incluida en Python: no hay que instalar nada).
Al importar un archivo se copia a `01_Entradas` **y sus datos se guardan en la base**; la aplicación lee de la base
(la segunda apertura de un proyecto con 60 archivos de leyes pasa de ~2.7 s a ~1.1 s y no vuelve a leer los Excel/CSV).
- **Qué guarda:** diamantina: batch, leyes del laboratorio, densidad y Round Robin; mina: BD de leyes, reporte QAQC y
  control externo. Los archivos que se actualizan periódicamente (nuevo batch, nuevas entregas, nuevo Excel de
  densidad) reemplazan la versión anterior; el **historial de importaciones** (quién, cuándo, equipo, archivo, filas)
  queda en la base y se ve en la tarjeta «Base de datos» de la página Proyecto/Importación.
- **Solo el `.db`:** en la pantalla de inicio, «Abrir base de datos (.db)…» abre o reconstruye el proyecto en otra PC con
  únicamente ese archivo (también restaura la configuración, que la base guarda como copia).
- **Configuración** (parámetros, leyendas, bitácora, manual, estándares de mina): sigue en archivos del proyecto
  (`02_Parametros`, `03_Bitacora`) y se copia a la base cada vez que se guarda; si falta el archivo se restaura desde la base.
- **Varios usuarios:** poner la carpeta del proyecto en una unidad compartida de red. La base usa el modo de diario clásico
  (no WAL, que no es fiable en red), una conexión corta por operación y espera hasta 30 s si otro usuario está escribiendo.
  Evitar carpetas sincronizadas (OneDrive, Dropbox). SQLite sirve para equipos pequeños con escrituras ocasionales
  (importaciones); no para muchos usuarios escribiendo continuamente. Los archivos de configuración se comparten por la
  carpeta: si dos personas editan los parámetros a la vez, vale el último guardado.

## Recorrido inicial (guía)

Al abrir un proyecto nuevo (sin datos) aparece una bienvenida: «Para iniciar necesitamos tus archivos con
el batch, las leyes del laboratorio y, si los tienes, densidad y Round Robin». Se puede **Saltar** o
**Empezar recorrido**; este resalta el botón de cada paso («primero importa el batch en este botón…») y
marca ✓ cuando ya hay archivos cargados. Se puede marcar «No volver a mostrar» y se repite en cualquier
momento con el botón **Guía** de la cinta. La página *Proyecto* muestra la lista «Primeros pasos» y las
tarjetas de *Entradas* están numeradas (obligatorio / opcional). El módulo mina tiene su propia guía.

## Pantalla de inicio y proyectos

Al abrir la aplicación aparecen **dos botones**: *Operación mina* (blastholes) y *Perforación
diamantina* (campañas de sondajes). Cada módulo tiene **su propia carpeta de proyectos**
(se recuerda; por defecto `Documentos\Proyectos QAQC\Mina` y `...\Perforacion diamantina`).
Cada proyecto es una carpeta ordenada y numerada, con un `LEEME.txt` que explica su contenido:

```
<Carpeta de proyectos>/<Nombre>/
    LEEME.txt   proyecto.json   actividad.log
    01_Entradas/   01_BD_Leyes, 02_Reporte_QAQC, 03_Control_Externo          (mina)
                   01_Batch, 02_Leyes_laboratorio, 03_Densidad_y_leyendas, 04_Round_Robin   (diamantina)
    02_Parametros/ estandares.json (mina) · parametros.json, manual.json (diamantina)
    03_Bitacora/   ajustes_bitacora.csv (diamantina)
    04_Resultados/ Excel, Graficos/ (PNG), informes Word
    05_Base_de_datos/ qaqc.db (SQLite con los datos importados, historial y copia de la configuración)
```

**El proyecto es portable**: todo lo que necesita está dentro de la carpeta (archivos de entrada,
parámetros, estándares, bitácora, historial). Para trabajar en otra PC se copia la carpeta completa
y se abre desde el mismo módulo. Los archivos que se cargan se **copian** a `01_Entradas/` (el
original no se toca) y la aplicación siempre importa desde esa copia; al reabrir el proyecto se
cargan solos. *Cambiar proyecto / módulo* vuelve al inicio. Los proyectos de versiones anteriores se
renombran a este orden al abrirlos.

### Perforación diamantina
Pasos: Proyecto → Entradas → Parámetros → Datos → Ajustes → Resultados → LPD → Gráficos →
Densidad → Round Robin → Exportar. Calcula duplicados (hipérbola), blancos, estándares
(banderas ±2SD/±3SD/consecutivos), ratio de inserción, LD/LPD y densidad (±3SD iterativo).
- **Densidad:** en *Entradas* se importa el Excel maestro (hoja DENS) y, cuando hay mediciones nuevas, **Actualizar densidad…** lo reemplaza (el anterior queda en `_quitados`). Las **leyendas** de alteración y litología vienen incluidas (`dd_leyendas.py`) y se editan por proyecto en la página *Densidad* (agregar filas, importar Excel/CSV, plantilla descargable, restablecer); se guardan en `02_Parametros/leyendas.json`.
- **Archivos de laboratorio** en CSV, TXT, XLSX o XLS (también el batch). El **separador** se detecta
  solo o se fija en *Parámetros* (coma, punto y coma, tabulación, barra vertical u otro carácter); se
  aceptan números con coma decimal.
- **LPD**: gráfico interactivo de la ley original contra el error relativo (filtro por rango de
  `COD_LAB` o de batch, zoom, arrastre, tooltip con DDH y códigos). Se busca el LPD a mano y se guarda
  con *Setear LPD*, que actualiza los parámetros y recalcula. Los valores iniciales son los del
  informe y se pueden editar.
- **Ajustes (bitácora)**: omitir / intercambiar / cambiar control, con justificación; el dato crudo
  nunca se modifica («Original» vs «Con cambios»). Round Robin y estado de certificado se marcan a mano.
- **Informe Word** (*Exportar*): usa el formato del modelo (`plantillas/informe_diamantina.docx`, el
  informe de setiembre 2026 sin imágenes): memo, resumen, tablas 1 a 7, textos con las cifras
  calculadas, gráficos, densidad, conclusiones y Anexo 1. Se eligen los **batches** que entran en el informe (por defecto los del alcance de Parámetros; todos, rango o sueltos): todo se calcula solo con ellos y el archivo lleva el rango (`..._B19-30.docx`). Lo que no se deduce de los datos (envíos,
  causas, recomendaciones) se escribe en el formulario; lo que queda vacío aparece como «[completar]».
Pruebas con datos reales: `QAQC_DD_DATOS=<carpeta datos> python -m pytest tests`
(sin la variable se omiten solo esas pruebas).

## Uso (módulo mina)

```bash
pip install -r requirements.txt
python qaqc.py
```

1. **Importación**: seleccionar la BD de Leyes (hoja `General`) y el Reporte de
   Muestras QAQC (hoja `LEYES SGS`) —se copian al proyecto—, revisar el rango de
   `SAMPLE_ID` y los filtros de Malla / Reporte y presionar **Procesar datos**.
2. Las pantallas Blancos, Duplicados, Estándares, Control externo y Ratio de inserción
   muestran las tablas; cada botón de gráficos abre **un visor con una pestaña por
   elemento** (al pasar el mouse sobre un punto se muestra su `SAMPLE_ID`) y permite
   **Guardar PNG (300 dpi)** en `Resultados/Graficos`.
3. *Informe y exportar*: `Reporte_QAQC.xlsx` y el informe Word, en `Resultados/`.

## Parámetros de estándares (sin modificar el código)

Los valores de cada estándar (BV, MH y DE por elemento) ya no están en el código: se
guardan en **`estandares.json`** dentro de `02_Parametros` del proyecto (en versiones anteriores, junto al `.exe`; si esa carpeta no permitía escribir,
en `%APPDATA%\ModuloQAQC`). Se administran desde **Herramientas → Parámetros de
estándares** (o el botón en la pestaña *Estándares*):

1. La ventana abre en **solo lectura**. *Desbloquear edición* pide la contraseña
   (inicial: `qaqc`; **cambiarla en el primer uso** con *Cambiar contraseña*).
2. **Importar desde Excel**: acepta el mismo formato de `Estandares_2026.xlsx`
   (Estándar | Elemento | Valor Esperado BV: Media | Valor Histórico: Media, Std. Dev.).
   Muestra qué valores cambian antes de aplicarlos. Columnas opcionales: `Código` y
   `Descripción`.
3. También se puede editar a mano, **agregar** un estándar nuevo (p. ej. `STD-19`, tal
   como aparece en la columna CONTROLES) o **eliminar** uno.
4. **Guardar** pide confirmación, valida que MH y DE estén completos (BV vacío =
   "No Certificado") y registra cada cambio en **`historial_estandares.csv`**
   (fecha, usuario de Windows, estándar, elemento, campo, valor anterior y nuevo).
   Si ya había datos procesados, se recalculan automáticamente.
5. *Exportar a Excel* guarda los valores vigentes en el mismo formato (respaldo).

La pestaña *Estándares* muestra solo los estándares que tienen muestras en el rango
procesado; los controles `STD-xx` sin parámetros se avisan en el registro de actividad.

> La contraseña evita cambios accidentales, pero no es una protección fuerte: quien
> tenga acceso a la carpeta puede editar `estandares.json`. Para control real, dejar
> la carpeta del programa en una ubicación de red con permisos de escritura solo para
> el responsable de QAQC; los demás usuarios podrán usar la aplicación pero no guardar.

## Informe mensual en Word

Después de **Procesar Datos** (y, si corresponde, procesar el control externo en la
pestaña RMA), el botón **Generar Informe Word...** crea
`Informe_de_Control_de_Calidad_<Mes><Año>.docx` en la carpeta de salida, con la misma
estructura del informe de enero 2025:

- Memo (A, De, Fecha, Asunto, Anexos). "A" y "De" se recuerdan para el mes siguiente.
- Tabla 1 (lotes / ratio de inserción), Tabla 2 (duplicados), Tablas 3-4 (blancos),
  Tabla 5 (estándares), Tabla 6 (control externo), límites prácticos de detección y
  MRCs utilizados (con su CV): tablas de Word reales, con los mismos colores de la app.
- Los textos con números se llenan solos: cantidades, tasas de inserción, rango de
  tasas de error ("entre 0% para Mo y 12.74% para Zn"), elementos inaceptables,
  clasificación de sesgos y RMA, y un borrador de conclusiones.
- **Lo que requiere interpretación queda resaltado en amarillo** `[Interpretación]`
  para completarlo en Word (y luego quitar el resaltado).
- Análisis del acumulado (gráficos históricos por mes de los estándares) y
  **Anexo A** con todos los gráficos (opcionales). Unos 70-90 gráficos tardan ~15 s.

## Estándares con CV > 5% (valores referenciales)

Cada estándar tiene, por elemento, el **CV (%) del valor esperado BV** (RSD = desviación
estándar entre laboratorios / media certificada; columna *CV* en *Parámetros de
estándares*, se importa del Excel de estándares). Según los certificados de MRC
(Smee & Associates): CV ≤ 5% **Certificado**; 5-15% **Provisional** (usar con precaución);
> 15% **Indicativo** (no sirve para monitorear exactitud).

Los elementos con **CV > 5%**:
- **se grafican** (ventanas, histórico y Anexo), con el título "(valor referencial)",
  la línea BV punteada y la nota "Valor referencial (Provisional): CV del BV 5.80% > 5%";
- en el **cuadro resumen** aparecen sin sesgo y con Clase **REFERENCIAL**
  (se mantienen N° muestras, medias, límites y # / % fallidos fuera de MH ± 3DE);
- en el **informe Word** se explica el criterio del certificado, se listan en el texto de
  estándares y en las conclusiones, y la tabla de MRCs indica la categoría de cada elemento.

Con `Estandares_2026.xlsx`, Ag de STD-16, STD-17 y STD-18 (CV 5.80%, 5.68%, 5.96%) es
Provisional → referencial. STD-13/14/15 no tienen CV cargado y se evalúan como antes.
Umbrales en `qaqc_config.py` (`UMBRAL_CV_ESTANDAR`, `UMBRAL_CV_INDICATIVO`).

## Prueba en Spyder (antes de compilar)

1. **Instalar dependencias** (una sola vez). Abrir *Anaconda Prompt*, activar el entorno
   que usa Spyder y, en la carpeta de los archivos:
   ```
   cd C:\ruta\a\ModuloQAQC
   pip install -r requirements.txt
   ```
   (`pywebview` instala también `pythonnet` en Windows; si faltara WebView2:
   https://developer.microsoft.com/microsoft-edge/webview2/ )
2. Abrir `qaqc.py` en Spyder. Todos los `.py` y la carpeta `web` deben estar juntos.
3. **Ejecutar > Configuración por archivo** (Ctrl+F6) → marcar
   **"Ejecutar en una terminal del sistema externa"** → Aceptar. La ventana de pywebview
   abre su propio bucle de eventos y dentro de la consola IPython de Spyder suele
   colgarse en la segunda ejecución.
4. **F5**. Para ver los errores de la interfaz (consola del navegador) ejecutar con la
   variable `QAQC_DEBUG=1` (clic derecho → *Inspeccionar*).
5. Opcional, pruebas automáticas: `pip install pytest` y `python -m pytest tests`
   (con `QAQC_DD_DATOS=<carpeta datos>` también las de datos reales de diamantina).

Los estándares de mina (`estandares.json`, `historial_estandares.csv`) ahora se guardan dentro de
`02_Parametros` de cada proyecto (si el proyecto no tiene, se copian una vez los de la versión anterior). Las preferencias (carpeta de proyectos,
tema) se guardan en `%APPDATA%\ModuloQAQC\ajustes.json`.

## Ejecutable (PyInstaller)

Desde *Anaconda Prompt* (mismo entorno de Spyder), en la carpeta de los archivos:
**`build_exe.bat`** (instala dependencias y ejecuta `pyinstaller qaqc.spec`), o:

```
pip install pyinstaller
pyinstaller qaqc.spec --noconfirm --clean
```

Resultado: **`dist\Modulo QAQC.exe`** con el icono `Grid.ico`.

- `qaqc.spec` incluye la carpeta `web` y excluye Qt/GTK (ya no se usan). Con
  `UN_SOLO_ARCHIVO = False` se genera la carpeta `dist\Modulo QAQC\`, que abre más rápido.
- UPX está desactivado (falsos positivos de antivirus).
- El equipo donde se ejecute necesita **Microsoft Edge WebView2 Runtime** (preinstalado en
  Windows 11 y en Windows 10 actualizado).
- Los errores técnicos (el .exe no tiene consola) se guardan en `%USERPROFILE%\QAQC_errores.log`.

### Optimizaciones para el ejecutable

| | Antes | Ahora |
|---|---|---|
| Lectura del Reporte QAQC (19 MB, 83.000 filas) | 12,8 s, ventana "No responde" | ~3 s (lector `calamine`, sólo 6 columnas), en segundo plano con barra de progreso |
| Importaciones al iniciar | 1,3 s | 0,3 s (matplotlib se carga al abrir el primer gráfico; interfaz precompilada) |
| `.ui` | leído en tiempo de ejecución desde la carpeta actual | compilado a `ui_qaqcbs.py` (no depende de archivos externos) |
| Errores sin consola | `traceback.print_exc()` con `sys.stderr = None` hacía fallar el .exe | se escriben en `QAQC_errores.log` |
| Dependencias | incluía `statsmodels` (+ scipy, ~100 MB) | eliminadas; `qaqc.spec` excluye tkinter, scipy, QtWebEngine, QML, etc. |

Compilación y ejecución verificadas en Linux con PyInstaller 6 y los archivos reales
(`BD_20241225.xlsx` y `00- REPORTE DE MUESTRAS QAQC-2024.xlsx`); el .exe de Windows
debe compilarse en Windows.

## Estructura

| Archivo | Contenido |
|---|---|
| `qaqc.py` | Punto de entrada: ventana pywebview |
| `qaqc_licencia.py` | Fecha límite de uso con la fecha de internet (anti-retroceso del reloj) |
| `web/` | Interfaz: `index.html`, `app.css`, `nucleo.js` (componentes), `inicio.js` (módulo y proyecto), `mina.js`, `diamantina.js` |
| `app_api.py` | API que llama la interfaz: proyectos, diálogos de archivo y sesión del módulo abierto |
| `web_util.py` | DataFrame → tabla JSON, figura matplotlib → PNG con puntos para tooltips |
| `qaqc_db.py` | Base de datos SQLite del proyecto (importación, historial, multiusuario, copia de la configuración) |
| `qaqc_proyecto.py` | Carpeta de proyecto numerada (`01_Entradas`…`04_Resultados`, `LEEME.txt`, `actividad.log`) |
| `mina_sesion.py` | Módulo mina: importación, procesamiento, gráficos, control externo, informe |
| `qaqc_calc.py` | Lectura, unión, cálculos y reportes de mina (sin interfaz, se puede usar desde scripts) |
| `qaqc_plots.py` | Gráficos de mina (una función por tipo) |
| `qaqc_config.py` | Parámetros fijos de mina: límites de detección, umbrales y fecha límite |
| `qaqc_estandares.py` | Estándares de mina (`estandares.json`), importación/exportación Excel e historial |
| `qaqc_informe.py` | Informe mensual en Word (python-docx) |
| `dd_sesion.py`, `dd_estado.py` | Módulo diamantina: lo que usa cada pantalla / carga del proyecto |
| `dd_params.py`, `dd_leyes.py`, `dd_calc.py`, `dd_densidad.py`, `dd_roundrobin.py` | Motor de diamantina (parámetros, CSV del laboratorio, cálculos, densidad, Round Robin) |
| `dd_plots.py`, `dd_export.py`, `dd_informe.py` | Gráficos, exportación (Excel/PNG) e informe Word de diamantina |
| `plantillas/` | `informe_diamantina.docx`: modelo del informe (estilos, encabezado, tablas) |
| `Grid.ico` | Icono del ejecutable |
| `qaqc.spec`, `build_exe.bat` | Compilación con PyInstaller |
| `tests/` | Pruebas: `test_qaqc.py` (mina), `test_diamantina.py` (motor), `test_web_api.py` (API); `servidor_dev.py` sirve la interfaz en un navegador para pruebas |

Los estándares de mina se actualizan desde la aplicación (ver arriba); los límites de
detección y umbrales, en `qaqc_config.py`.

## Cambios respecto a la versión anterior

### Errores corregidos

- **Lista de errores de Duplicado de Campo**: se generaba con los datos de
  *Duplicado de Pulpa* (`BD_PULPAF`) en vez de `BD_OrigF`, tanto en la tabla como en
  el Excel.
- **QQ-Plot RMA de Mo**: graficaba los cuantiles de **Ag**.
- **Gráficos RMA borraban datos**: `RMAPlot` hacía `self.BD_RMA = self.BD_RMA.dropna(...)`
  elemento por elemento, por lo que después de verlo los QQ/RD, el reporte y el ratio de
  inserción trabajaban con menos muestras.
- **Línea "RMA Trend"**: era una regresión por mínimos cuadrados (OLS); ahora es la
  recta RMA (eje mayor reducido), consistente con el sesgo informado
  `(1 − DE(Certimin)/DE(SGS))·100`, que además se calcula sólo con pares completos.
- **Tooltips de Duplicados** (DC/RG/DP): mostraban el `SAMPLE_ID` de otra fila (se usaba el
  índice del subconjunto "error / sin error" sobre la tabla completa).
- **RD-Plot**: los puntos se dibujaban en `x = media móvil del promedio` (desplazados de su
  posición real) y la "media móvil" era una línea que unía todos los puntos. Ahora: puntos
  en (promedio, RD) y línea = media móvil del RD (`VENTANA_MEDIA_MOVIL_RD`).
- **Signo del RD** de Rechazo Grueso era (duplicado − original) mientras DC y DP usaban
  (original − duplicado); ahora todos usan (original − duplicado).
- **Clasificación de sesgo**: un sesgo de exactamente ±5 % (o ±10 %) quedaba como
  INACEPTABLE. Además se usaba el valor centinela `99` para "no certificado", que se
  confundía con un sesgo real de 99 %.
- **Muestras sin par / sin ley**: se contaban como "aprobadas" en el % de fallos
  (y en duplicados, si faltaba una de las dos leyes, MIN = MAX = la que existía). Ahora el %
  se calcula sólo con pares válidos y `N° Muestras` es la cantidad de pares válidos.
- **Importación RMA**: si existía la columna `G0040MCR1` se intentaba borrar `G0095MCR1`
  (ya borrada) → error. También fallaba si no existía la columna destino.
- **Filtros de Malla / Reporte**: comparaban texto contra números (p. ej. `"100"` vs `100`)
  y el filtro se ignoraba sin avisar. Ahora se eligen de una lista con los valores del archivo.
- **Valores con `<` o `>` no listados** (p. ej. `<0.01`) quedaban como texto y rompían
  los cálculos; ahora `<x` → x/2 y `>x` → x.
- **El programa no arrancaba fuera de Spyder**: faltaba `app.exec_()` y el `.ui` se buscaba
  en la carpeta actual en vez de junto al script.
- **Botón "Histórico"** estaba habilitado antes de procesar los datos (error al presionarlo).
- **Ratio de inserción** sólo se habilitaba después de exportar el reporte RMA, y con
  Año y Mes iguales (o vacíos) se perdía una columna del cuadro. Ahora se habilita al
  procesar (el control externo cuenta 0 si no se procesó) y valida Año/Mes.
- Regresión de la muestra precedente usaba `model.params[1]` (posicional, obsoleto en
  pandas 2 y eliminado en pandas 3) y fallaba con valores vacíos.
- `QQ-Plot` con algún valor vacío devolvía todos los cuantiles `NaN`.
- Se eliminaron los `print` y los CSV de depuración (`RMA2.csv`, `RMA3.csv`,
  `RMAentrada.csv`, `RMAsalida.csv`) que se escribían en cada ejecución.

### Optimización

- De ~5.800 líneas en un solo archivo a ~1.430 en cuatro módulos: cada gráfico
  estaba copiado 6 veces (una por elemento) y cada grupo de gráficos 3 veces
  (DC/RG/DP, CHNB/CHNM/CHNA). Ahora hay una función por tipo de gráfico.
- Las constantes (medias, BV, DE, límites) estaban duplicadas en `NewCol` y `REPORT`;
  ahora están una sola vez (`qaqc_config.py` y `estandares.json`).
- Se eliminó la dependencia de `statsmodels`.

### Interfaz

- Ventana redimensionable (layouts en vez de posiciones fijas). Antes la tabla
  "Reporte por Estándar" estaba fuera del área visible.
- Flujo en 3 pasos: *Archivos → Rango y filtros → Procesar*. Los botones
  "Selección Rango", "Unión de BD", "Generación de Columnas" y "Generar Reporte" se
  reemplazaron por **Procesar Datos** + **Exportar Reporte Excel**.
- Filtros de Malla y Reporte como listas desplegables; rango con validación numérica.
- Registro de actividad con hora y errores en rojo; cursor de espera durante los procesos;
  los errores se muestran en un mensaje sin cerrar la aplicación.
- Gráficos agrupados en una ventana con pestañas, con barra de herramientas de matplotlib.
- Carpeta de salida configurable y opción para no guardar los PNG (más rápido).
- Ambos reportes de estándares (por analito y por estándar) en sub-pestañas.

### Verificación con los archivos reales

Con `BD_20241225.xlsx` y el Reporte QAQC 2024, los % de fallos de blancos, duplicados y
estándares y los sesgos coinciden **exactamente** con la versión original (0 diferencias).
La única diferencia es la lista de errores de Duplicado de Campo: la versión original
mostraba 1 muestra (613354, que es de Pulpa) en lugar de las 15 muestras que realmente
fallan en Cu.

Los filtros de Malla y Reporte muestran sólo los valores con muestras en la BD de Leyes
cargada (59 mallas y 146 reportes en vez de 785 y 1.150) y permiten buscar escribiendo.

Los controles `STD-10`, `STD-11` y `STD-12` del reporte 2024 no tienen parámetros cargados,
por lo que no se evalúan (el registro de actividad lo avisa); se pueden agregar desde
*Parámetros de estándares*.

### Nota

`FECHA_LIMITE` en `qaqc_config.py` (1 de diciembre de 2026) mantiene el bloqueo por fecha
de la versión original; poner `None` para desactivarlo.

## Estilo de los gráficos

- Un solo estilo para Mina y Perforación diamantina (`estilo_graficos.py`): títulos con indicadores (chips), bandas ±2SD/±3SD muy tenues, etiquetas directas en las líneas.
- **Estilo de gráficos** (botón arriba a la derecha): tamaño de puntos, textos y líneas, intensidad del sombreado, mostrar/ocultar el sombreado y los códigos de muestras erróneas (los duplicados nunca llevan códigos). Se guarda en el equipo y se usa en pantalla, PNG e informes Word. «Restablecer predeterminado» vuelve a los valores iniciales.
- Al generar un informe se puede elegir **gráficos clásicos** (estilo anterior).
- Gráficos adicionales (marcados con ★, solo en la aplicación, no van al informe): diamantina — resumen del periodo, sesgo de estándares, matrices de precisión y contaminación, error por batch, CUSUM y Levey-Jennings; mina — Bland-Altman del control externo y sesgo de estándares.
- En el informe de diamantina, lo que debe completar el geólogo QAQC (comentarios, conclusiones, campos vacíos) sale como texto amarillo entre corchetes `[ ]`.

## Configuración en un solo libro, consultas y exportación por batches (diamantina)

- **Parámetros → Descargar / Importar libro de configuración**: un Excel con las hojas Parametros, Estandares y Leyendas (`dd_configuracion.py`). Se edita la columna amarilla y se importa; antes de aplicar se muestran los cambios y se valida todo. Si el libro trae solo algunas hojas, lo demás no cambia.
- **Consultas**: listas hechas (blancos fallidos, duplicados con error, estándares fuera de límite, resumen y tasa de error por batch, controles por sondaje, leyes altas) con filtro de elemento, versión y batches, y exportación a Excel (`dd_consultas.py`).
- **Exportar**: Excel y PNG usan la misma selección de batches que el informe Word.

## Elementos adicionales (diamantina)

Además de Cu, Ag, Mo, As y Zn se pueden agregar otros elementos (Au, Fe, S…) desde **Parámetros → Elementos → Agregar elemento** o con filas `ELEMENTO` en el libro de configuración. Cada uno lleva su unidad (% o g/t), su divisor para Round Robin y, opcionalmente, su propio método de análisis. Hay que completar su LD, máximo, LPD y mejor valor (BV). Los datos del laboratorio deben traer la columna `Símbolo|método` (por ejemplo `Au|FA350`).

Tablas, gráficos, consultas, Excel y Round Robin usan todos los elementos. El informe Word conserva el cuerpo del modelo (elementos base) y agrega un **Anexo 2** con las tablas y gráficos de los adicionales. Los elementos base no se pueden quitar.

## Operación mina: parámetros, elementos, libro de configuración y consultas

- **Parámetros → Límites** (`mina_parametros.py`): límites de detección por elemento (blanco fino, blanco grueso, laboratorio, duplicados), factores, pendientes y umbrales, guardados dentro del proyecto. Se pueden agregar elementos adicionales (columna de la BD de leyes, etiqueta y texto del informe); se evalúan en blancos, duplicados, Q-Q, RD, tablas, informe y consultas. Los estándares y el control externo siguen con los elementos de fábrica.
- **Libro de configuración** (`mina_configuracion.py`): un Excel con las hojas Parametros y Estandares. Importarlo muestra los cambios y valida; cambiar estándares exige la contraseña de estándares.
- **Consultas** (`mina_consultas.py`): siete listas hechas (blancos fallidos, duplicados con error, estándares fuera de límite, conteo de controles, error por mes, leyes altas…) con exportación a Excel.
- El ícono de la aplicación es hexagonal (`Grid.ico`, `web/icono.png`).

## Laboratorio secundario (diamantina)

Determinación del nivel de precisión laboratorio primario – laboratorio secundario (módulo `dd_labsec.py`):

- **Entradas** (carpetas `05_LabSec_Batch`, `06_LabSec_Resultados`, `07_LabSec_Informe`): el Excel `BATCH_LAB_SEC` (une `MUESTRA LAB2` del primario con `COD_LAB_SEC`
  del secundario y el tipo `QAQC`), los Excel de resultados del secundario (XLSX/XLS, el mismo contenido en distinto formato: se usa uno solo) y el informe
  de ensayo en PDF (requiere `pypdf`).
- **Códigos de servicio**: Parámetros → *Laboratorio secundario* guarda la lista validada (`CÓDIGO;Analito;nivel;Método`; también en el libro de configuración,
  sección `LAB_SEC`). Si el PDF o el Excel trae un código que no está en la lista, o con otro método, se muestra y se escribe en el informe una advertencia para
  validar el método de ensayo o agregar el código. Nivel `traza`/`mena`: se usa mena cuando el valor de traza excede su límite (`>`).
- **Cálculo**: pares ASSAY primario vs secundario, método hiperbólico con los parámetros del duplicado de pulpa y regresión RMA (pendiente, intercepto, R², sesgo).
  El filtro de batches usa el batch del proyecto (el del laboratorio primario).
- **Página «Lab. secundario»**: advertencias, resumen, muestras por sondaje, gráficos (hipérbola y RMA van al informe; ★ Q-Q, RD y Bland-Altman solo informativos) y Excel.
- **Informe Word**: sección 4.0 (las conclusiones pasan a 5.0) solo si hay pares en los batches elegidos.
