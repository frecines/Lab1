# Reglas de diseño de la interfaz (para humanos y para Claude)

> Copiar este archivo como `CLAUDE.md` en cada proyecto que use el kit.

**Cuando se pida una pantalla, un gráfico o un cambio visual en esta app, usar el kit `ui/` (tokens.css, componentes.css, charts.js, app_base.js). No agregar librerías de UI ni colores fijos.**

## Colores
- Nunca escribir colores hexadecimales en HTML/JS/CSS de la app: usar variables de `tokens.css` (`var(--negro)`, `var(--serie-2)`, `var(--alta)`…).
- Los gráficos toman sus colores de `Charts.PAL` (que lee `--serie-1..10`). Máximo 4 series de color distinto a la vez; el resto en gris (`--serie-5`).
- Semántica fija: **rojo (`--alta`)** = crítico/error, **ámbar (`--media`)** = atención, **verde (`--ok`)** = correcto, gris = informativo/inactivo.
- Proporción 60-30-10: neutros / color de marca / acentos.

## Layout
- Cascarón: barra lateral oscura con ícono + etiqueta (máx. 6 ítems), título grande de la vista arriba a la izquierda, contenido en tarjetas redondeadas.
- Una vista = una `<section class="vista" id="vista-…">` enlazada con un `nav-item`.
- Inicio tipo panel: tarjeta destacada con degradé (`.hero-grad`) con la cifra principal, donut, 2-3 `.stat` con barra, lista de actividad y un gráfico de barras con el máximo resaltado.
- Botones de acción como tarjetas (`.accion`) con ícono pastel, título corto y una línea de ayuda. Acción principal en `.negro`.
- Lo primero que debe hacer el usuario (importar/cargar) va arriba del todo, numerado 1-2-3; los gráficos y resultados van después.
- Mensajes cortos, en español, orientados a la acción ("Cargue el Control de Proceso para ver este gráfico").

## Comportamiento
- Todo proceso que tarde más de ~1 s debe informar avance: `self.progreso(fracción, "texto")` (barra superior + píldora con %).
- Los errores se muestran con `Mensajes.error(...)`; nunca dejar excepciones sin capturar. Detalle técnico al `errores.log`.
- Si falta un dato para un gráfico, mostrar una tarjeta "Falta información" con el botón que carga ese dato.
- Transiciones suaves (fade/slide ≤ 350 ms); respetar `prefers-reduced-motion`.
- Cada gráfico: tooltip, leyenda clicable, unidades en el eje o tooltip, y botón de "versión clásica" solo si existe una.

## Código
- Python: lógica en una clase que hereda `AppWeb` (métodos = acciones); la página solo presenta. Datos a la página como dict/listas JSON simples (`api().resumen()`).
- JS: sin frameworks; funciones pequeñas; `Kit.alIniciar / alTerminar / alCambiarVista` como ganchos.
- Probar la interfaz con datos reales (o sintéticos) en un navegador antes de entregar.
