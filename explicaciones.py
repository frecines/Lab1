# -*- coding: utf-8 -*-
"""Explicacion breve de cada grafico: que muestra y como se genera (se ve en la aplicacion bajo el grafico)."""

# clave -> (que muestra, como se genera)
GRAFICOS = {
    "Duplicados": ("Qué tan parecida es la ley del duplicado a la de la muestra original (precisión del muestreo y del laboratorio).",
                   "Cada punto es un par: valor menor en X, mayor en Y. La curva roja es el límite hiperbólico f(x)=√(m²x²+b²) con m=(2+e)/(2−e) y b=LPD×F; "
                   "los pares sobre la curva (círculos rojos) son errores. TE = errores ÷ pares."),
    "Blancos": ("Si el laboratorio o la preparación contaminan: un blanco debería salir cerca del límite de detección.",
                "Cada punto es un blanco en orden de envío. El límite seguro es el factor × LPD; los blancos sobre ese límite son fallos y TE = fallos ÷ blancos."),
    "Estándares": ("Exactitud: si el laboratorio reproduce el valor certificado del estándar y si deriva en el tiempo.",
                   "Cada punto es un estándar en orden de envío, con la media y las bandas ±2SD (ámbar) y ±3SD (rojo) calculadas con los propios datos. El sesgo compara la media con el valor certificado (BV)."),
    "LPD": ("Ayuda a elegir el límite práctico de detección: desde qué ley el error relativo de los duplicados se estabiliza.",
            "Cada punto es un par de pulpa: error relativo |original−duplicado| ÷ promedio × 100, frente al promedio del par (escala logarítmica)."),
    "★ Resumen del periodo": ("Estado de precisión, exactitud y contaminación de un vistazo.",
                              "Toma el peor caso de cada tabla de resultados (mayor TE o mayor sesgo) y lo clasifica con los mismos rangos del informe."),
    "★ Sesgo de estándares": ("Todas las desviaciones frente al certificado, por estándar y elemento.",
                              "Barras con el sesgo % = (media − BV) ÷ BV × 100; verde ≤ 5 %, ámbar ≤ 10 %, rojo > 10 %."),
    "★ Matriz de precisión": ("Semáforo de la tasa de error de cada duplicado y elemento.",
                              "TE de cada tabla de precisión; haga clic en una celda para abrir su gráfico."),
    "★ Matriz de contaminación": ("Semáforo de la tasa de error de los blancos por elemento.",
                                  "TE = blancos sobre el límite ÷ blancos; verde ≤ 5 %. Haga clic en una celda para abrir su gráfico."),
    "★ Error por batch": ("Qué lote empeora: tasa de error de los duplicados batch a batch.",
                          "Se agrupan los pares por batch y se calcula TE = errores ÷ pares; el número sobre cada barra es el N de pares."),
    "★ CUSUM del estándar": ("Deriva lenta del laboratorio que la carta de control no muestra.",
                             "Suma acumulada de las desviaciones z=(valor−media)/SD menos una tolerancia k=0.5; si C+ o C− supera 5 hay deriva."),
    "★ Levey-Jennings (z)": ("Todos los estándares en una escala común (desviaciones estándar).",
                             "Cada valor se convierte a z=(valor−media)/SD; las bandas son ±2 y ±3 SD."),
    "★ Q-Q de duplicados": ("Si originales y duplicados tienen la misma distribución de leyes.",
                            "Se comparan los percentiles 0–100 de ambas series; sobre la línea roja (Y=X) son iguales."),
    "★ RD-Plot de duplicados": ("Cómo cambia la diferencia relativa del par según la ley.",
                                "RD = 200×(original−duplicado)/(original+duplicado) frente al promedio del par; la línea cobre es la media móvil."),
    "★ Precedente vs blanco": ("Si un blanco se contamina con la ley de la muestra que lo precedió (arrastre).",
                               "Cada punto es un blanco: ley de la muestra anterior en X y ley del blanco en Y. En rojo, los que superan el límite; pase el mouse para ver su código y el de la anterior."),
    "★ Histórico de estándares": ("Evolución de cada estándar batch a batch frente al certificado.",
                                  "Se promedia cada estándar por batch y se expresa en % de su valor certificado; la banda verde es ±5 %."),
    # laboratorio secundario
    "Hipérbola Max–Min": ("Si el laboratorio secundario reproduce lo del primario con el criterio del duplicado de pulpa.",
                          "Cada punto es una muestra re-ensayada (menor valor en X, mayor en Y) con el límite hiperbólico de pulpa; sobre la curva es error."),
    "Regresión RMA": ("Sesgo sistemático entre ambos laboratorios.",
                      "Regresión de eje mayor reducido (pendiente = signo × SD(y)/SD(x)); sesgo = (1 − SD(y)/SD(x)) × 100; la línea gris es Y=X."),
    "★ Q-Q": ("Si ambos laboratorios dan la misma distribución de leyes.", "Percentiles 0–100 del primario frente al secundario."),
    "★ RD-Plot": ("Diferencia relativa entre laboratorios según la ley.", "RD = 200×(primario−secundario)/(suma) frente al promedio del par."),
    "★ Bland-Altman": ("Concordancia: diferencia relativa de cada par frente a su promedio.",
                       "Línea verde: sesgo medio; líneas ámbar: ±1.96 SD; en rojo los pares fuera de ese rango."),
    # mina
    "cusum": ("Deriva lenta del estándar.", "Suma acumulada de z menos k=0.5; hay deriva si supera 5."),
    "lj": ("Estándar en escala z.", "z=(valor−media)/SD con bandas ±2 y ±3 SD."),
    "err_lab": ("Qué reporte del laboratorio empeora.", "TE = errores ÷ pares de los duplicados agrupados por reporte."),
    "err_rel": ("Error relativo de los duplicados según la ley.", "|RD| de cada par frente al promedio (escala log)."),
    "matriz": ("Semáforo de precisión y contaminación por elemento.", "TE de cada duplicado y blanco; umbrales 10 % y 5 %."),
    "resumen": ("Estado de precisión, contaminación y exactitud de un vistazo.", "Peor caso de cada evaluación."),
    "sesgo_std": ("Sesgo de todos los estándares con valor certificado.", "(media − BV)/BV × 100 por estándar y elemento."),
}


def texto(clave):
    """{'muestra': ..., 'genera': ...} o None."""
    v = GRAFICOS.get(clave)
    return None if v is None else {"muestra": v[0], "genera": v[1]}
