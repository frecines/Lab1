from PyQt5.QtWidgets import  QFileDialog, QMessageBox
import pandas as pd
import numpy as np
from joblib import load
import os
import sys
import matplotlib.pyplot as plt
from matplotlib.legend_handler import HandlerTuple
from matplotlib import colors
from matplotlib.ticker import FuncFormatter
import seaborn as sns
import random
from PyQt5 import uic, QtWidgets
from datetime import datetime
import traceback
import warnings
import faulthandler
import tempfile
import platform
from openpyxl.utils import get_column_letter
# En el .exe los archivos empaquetados quedan en sys._MEIPASS
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
qtCreatorFile = os.path.join(BASE_DIR, "inter1.ui")
Ui_MainWindow, QtBaseClass = uic.loadUiType(qtCreatorFile)

# Fila de Excel (1 = primera fila) donde estan los encabezados de cada hoja (header=1 y header=6 en read_excel)
HOJA_BD = 'BD_Mallas_DobleBanco'
HOJA_LEYES = 'LeyesLab_Externo'
FILA_ENCABEZADO = {HOJA_BD: 2, HOJA_LEYES: 7}


def _ruta_log():
    # Log junto al .exe (o al .py); si esa carpeta no permite escribir, en la carpeta temporal
    carpeta = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    for base in (carpeta, tempfile.gettempdir()):
        ruta = os.path.join(base, "clasificacion_log.txt")
        try:
            with open(ruta, "a", encoding="utf-8"):
                pass
            return ruta
        except OSError:
            continue
    return None


LOG_PATH = _ruta_log()
_LOG_FILE = None
if LOG_PATH:
    try:
        _LOG_FILE = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
        # Si una libreria nativa (xgboost/lightgbm) se cae, el volcado queda en el log
        faulthandler.enable(file=_LOG_FILE, all_threads=True)
    except OSError:
        _LOG_FILE = None


def registrar(texto):
    if _LOG_FILE is not None:
        try:
            _LOG_FILE.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {texto}\n")
        except Exception:
            pass


def diagnostico_entorno():
    # Versiones y DLL realmente cargadas; sirve para diagnosticar fallos que solo ocurren en el .exe
    lineas = [f"Python {sys.version.split()[0]} {platform.architecture()[0]} - frozen={getattr(sys, 'frozen', False)}"]
    for nombre in ("numpy", "pandas", "sklearn", "xgboost", "lightgbm", "joblib", "scipy"):
        try:
            modulo = __import__(nombre)
            lineas.append(f"{nombre} {getattr(modulo, '__version__', '?')}")
        except Exception as e:
            lineas.append(f"{nombre} NO DISPONIBLE: {e}")
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.GetModuleHandleW.restype = wintypes.HMODULE
            k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
            k32.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
            for dll in ("xgboost.dll", "lib_lightgbm.dll", "vcomp140.dll", "libiomp5md.dll",
                        "libgomp-1.dll", "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll"):
                h = k32.GetModuleHandleW(dll)
                if h:
                    buf = ctypes.create_unicode_buffer(1024)
                    k32.GetModuleFileNameW(h, buf, 1024)
                    lineas.append(f"DLL {dll}: {buf.value}")
        except Exception as e:
            lineas.append(f"No se pudieron listar las DLL: {e}")
    return "\n".join(lineas)


def nombres_features(modelo, columnas):
    # Columnas en el orden con el que se entreno el modelo
    try:
        if hasattr(modelo, "get_booster"):
            nombres = modelo.get_booster().feature_names
        elif hasattr(modelo, "booster_"):
            nombres = modelo.booster_.feature_name()
        else:
            nombres = getattr(modelo, "feature_names_in_", None)
        if nombres is not None and set(nombres) == set(columnas):
            return list(nombres)
    except Exception:
        pass
    return list(columnas)


def predecir(modelo, df, columnas):
    # Se pasa un arreglo numpy float64 contiguo (no el DataFrame): es la via mas simple y estable de
    # xgboost/lightgbm y da exactamente los mismos resultados.
    if len(df) == 0:
        return np.array([], dtype=int), np.array([], dtype=float)
    X = np.ascontiguousarray(df[nombres_features(modelo, columnas)].to_numpy(dtype=np.float64))
    proba = np.asarray(modelo.predict_proba(X))
    pred = np.asarray(modelo.predict(X))
    return pred, np.max(proba, axis=1)


def mapear(serie, mapeo):
    # Igual que Series.replace(dict) pero sin el FutureWarning de pandas
    return serie.map(lambda v: mapeo.get(v, v))

class App(QtWidgets.QMainWindow, Ui_MainWindow):
    def __init__(self):
        QtWidgets.QMainWindow.__init__(self)
        Ui_MainWindow.__init__(self)
        self.setupUi(self)
        self.Concat.setEnabled(False)
        self.Folder.setEnabled(False)
        self.Class.setEnabled(False)
        self.Export.setEnabled(False)
        self.MostrarMalla.setEnabled(False)
        self.selectM.setEnabled(False)
        self.palter.setEnabled(False)
        self.plit.setEnabled(False)
        self.LitoUnit.setEnabled(False)
        self.AlterUnit.setEnabled(False)
        self.ListaLook.itemClicked.connect(self.copiar_a_lineedit)
        self.Xls.clicked.connect(self.importar_excel)
        self.Concat.clicked.connect(self.concatenar_datos)
        self.Folder.clicked.connect(self.seleccionar_carpeta)
        self.Class.clicked.connect(self.realizar_prediccion)
        self.Export.clicked.connect(self.exportar_dataframe)
        self.plit.clicked.connect(self.plotear_litologia)
        self.palter.clicked.connect(self.plotear_alteracion)
        self.about.clicked.connect(self.toggle_text)
        self.selectM.clicked.connect(self.buscar)
        self.Barra.hide()
        self.ListaLook.hide()
        self.LitoUnit.clicked.connect(self.plotMalla_Lit)
        self.AlterUnit.clicked.connect(self.plotMalla_Alt)
        self.MostrarMalla.clicked.connect(self.mostrar_ocultar)
        fecha_limite = datetime(2027, 12, 31, 23, 59, 59)
        fecha_actual = datetime.now()
        if fecha_actual > fecha_limite:
            mensaje = "Por favor, actualiza los modelos."
            QMessageBox.warning(self, "Modelos Obsoletos", mensaje)
            sys.exit()
    def copiar_a_lineedit(self, item):
        # Obtener el texto del elemento seleccionado y pegarlo en el QLineEdit
        self.MallaText.setText(item.text())     
    def importar_excel(self):
        self.Concat.setEnabled(False)
        self.Folder.setEnabled(False)
        self.Class.setEnabled(False)
        self.Export.setEnabled(False)
        self.MostrarMalla.setEnabled(False)
        self.selectM.setEnabled(False)
        self.palter.setEnabled(False)
        self.plit.setEnabled(False)
        self.LitoUnit.setEnabled(False)
        self.AlterUnit.setEnabled(False)
        file_path, _ = QFileDialog.getOpenFileName(self, "Seleccionar archivo Excel", "", "Excel Files (*.xls; *.xlsx; *.xlsm)")
        self.Barra.show()
        if file_path:
            try:
                self.error1.clear()
                self.carga.setText("Importando hoja BD_Mallas_DobleBanco") 
                self.Barra.setValue(random.randint(3, 18))
                total_steps = 2
                self.carga.setText("Importando hoja LeyesLab_Externo")
                self.data1 = pd.read_excel(file_path, sheet_name='BD_Mallas_DobleBanco', header=1)
                self.Barra.setValue(random.randint(48, 65))                  
                self.data2 = pd.read_excel(file_path, sheet_name='LeyesLab_Externo', header=6)
                self.Barra.setValue(int(2 * (100 / total_steps)))
                self.carga.clear()
                self.error1.setText("Archivo cargado...")
                self.Concat.setEnabled(True)
                self.Barra.hide()
            except Exception as e:
                mensaje = f"Error: {e}. Revisar si el archivo seleccionado es el correcto o fue modificado e intentelo nuevamente"
                QMessageBox.critical(self, "Error al cargar el archivo", mensaje)
                self.error1.setText("Precaucion: El excel seleccionado debe tener las hojas 'BD_Mallas_DobleBanco' y 'LeyesLab_Externo'")

    def concatenar_datos(self):
        self.carga.setText("Uniendo Hojas")
        self.Barra.setValue(0)
        total_steps = 5
        self.Barra.setValue(int(1 * (100 / total_steps)))
        self.error1.clear()
        data1Sel = ['Sample Site Name','LITOLOGY','ALTERATION','Sample_ID','Actual East',
            'Actual North','Mo','Fe','Actinolite','Albite','Antigorite','Biotite','Calcite','Chalcopyrite','Clinochlore',
            'Diopside','Dolomite','Forsterite','Lizardite','Magnetite','Microcline','Molybdenite','Muscovite','Oligoclase',
            'Orthoclase','Phlogopite','Pyrite','Quartz','Talc','Tremolite']
        if not self._columnas_presentes(self.data1, data1Sel, HOJA_BD):
            return
        PData = self.data1[data1Sel].copy()
        # Ubicacion en el Excel de cada columna/fila, para indicar la celda exacta si hay un dato erroneo
        renamePData = {'Mo':'Mo_SGS', 'Fe':'Fe_SGS'}
        self.ubicacion_columnas = {}
        for c in data1Sel:
            self.ubicacion_columnas[renamePData.get(c, c)] = (HOJA_BD, c, get_column_letter(self.data1.columns.get_loc(c) + 1))
        PData['_fila_BD'] = PData.index + FILA_ENCABEZADO[HOJA_BD] + 1
        PData.rename(columns=renamePData, inplace=True)
        mapeoLito = {1 : 'Diorita', 2: 'Granodiorita', 3:'Porfido feldespatico',
                 4: 'Porfido cuarcifero', 5 :'Porfido dacitico', 6: 'Porfido yantac',
                10 : 'Hornfels', 11: 'Skarn', 12: 'Skarn magnetita', 13:'Basalto montero', 7:'Endoskarn',
                14:'Sedimentos calcareos', 19:'Brecha con fragmentos igneos', 20: 'Brecha con fragmentos sedimentarios'}
        mapeoAlter = {10:'Skarn de serpentina-magnetita', 18:'Skarn de magnetita', 12:'Hornfels de Diopsido',
              2:'Potasica', 4:'Filica', 3:'Propilitica', 6:'Silicificacion', 9:'Skarn de Actinolita-Tremolita', 
              15:'Sedimentos calcareos - marmol'}
        PData['Litologia'] = mapear(PData['LITOLOGY'], mapeoLito)
        PData['Alteracion'] = mapear(PData['ALTERATION'], mapeoAlter)
        data2Sel = ['SAMPLE ID','Al', 'Ba','Be','Bi','Ca','Cd','Co','Cr','F','Ga','K','La','Factor(1.66)','Mn','Na','Ni','P',
                     'Pb','S','Sb','Sc','Sr','Ti','V','W','Y','Zn','Zr']  
        self.Barra.setValue(int(2 * (100 / total_steps)))  
        if not self._columnas_presentes(self.data2, data2Sel, HOJA_LEYES):
            return
        SData = self.data2[data2Sel]
        renameSData = {'SAMPLE ID':'Sample_ID', 'Al':'Al_%', 'Ba':'Ba_ppm', 'Be':'Be_ppm', 'Bi':'Bi_ppm', 'Ca':'Ca_%', 'Cd':'Cd_ppm', 'Co':'Co_ppm',
                        'Cr':'Cr_ppm','F':'F_ppm','Ga':'Ga_ppm','K':'K_%','La':'La_ppm','Factor(1.66)':'Mg_%','Mn':'Mn_ppm','Na':'Na_%',
                     'Ni':'Ni_ppm','P':'P_%','Pb':'Pb_ppm','S':'S_%','Sb':'Sb_ppm','Sc':'Sc_ppm','Sr':'Sr_ppm','Ti':'Ti_%','V':'V_ppm',
                     'W':'W_ppm','Y':'Y_ppm','Zn':'Zn_ppm','Zr':'Zr_ppm'}
        SData = SData.copy()
        for c in data2Sel:
            self.ubicacion_columnas[renameSData.get(c, c)] = (HOJA_LEYES, c, get_column_letter(self.data2.columns.get_loc(c) + 1))
        SData['_fila_Leyes'] = SData.index + FILA_ENCABEZADO[HOJA_LEYES] + 1
        SData.rename(columns=renameSData, inplace=True)
        self.TData = pd.merge(PData, SData , on='Sample_ID', how='outer')
        self.Barra.setValue(int(3 * (100 / total_steps)))


        reemplazo = {'<0.001': 0.0005, '<0.002': 0.001, '<50': 25, '<0.2': 0.1, '>100': 101, '<3': 1.5, '>10000': 10001,
                     '<1': 0.5, '<0.5': 0.25, '<5': 2.5, '>15.00': 15.1, '<0.01': 0.005, '>15': 15.1, '<10': 5, '<2': 1,
                     '>10.00': 11, '>10': 11, '>200.0': 201, '<0.02': 0.01, '<0.04': 0.02, '<0.1': 0.05, '>10000.00': 10001,
                     '>4000': 4001, '<0.05': 0.025, '<10000': 10001, '>200.00': 201, '>100.00': 101, '>200': 201, '>10000.0': 10001}
        
        # Función para aplicar las reglas de reemplazo
        def reemplazar_valores(x):
            if x in reemplazo:
                return reemplazo[x]
            elif isinstance(x, str):
                if x.startswith('>'):
                    try:
                        return float(x[1:]) + 1
                    except ValueError:
                        return x
                elif x.startswith('<'):
                    try:
                        return float(x[1:]) - 1
                    except ValueError:
                        return x
            return x
        
        try:
            # applymap esta obsoleto (pandas >= 2.1) y eliminado en pandas 3
            if hasattr(self.TData, 'map'):
                self.TData = self.TData.map(reemplazar_valores)
            else:
                self.TData = self.TData.applymap(reemplazar_valores)
        except Exception as e:
            registrar("Error reemplazando valores <, >:\n" + traceback.format_exc())
            mensaje = f"Error: {e}. No se pudieron convertir los valores con '<' o '>' de las hojas {HOJA_BD} y {HOJA_LEYES}"
            QMessageBox.critical(self, "Error al unir hojas", mensaje)
            self.error1.setText("Se recomienda revisar el archivo y volver a importar")
            self.carga.clear()
            return

        # Validar que las columnas numericas tengan numeros. Los textos (ej. 'IS' = muestra insuficiente,
        # formulas pegadas como texto) se reportan con hoja y celda, y esas muestras no se clasifican.
        # Las celdas con solo espacios se tratan como vacias (igual que antes).
        columnas_texto = {'Sample Site Name', 'Sample_ID'}
        columnas_numericas = [c for c in self.ubicacion_columnas if c not in columnas_texto]
        en_ambas_hojas = self.TData['_fila_BD'].notna() & self.TData['_fila_Leyes'].notna()
        self.celdas_erroneas = []
        filas_erroneas = pd.Series(False, index=self.TData.index)
        for c in columnas_numericas:
            serie = self.TData[c]
            if serie.dtype == object:
                serie = serie.astype(object)
                vacia = serie.map(lambda v: isinstance(v, str) and v.strip() == '')
                serie = serie.where(~vacia, None)
            numero = pd.to_numeric(serie, errors='coerce')
            mala = serie.notna() & numero.isna()
            if mala.any():
                hoja, nombre_original, letra = self.ubicacion_columnas[c]
                col_fila = '_fila_BD' if hoja == HOJA_BD else '_fila_Leyes'
                for i in self.TData.index[mala & en_ambas_hojas]:
                    self.celdas_erroneas.append((hoja, f"{letra}{int(self.TData.at[i, col_fila])}", nombre_original,
                                                 self.TData.at[i, 'Sample_ID'], serie.at[i]))
                filas_erroneas |= mala
            self.TData[c] = numero.astype('float64')
        filas_en_ambas = int(en_ambas_hojas.sum())
        self.TData = self.TData[~filas_erroneas]
        self.filas_texto_descartadas = filas_en_ambas - int((self.TData['_fila_BD'].notna() & self.TData['_fila_Leyes'].notna()).sum())
        for c in columnas_texto:
            col = self.TData[c].astype(object)
            col[col.map(lambda v: isinstance(v, str) and v.strip() == '')] = np.nan
            self.TData[c] = col

        self.TData['Feldespato(Ort+Mic)'] = self.TData['Orthoclase'] + self.TData['Microcline']
        self.TData['Anfibol(Act+Tr)'] = self.TData['Actinolite'] + self.TData['Tremolite']
        self.TData['Serpentina(Ant+Liz)'] = self.TData['Antigorite'] + self.TData['Lizardite']
        self.TData['Plagioclasa(Olig+Alb)'] = self.TData['Oligoclase'] + self.TData['Albite']
        self.TData['Carbonatos(Dol+Cal)'] = self.TData['Calcite'] + self.TData['Dolomite']
        self.Barra.setValue(int(4 * (100 / total_steps)))
        self.features_Rocas =['Mg_%', 'Ba_ppm', 'Al_%', 'Quartz', 'Feldespato(Ort+Mic)', 'Sc_ppm',
             'Zr_ppm', 'Anfibol(Act+Tr)', 'Muscovite', 'Sr_ppm', 'Mn_ppm', 'Talc',
             'V_ppm', 'Ti_%', 'Serpentina(Ant+Liz)', 'Ca_%', 'La_ppm', 'Fe_SGS',
             'Magnetite', 'Ga_ppm', 'Clinochlore', 'Na_%', 'Be_ppm', 'F_ppm',
             'Y_ppm', 'Diopside', 'S_%', 'Ni_ppm', 'Cr_ppm', 'Co_ppm', 'Cd_ppm',
             'P_%', 'W_ppm', 'Chalcopyrite', 'Pb_ppm', 'Pyrite',
             'Plagioclasa(Olig+Alb)', 'Mo_SGS', 'Biotite', 'Forsterite',
             'Molybdenite']
        self.features_Intrusivos=['V_ppm', 'Sr_ppm', 'Mo_SGS', 'Co_ppm', 'Sc_ppm', 'Ti_%', 'Ca_%', 'P_%',
             'W_ppm', 'Ni_ppm', 'Be_ppm', 'Mn_ppm', 'Mg_%', 'Al_%', 'Y_ppm',
             'Ga_ppm', 'Na_%', 'Ba_ppm', 'La_ppm', 'F_ppm', 'Sb_ppm', 'Pb_ppm',
             'Cd_ppm', 'S_%', 'Cr_ppm', 'K_%', 'Feldespato(Ort+Mic)', 'Chalcopyrite',
             'Quartz', 'Plagioclasa(Olig+Alb)', 'Bi_ppm', 'Oligoclase', 'Orthoclase',
            'Clinochlore', 'Muscovite', 'Albite', 'Phlogopite']
        self.features_Metasedimentarios =['Mo_SGS', 'Fe_SGS', 'Clinochlore', 'Talc', 'Magnetite', 'Quartz',
       'Diopside', 'F_ppm', 'Ca_%', 'Co_ppm', 'Cr_ppm', 'Mg_%', 'Mn_ppm',
       'Na_%', 'Pb_ppm', 'Sc_ppm', 'Sr_ppm', 'W_ppm', 'Y_ppm', 'Zr_ppm',
       'Anfibol(Act+Tr)', 'Serpentina(Ant+Liz)', 'Carbonatos(Dol+Cal)']
        self.features_Brechas = ['Mo_SGS', 'Quartz', 'Albite', 'Cr_ppm', 'Ga_ppm',
             'Mg_%', 'Mn_ppm',  'Sr_ppm', 'Y_ppm', 'Zr_ppm',
             'Feldespato(Ort+Mic)', 'Plagioclasa(Olig+Alb)']
        self.feautures_Alter_Int = ['Ca_%', 'Mo_SGS', 'Mn_ppm', 'Y_ppm', 'V_ppm', 'P_%', 'Mg_%', 'Ti_%',
            'Sr_ppm', 'F_ppm', 'Na_%', 'Plagioclasa(Olig+Alb)', 'Muscovite',
             'W_ppm', 'Biotite', 'Co_ppm', 'Sc_ppm', 'Chalcopyrite', 'Ba_ppm',
            'Clinochlore', 'Quartz', 'Feldespato(Ort+Mic)', 'Zn_ppm', 'La_ppm',
             'Zr_ppm', 'Al_%', 'Albite', 'K_%', 'Orthoclase', 'Fe_SGS']
        self.features_Total = ['Pyrite', 'Na_%', 'V_ppm', 'Diopside', 'Ba_ppm', 'Be_ppm', 'Y_ppm', 'Biotite', 'Pb_ppm', 'Zr_ppm', 'Muscovite', 'Ca_%',
                   'Bi_ppm', 'Oligoclase', 'Serpentina(Ant+Liz)', 'K_%', 'Ti_%', 'Fe_SGS', 'F_ppm', 'Zn_ppm', 'Chalcopyrite', 'Talc', 'Ga_ppm',
                   'Molybdenite', 'Phlogopite', 'Mg_%', 'Clinochlore', 'Sr_ppm', 'Co_ppm', 'W_ppm', 'Sb_ppm', 'Magnetite', 'P_%', 'Feldespato(Ort+Mic)',
                   'Mo_SGS', 'Forsterite', 'Orthoclase', 'Plagioclasa(Olig+Alb)', 'Quartz', 'Cd_ppm', 'Al_%', 'Cr_ppm', 'S_%', 'Sc_ppm', 'Ni_ppm',
                   'Carbonatos(Dol+Cal)', 'La_ppm', 'Anfibol(Act+Tr)', 'Mn_ppm', 'Albite']
        self.TData = self.TData.dropna(subset=self.features_Total)
        self.Barra.setValue(int(5 * (100 / total_steps)))
        self.TData[self.features_Total] = self.TData[self.features_Total].astype('float64')
        if self.celdas_erroneas:
            self.error1.setText(f"Procesamiento de Datos Se Ejecuto Correctamente. Se descartaron {self.filas_texto_descartadas} muestras con datos no numericos")
            self._avisar_celdas(self.celdas_erroneas,
                                "Las siguientes celdas tienen texto donde se esperaba un numero.\n"
                                "Esas muestras NO se clasificaran. Corrija las celdas y vuelva a importar si desea incluirlas.")
        else:
            self.error1.setText("Procesamiento de Datos Se Ejecuto Correctamente")
        self.Folder.setEnabled(True)
        self.carga.clear()


    def _columnas_presentes(self, df, columnas, hoja):
        faltantes = [c for c in columnas if c not in df.columns]
        if not faltantes:
            return True
        fila = FILA_ENCABEZADO[hoja]
        mensaje = (f"En la hoja '{hoja}' no se encontraron estas columnas en la fila {fila} (encabezados):\n"
                   + ", ".join(f"'{c}'" for c in faltantes)
                   + "\n\nRevise que los encabezados esten en la fila correcta y con el mismo nombre.")
        QMessageBox.critical(self, f"Columnas faltantes en la hoja '{hoja}'", mensaje)
        self.error1.setText("Se recomienda revisar las columnas del archivo y volver a importar")
        self.carga.clear()
        return False

    def _avisar_celdas(self, celdas, encabezado, maximo=25):
        # celdas: lista de (hoja, celda, columna, Sample_ID, valor)
        lineas = []
        for hoja, celda, columna, muestra, valor in celdas:
            try:
                muestra = int(muestra)
            except (TypeError, ValueError):
                pass
            lineas.append(f"- Hoja '{hoja}', celda {celda} (columna '{columna}', muestra {muestra}): {valor!r}")
        registrar(encabezado + "\n" + "\n".join(lineas))
        texto = "\n".join(lineas[:maximo])
        if len(lineas) > maximo:
            texto += f"\n... y {len(lineas) - maximo} celdas mas"
            if LOG_PATH:
                texto += f" (lista completa en {LOG_PATH})"
        QMessageBox.warning(self, "Datos no validos en el archivo", f"{encabezado}\n\n{texto}")

    def seleccionar_carpeta(self):
        self.error1.clear()
        folder_path = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta")
        if folder_path:
            archivo = ''
            try:
                # Los modelos se guardaron con xgboost 2.0 / scikit-learn 1.2.2. Las versiones nuevas avisan
                # al cargarlos; se valido que las predicciones son identicas, por eso los avisos van solo al log.
                with warnings.catch_warnings(record=True) as avisos:
                    warnings.simplefilter("always")
                    archivo = '1-Rocas.joblib'
                    self.ModelRocas = load(os.path.join(folder_path, archivo))  # XGBClassifier
                    archivo = '2-Lito_Metased.joblib'
                    self.ModelMetasedimentario = load(os.path.join(folder_path, archivo))  # LGBMClassifier
                    archivo = '3-Lito_Intrusivo.joblib'
                    self.ModelIntrusivo = load(os.path.join(folder_path, archivo))  # XGBClassifier
                    archivo = '4-Lito_Brecha.joblib'
                    self.ModelBrecha = load(os.path.join(folder_path, archivo))  # LGBMClassifier
                    archivo = '5-Alter_Int.joblib'
                    self.ModelAlterInt = load(os.path.join(folder_path, archivo))  # LGBMClassifier
                registrar("Modelos cargados desde " + folder_path + "\n" + diagnostico_entorno()
                          + "".join(f"\n  aviso: {str(a.message).splitlines()[0]}" for a in avisos))
                self.error1.setText("Los modelos se han cargado correctamente.")
                self.Class.setEnabled(True)
            except Exception as e:
                registrar(f"Error cargando {archivo}:\n" + traceback.format_exc() + "\n" + diagnostico_entorno())
                mensaje = f"Error al cargar el modelo '{archivo}': {e}.\nRevisar que la carpeta sea la correcta y que no se haya eliminado ningun modelo."
                QMessageBox.critical(self, "Error al cargar modelos", mensaje)

    def realizar_prediccion(self):
        self.error1.clear()
        paso = "Preparando datos"
        try:
            os.environ["LOKY_MAX_CPU_COUNT"] = "4" 
            total_steps = 4
            self.carga.setText("Clasificando Rocas")
            self.Barra.setValue(int(1 * (100 / total_steps)))
            QtWidgets.QApplication.processEvents()
            registrar(f"Inicio de clasificacion: {len(self.TData)} muestras")
            paso = "Clasificando Rocas (modelo 1-Rocas)"
            pred, prob = predecir(self.ModelRocas, self.TData, self.features_Rocas)
            rocas_labels = { 0 : 'Brecha',  1:'Intrusivo',  2:'Metasedimentario'}
            self.TData['Roca_Predict'] = mapear(pd.Series(pred, index=self.TData.index), rocas_labels)
            self.TData['Roca_Prob'] = prob
            Metased = self.TData[self.TData['Roca_Predict'] == 'Metasedimentario']
            Intrusivo = self.TData[self.TData['Roca_Predict'] == 'Intrusivo']
            Brecha = self.TData[self.TData['Roca_Predict'] == 'Brecha']
            Metased = Metased.copy()  
            self.carga.setText("Clasificando Litologias")
            self.Barra.setValue(int(2 * (100 / total_steps)))
            QtWidgets.QApplication.processEvents()
            paso = "Clasificando Litologias (modelo 2-Lito_Metased)"
            pred, prob = predecir(self.ModelMetasedimentario, Metased, self.features_Metasedimentarios)
            metased_labels = { 0 : 'Hornfels',  1:'Sedimentos calcareos',  2:'Skarn', 3:'Skarn magnetita'}
            Metased['Litologia_Predict'] = mapear(pd.Series(pred, index=Metased.index, dtype=object), metased_labels)
            Metased['Litologia_Prob'] = prob
            Intrusivo = Intrusivo.copy()
            paso = "Clasificando Litologias (modelo 3-Lito_Intrusivo)"
            pred, prob = predecir(self.ModelIntrusivo, Intrusivo, self.features_Intrusivos)
            intrusivo_labels = { 0 : 'Diorita',  1:'Granodiorita',  2:'Porfido cuarcifero', 3:'Porfido dacitico', 4:'Porfido feldespatico', 5: 'Porfido yantac'}
            Intrusivo['Litologia_Predict'] = mapear(pd.Series(pred, index=Intrusivo.index, dtype=object), intrusivo_labels)
            Intrusivo['Litologia_Prob'] = prob
            Brecha = Brecha.copy()
            paso = "Clasificando Litologias (modelo 4-Lito_Brecha)"
            pred, prob = predecir(self.ModelBrecha, Brecha, self.features_Brechas)
            Brecha_labels =  {0: 'Brecha con fragmentos igneos', 1: 'Brecha con fragmentos sedimentarios'}
            Brecha['Litologia_Predict'] = mapear(pd.Series(pred, index=Brecha.index, dtype=object), Brecha_labels)
            Brecha['Litologia_Prob'] = prob
            self.carga.setText("Clasificando Alteraciones")
            self.Barra.setValue(int(3 * (100 / total_steps)))
            QtWidgets.QApplication.processEvents()
            paso = "Clasificando Alteraciones (modelo 5-Alter_Int)"
            result = pd.merge(Metased, Intrusivo, how='outer')
            result = pd.merge(result, Brecha, how='outer')
            Dominios = {'Skarn':'Skarn de serpentina-magnetita', 'Sedimentos calcareos': 'Sedimentos calcareos - marmol', 
                'Skarn magnetita':'Skarn de magnetita', 'Hornfels':'Hornfels de Diopsido', 'Porfido yantac':'Propilitica',
                'Porfido cuarcifero':'Filica', 'Porfido dacitico':'Silicificacion','Brecha con fragmentos sedimentarios':'Skarn de Actinolita-Tremolita' ,
                'Brecha con fragmentos igneos':'Potasica', 'Granodiorita':'Predecir', 'Porfido feldespatico':'Predecir', 'Diorita':'Predecir'}
            new_result = result.copy()
            new_result['Alteracion_Predict'] = new_result['Litologia_Predict'].map(Dominios).fillna(new_result['Litologia_Predict'])
            result = new_result
            filtro_predecir = result['Alteracion_Predict'] == 'Predecir'
            datos_predecir = result[filtro_predecir].copy()
            result = result[~filtro_predecir]
            pred, _ = predecir(self.ModelAlterInt, datos_predecir, self.feautures_Alter_Int)
            Alter_Int_labels =  {0: 'Filica', 1: 'Potasica', 2: 'Propilitica'}
            datos_predecir['Alteracion_Predict'] = mapear(pd.Series(pred, index=datos_predecir.index, dtype=object), Alter_Int_labels)
            result = pd.merge(result, datos_predecir, how='outer')
            condicion_dio_prop = (result['Litologia_Predict'] == 'Diorita') & (result['Alteracion_Predict'] == 'Potasica')
            condicion_grano_prop = (result['Litologia_Predict'] == 'Granodiorita') & (result['Alteracion_Predict'] == 'Propilitica')
            condicion_porf_prop = (result['Litologia_Predict'] == 'Porfido feldespatico') & (result['Alteracion_Predict'] == 'Propilitica')
            result.loc[condicion_dio_prop, 'Alteracion_Predict'] = 'Propilitica'
            result.loc[condicion_grano_prop, 'Alteracion_Predict'] = 'Potasica'
            result.loc[condicion_porf_prop, 'Alteracion_Predict'] = 'Potasica'
            self.result_clean = result[result['Litologia_Prob'] > 0.5]
            self.carga.setText("Optimizando...")
            self.Barra.setValue(int(4 * (100 / total_steps)))
            paso = "Optimizando (filtros por coordenadas)"
            if not self.result_clean['Actual East'].isnull().any() and not self.result_clean['Actual North'].isnull().any():
                self.result_clean = self.result_clean[~((self.result_clean['Actual East'] < 375625) & (self.result_clean['Litologia_Predict'] == 'Granodiorita'))]
                self.result_clean = self.result_clean[~((self.result_clean['Actual East'] > 375625) & (self.result_clean['Litologia_Predict'] == 'Diorita'))]
                self.result_clean = self.result_clean[~((self.result_clean['Actual North'] > 8717440) & (self.result_clean['Litologia_Predict'] == 'Diorita'))]
                self.result_clean = self.result_clean[~((self.result_clean['Actual North'] > 8716800) & (self.result_clean['Litologia_Predict'] == 'Porfido dacitico'))]
                self.result_clean = self.result_clean[~((self.result_clean['Actual East'] > 375625) & (self.result_clean['Litologia_Predict'] == 'Porfido yantac'))]
                self.result_clean = self.result_clean[~((self.result_clean['Actual North'] > 8716300) & (self.result_clean['Litologia_Predict'] == 'Porfido yantac'))]
                self.result_clean = self.result_clean[~((self.result_clean['Actual North'] > 8716469) & (self.result_clean['Litologia_Predict'] == 'Porfido cuarcifero'))]
                condicion1 = (self.result_clean['Litologia_Predict'] == 'Brecha con fragmentos igneos') & (self.result_clean['Actual North'] > 8716902)
                condicion2 = (self.result_clean['Litologia_Predict'] == 'Brecha con fragmentos igneos') & (self.result_clean['Actual East'] > 375654)
                self.result_clean.loc[condicion1, 'Litologia_Predict'] = 'Granodiorita'
                self.result_clean.loc[condicion2, 'Litologia_Predict'] = 'Granodiorita'
                self.result_clean.loc[condicion1, 'Alteracion_Predict'] = 'Potasica'
                self.result_clean.loc[condicion2, 'Alteracion_Predict'] = 'Potasica'
                self.result_clean.loc[condicion1, 'Roca_Predict'] = 'Intrusivo'
                self.result_clean.loc[condicion2, 'Roca_Predict'] = 'Intrusivo'
                condicion3 = (self.result_clean['Litologia_Predict'] == 'Brecha con fragmentos sedimentarios') & (self.result_clean['Actual North'] > 8716902) & (self.result_clean['Actual East'] > 375238)
                condicion4 = (self.result_clean['Litologia_Predict'] == 'Brecha con fragmentos sedimentarios') & (self.result_clean['Actual East'] > 375750)
                self.result_clean.loc[condicion3, 'Litologia_Predict'] = 'Skarn'
                self.result_clean.loc[condicion4, 'Litologia_Predict'] = 'Skarn'
                self.result_clean.loc[condicion3, 'Alteracion_Predict'] = 'Skarn de serpentina-magnetita'
                self.result_clean.loc[condicion4, 'Alteracion_Predict'] = 'Skarn de serpentina-magnetita'
                self.result_clean.loc[condicion3, 'Roca_Predict'] = 'Metasedimentario'
                self.result_clean.loc[condicion4, 'Roca_Predict'] = 'Metasedimentario'
                condicion5 = (
                (self.result_clean['Litologia_Predict'] == 'Diorita') &
                (self.result_clean['Actual North'].between(8716450, 8716813)) &
                (self.result_clean['Actual East'] > 374763)
                )
                self.result_clean.loc[condicion5, 'Litologia_Predict'] = 'Porfido feldespatico'
                self.result_clean.loc[condicion5, 'Alteracion_Predict'] = 'Filica'
            else:
                pass
            mapeoCodLito = {'Diorita': 1, 'Granodiorita': 2, 'Porfido feldespatico': 3,
                         'Porfido cuarcifero': 4, 'Porfido dacitico': 5, 'Porfido yantac': 6,
                         'Hornfels': 10, 'Skarn': 11, 'Skarn magnetita': 12, 'Basalto montero0': 13,
                         'Sedimentos calcareos': 14, 'Brecha con fragmentos igneos': 19, 'Brecha con fragmentos sedimentarios': 20}
            mapeoCodAlter = {'Skarn de serpentina-magnetita': 10, 'Skarn de magnetita': 18, 'Hornfels de Diopsido': 12,
                          'Potasica': 2, 'Filica': 4, 'Propilitica': 3, 'Silicificacion': 6, 'Skarn de Actinolita-Tremolita': 9,
                          'Sedimentos calcareos - marmol': 15}
            paso = "Preparando exportacion"
            self.result_clean = self.result_clean.copy()
            self.result_clean['Cod_Litologia_Predict'] = mapear(self.result_clean['Litologia_Predict'], mapeoCodLito)
            self.result_clean['Cod_Alteracion_Predict'] = mapear(self.result_clean['Alteracion_Predict'], mapeoCodAlter)
            # El banco son los 4 primeros caracteres de 'Sample Site Name' (ej. 4275-D5001-0001 -> 4275)
            nombre_sitio = self.result_clean['Sample Site Name']
            banco = pd.to_numeric(nombre_sitio.astype(str).str.slice(0,4), errors='coerce')
            banco_invalido = banco.isna()
            if banco_invalido.any():
                _, _, letra = self.ubicacion_columnas['Sample Site Name']
                celdas = [(HOJA_BD, f"{letra}{int(f)}", 'Sample Site Name', m, v if pd.notna(v) else '(vacia)')
                          for f, m, v in zip(self.result_clean.loc[banco_invalido, '_fila_BD'],
                                             self.result_clean.loc[banco_invalido, 'Sample_ID'],
                                             nombre_sitio[banco_invalido])]
                self._avisar_celdas(celdas, "Estas muestras tienen un 'Sample Site Name' que no empieza con el numero de banco "
                                            "(ej. 4275-D5001-0001). No se incluiran en los resultados.")
                self.result_clean = self.result_clean[~banco_invalido]
                banco = banco[~banco_invalido]
            self.result_clean['Banco'] = banco.astype('int')
            self.export = pd.DataFrame()
            self.export['Sample Site Name'] = self.result_clean['Sample Site Name']
            self.export['Actual East'] = self.result_clean['Actual East']
            self.export['Actual North'] = self.result_clean['Actual North']
            self.export['Actual Elevation'] = self.result_clean['Banco'] + 15
            self.export['LITOLOGY'] = self.result_clean['LITOLOGY']
            self.export['ALTERATION'] = self.result_clean['ALTERATION']
            self.export['Roca_Predict'] = self.result_clean['Roca_Predict']
            self.export['Roca_Prob'] = self.result_clean['Roca_Prob']
            self.export['Litologia_Predict'] = self.result_clean['Litologia_Predict']
            self.export['Litologia_Prob'] = self.result_clean['Litologia_Prob']
            self.export['Alteracion_Predict'] = self.result_clean['Alteracion_Predict']
            self.export['Cod_Litologia_Predict'] = self.result_clean['Cod_Litologia_Predict']
            self.export['Cod_Alteracion_Predict'] = self.result_clean['Cod_Alteracion_Predict']            
            paso = "Preparando lista de mallas"
            self.plot = self.export.copy()
            self.plot['Malla'] = self.export['Sample Site Name'].str.slice(0,10)
            self.plot['Taladro'] = self.export['Sample Site Name'].str.slice(-4)
            self.list = sorted(self.plot['Malla'].unique())
            self.ListaLook.clear()
            self.ListaLook.addItems(self.list)
            registrar(f"Clasificacion terminada: {len(self.export)} muestras, {len(self.list)} mallas")
            self.error1.setText("La clasificacion se completo correctamente")
            self.Export.setEnabled(True)
            self.plit.setEnabled(True)
            self.palter.setEnabled(True)
            self.selectM.setEnabled(True)
            self.MostrarMalla.setEnabled(True)
            self.carga.clear()
        except Exception as e:
            registrar(f"Error en el paso '{paso}':\n" + traceback.format_exc() + "\n" + diagnostico_entorno())
            mensaje = f"Error en el paso '{paso}':\n{e}"
            if "access violation" in str(e).lower():
                mensaje += ("\n\nEs un fallo interno de la libreria del modelo (no de los datos del Excel). "
                            "Suele deberse a DLL mezcladas al compilar el .exe; compilar desde un entorno venv limpio con requirements.txt.")
            else:
                mensaje += "\n\nRevisar que el archivo Excel incluya todos los datos de ICP y XRD, o pruebe con otro archivo."
            if LOG_PATH:
                mensaje += f"\n\nDetalle guardado en: {LOG_PATH}"
            QMessageBox.critical(self, "Error al clasificar", mensaje)
            self.carga.clear()
            return

    def mostrar_ocultar(self):
        if self.ListaLook.isHidden():
            self.ListaLook.show()
        else:
            self.ListaLook.hide()
    def buscar(self):
        self.error1.clear()
        nombre_malla = self.MallaText.text()
        if nombre_malla in self.list:
            self.error1.setText(f"Se selecciono la malla {nombre_malla}")
            self.Malla_Sel = nombre_malla
            self.LitoUnit.setEnabled(True)
            self.AlterUnit.setEnabled(True)
        else:
            QMessageBox.warning(self, "No Encontrado", "No se encontró la malla")
    def plotMalla_Lit(self): 
        try:  
            lito_conditions = [
                (self.plot['LITOLOGY'] == 1),
                (self.plot['LITOLOGY'] == 2),
                (self.plot['LITOLOGY'] == 3),
                (self.plot['LITOLOGY'] == 4),
                (self.plot['LITOLOGY'] == 5),
                (self.plot['LITOLOGY'] == 6),
                (self.plot['LITOLOGY'] == 7),
                (self.plot['LITOLOGY'] == 10),
                (self.plot['LITOLOGY'] == 11),
                (self.plot['LITOLOGY'] == 12),
                (self.plot['LITOLOGY'] == 13),
                (self.plot['LITOLOGY'] == 14),
                (self.plot['LITOLOGY'] == 19),
                (self.plot['LITOLOGY'] == 20),
                (self.plot['LITOLOGY'] == 25)
            ]
            lito_values = [
                        'Diorita', 'Granodiorita', 'Pórfido Feldespático', 'Pórfido Cuarcífero', 'Pórfido Dacítico', 'Pórfido Yantac','Endoskarn',
                        'Hornfels', 'Skarn', 'Skarn de Magnetita', 'Basalto Montero', 'Sedimentos Calcáreos',
                        'Brecha con fragmentos igneos', 'Brecha con fragmentos sedimentarios', 'Relleno'
                        ]

            self.plot['Lito_Group'] = np.select(lito_conditions, lito_values, default='Sin dato')

            litop_conditions = [
                (self.plot['Cod_Litologia_Predict'] == 1),
                (self.plot['Cod_Litologia_Predict'] == 2),
                (self.plot['Cod_Litologia_Predict'] == 3),
                (self.plot['Cod_Litologia_Predict'] == 4),
                (self.plot['Cod_Litologia_Predict'] == 5),
                (self.plot['Cod_Litologia_Predict'] == 6),
                (self.plot['Cod_Litologia_Predict'] == 7),
                (self.plot['Cod_Litologia_Predict'] == 10),
                (self.plot['Cod_Litologia_Predict'] == 11),
                (self.plot['Cod_Litologia_Predict'] == 12),
                (self.plot['Cod_Litologia_Predict'] == 13),
                (self.plot['Cod_Litologia_Predict'] == 14),
                (self.plot['Cod_Litologia_Predict'] == 19),
                (self.plot['Cod_Litologia_Predict'] == 20),
                (self.plot['Cod_Litologia_Predict'] == 25)

            ]

            litop_values = [
                        'Diorita', 'Granodiorita', 'Pórfido Feldespático', 'Pórfido Cuarcífero', 'Pórfido Dacítico', 'Pórfido Yantac','Endoskarn',
                        'Hornfels', 'Skarn', 'Skarn de Magnetita', 'Basalto Montero', 'Sedimentos Calcáreos',
                        'Brecha con fragmentos igneos', 'Brecha con fragmentos sedimentarios', 'Relleno'
                        ]

            self.plot['Litop_Group'] = np.select(litop_conditions, litop_values, default='Sin dato')

            leyendaL = {
                "Skarn": "#548235",
                "Skarn de Magnetita": '#0000FF',
                'Hornfels': '#99FF66',
                'Pórfido Feldespático': '#F8CBAD',
                'Brecha con fragmentos sedimentarios': '#ADFF2F',
                'Granodiorita': '#FFFF00',
                'Brecha con fragmentos igneos': '#FFEBD7',
                'Endoskarn': '#ED7D07',
                'Pórfido Cuarcífero': '#FF0000',
                'Relleno': '#D9D9D9',
                'Sedimentos Calcáreos':'#00FFFF',
                'Diorita':'#C55A11',
                'Pórfido Yantac':'#FF6600',
                'Pórfido Dacítico':'#FF66FF',
                'Basalto Montero':'#BFBFBF'
            }
            self.offsq= float(self.StripSep.text())
            if not self.offsq or self.offsq == 0:
                self.offsq = 2
                self.error1.setText("Inserte algun digito en la Separacion de Strips")
            else:
                self.error1.clear()
            
            self.offlb = float(self.LabelSep.text())    
            if not self.offlb or self.offsq == 0:
                self.offlb = 13
                self.error1.setText("Inserte algun digito en la Separacion de Labels")
            else:
                self.error1.clear()
                
            self.offpt = float(self.PointSep.text())    
            if not self.offpt or self.offpt == 0:
                self.offpt = 7
                self.error1.setText("Inserte algun digito en la Separacion de Labels de taladros")
            else:
                self.error1.clear()

            self.tsquare = float(self.StripSize.text())    
            if not self.tsquare or self.tsquare == 0:
                self.tsquare = 50
                self.error1.setText("Inserte algun digito para el tamaño de Strip")
            else:
                self.error1.clear()
                
            self.tlabel = float(self.LabelSize.text())    
            if not self.tlabel or self.tlabel == 0:
                self.tlabel = 7
                self.error1.setText("Inserte algun digito para el tamaño de label")
            else:
                self.error1.clear()

            
            plt.figure(figsize=(15,13))
            #Grafica para Litologia
            Grupo_Malla=self.plot[self.plot['Malla'] == self.Malla_Sel]
            plt.scatter(Grupo_Malla['Actual East'], Grupo_Malla['Actual North'], c= 'black', marker='o', s=1)
            Lit_L=self.plot.dropna(subset=['LITOLOGY'])
            subset_df_lit = Lit_L[Lit_L['Malla'] == self.Malla_Sel]
            normalized_colors_lit = [colors.hex2color(leyendaL.get(group, '#FFFFFF')) for group in subset_df_lit['Lito_Group']]
            normalized_colors_litp = [colors.hex2color(leyendaL.get(group, '#FFFFFF')) for group in subset_df_lit['Litop_Group']]
            #paletteLito, Lito_Group
            scatter_lit = plt.scatter(subset_df_lit['Actual East']-self.offsq, subset_df_lit['Actual North'], c= normalized_colors_lit
                                    , label=self.Malla_Sel, marker='s',s=self.tsquare**2)
            scatter_lit = plt.scatter(subset_df_lit['Actual East']+self.offsq, subset_df_lit['Actual North'], c= normalized_colors_litp
                                    , label=self.Malla_Sel, marker='s',s=self.tsquare**2)
            legend_labels_lito = [f'{group}' for group in leyendaL.keys()]
            legend_proxy_lito = [plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=leyendaL.get(group, 'default_color'), markersize=8) for group in leyendaL.keys()]
            plt.legend(legend_proxy_lito, legend_labels_lito, handler_map={tuple: HandlerTuple(ndivide=None)}, title='Litología', loc='best')
            for etiqueta, xi, yi in zip(subset_df_lit['Taladro'], subset_df_lit['Actual East'],subset_df_lit['Actual North']):
                plt.annotate(etiqueta, (xi, yi), textcoords="offset points", xytext=(0,self.offpt), ha='center', size=self.tlabel, fontweight='bold', style='italic')
            for etiqueta, xi, yi in zip(subset_df_lit['LITOLOGY'].astype(int), subset_df_lit['Actual East'],subset_df_lit['Actual North']):
                plt.annotate(etiqueta, (xi, yi), textcoords="offset points", xytext=(-(self.offlb),0), ha='center', size=self.tlabel)
            for etiqueta, xi, yi in zip(subset_df_lit['Cod_Litologia_Predict'].astype(int), subset_df_lit['Actual East'],subset_df_lit['Actual North']):
                plt.annotate(etiqueta, (xi, yi), textcoords="offset points", xytext=(self.offlb,0), ha='center', size=self.tlabel)
            plt.axis('equal')
            plt.title(f'Litología: {self.Malla_Sel} ')
            plt.xlabel('Este')
            plt.ylabel('Norte') 
            formatter = FuncFormatter(lambda x, _: f'{int(x)}')
            plt.gca().get_yaxis().set_major_formatter(formatter)
            plt.show()
        except Exception as e:
            mensaje = f"Error: {e}. Revisar los valores ingresados"
            QMessageBox.critical(self, "Error al plotear", mensaje)
            self.carga.clear()
            
    def plotMalla_Alt(self): 
        try:  
            alt_conditions = [
                (self.plot['ALTERATION'] == 2),
                (self.plot['ALTERATION'] == 3),
                (self.plot['ALTERATION'] == 4),
                (self.plot['ALTERATION'] == 5),
                (self.plot['ALTERATION'] == 6),
                (self.plot['ALTERATION'] == 9),
                (self.plot['ALTERATION'] == 10),
                (self.plot['ALTERATION'] == 12),
                (self.plot['ALTERATION'] == 15),
                (self.plot['ALTERATION'] == 18),
                (self.plot['ALTERATION'] == 25)

            ]
            alt_values = [
                        'Potásica', 'Propilítica', 'Fílica', 'Argílica', 'Silicificación','Actinolita-Tremolita',
                        'Serpentina-Magnetita', 'Hornfels de Diopsido', 'Sedimentos calcareos - marmol', 'Magnetita Masiva', 'Relleno'
                        ]

            self.plot['Alt_Group'] = np.select(alt_conditions, alt_values, default='Sin dato')

            altp_conditions = [
                (self.plot['Cod_Alteracion_Predict'] == 2),
                (self.plot['Cod_Alteracion_Predict'] == 3),
                (self.plot['Cod_Alteracion_Predict'] == 4),
                (self.plot['Cod_Alteracion_Predict'] == 5),
                (self.plot['Cod_Alteracion_Predict'] == 6),
                (self.plot['Cod_Alteracion_Predict'] == 9),
                (self.plot['Cod_Alteracion_Predict'] == 10),
                (self.plot['Cod_Alteracion_Predict'] == 12),
                (self.plot['Cod_Alteracion_Predict'] == 15),
                (self.plot['Cod_Alteracion_Predict'] == 18),
                (self.plot['Cod_Alteracion_Predict'] == 25)

            ]

            altp_values = [
                        'Potásica', 'Propilítica', 'Fílica', 'Argílica', 'Silicificación','Actinolita-Tremolita',
                        'Serpentina-Magnetita', 'Hornfels de Diopsido', 'Sedimentos calcareos - marmol', 'Magnetita Masiva', 'Relleno' 
                        ]

            self.plot['Altp_Group'] = np.select(altp_conditions, altp_values, default='Sin dato')
            leyendaA = {
                "Potásica": "#993300",
                "Serpentina-Magnetita": '#00FF00',
                'Actinolita-Tremolita': '#006600',
                'Magnetita Masiva': '#0000FF',
                'Hornfels de Diopsido': '#0066CC',
                'Sedimentos calcareos - marmol': '#00FFFF',
                'Fílica': '#FFFF00',
                'Propilítica': '#00FF99',
                'Silicificación': '#990099',
                'Relleno': '#D9D9D9',
                'Argílica':'#fecaa5'
            }
            #self.Malla_Sel = self.Lista.currentText   #'4455-D4006'
            #self.Malla_Sel = '4455-D4006'
            self.offsq= float(self.StripSep.text())
            if not self.offsq or self.offsq == 0:
                self.offsq = 2
                self.error1.setText("Inserte algun digito en la Separacion de Strips")
            else:
                self.error1.clear()
            
            self.offlb = float(self.LabelSep.text())    
            if not self.offlb or self.offsq == 0:
                self.offlb = 13
                self.error1.setText("Inserte algun digito en la Separacion de Labels")
            else:
                self.error1.clear()
                
            self.offpt = float(self.PointSep.text())    
            if not self.offpt or self.offpt == 0:
                self.offpt = 7
                self.error1.setText("Inserte algun digito en la Separacion de Labels de taladros")
            else:
                self.error1.clear()

            self.tsquare = float(self.StripSize.text())    
            if not self.tsquare or self.tsquare == 0:
                self.tsquare = 5
                self.error1.setText("Inserte algun digito para el tamaño de Strip")
            else:
                self.error1.clear()
                
            self.tlabel = float(self.LabelSize.text())    
            if not self.tlabel or self.tlabel == 0:
                self.tlabel = 7
                self.error1.setText("Inserte algun digito para el tamaño de label")
            else:
                self.error1.clear()

            
            plt.figure(figsize=(15,13))
            #Grafica para Litologia
            Grupo_Malla=self.plot[self.plot['Malla'] == self.Malla_Sel]
            plt.scatter(Grupo_Malla['Actual East'], Grupo_Malla['Actual North'], c= 'black', marker='o', s=1)
            Alt_L=self.plot.dropna(subset=['ALTERATION'])
            subset_df_alt = Alt_L[Alt_L['Malla'] == self.Malla_Sel]
            normalized_colors_alt = [colors.hex2color(leyendaA.get(group, '#FFFFFF')) for group in subset_df_alt['Alt_Group']]
            normalized_colors_altp = [colors.hex2color(leyendaA.get(group, '#FFFFFF')) for group in subset_df_alt['Altp_Group']]
            #paletteLito, Lito_Group
            scatter_alt = plt.scatter(subset_df_alt['Actual East']-self.offsq, subset_df_alt['Actual North'], c= normalized_colors_alt
                                    , label=self.Malla_Sel, marker='s',s=self.tsquare**2)
            scatter_alt = plt.scatter(subset_df_alt['Actual East']+self.offsq, subset_df_alt['Actual North'], c= normalized_colors_altp
                                    , label=self.Malla_Sel, marker='s',s=self.tsquare**2)
            legend_labels_alt = [f'{group}' for group in leyendaA.keys()]
            legend_proxy_alt = [plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=leyendaA.get(group, 'default_color'), markersize=8) for group in leyendaA.keys()]
            plt.legend(legend_proxy_alt, legend_labels_alt, handler_map={tuple: HandlerTuple(ndivide=None)}, title='Alteracion', loc='best')
            for etiqueta, xi, yi in zip(subset_df_alt['Taladro'], subset_df_alt['Actual East'],subset_df_alt['Actual North']):
                plt.annotate(etiqueta, (xi, yi), textcoords="offset points", xytext=(0,self.offpt), ha='center', size=self.tlabel, fontweight='bold', style='italic')
            for etiqueta, xi, yi in zip(subset_df_alt['ALTERATION'].astype(int), subset_df_alt['Actual East'],subset_df_alt['Actual North']):
                plt.annotate(etiqueta, (xi, yi), textcoords="offset points", xytext=(-(self.offlb),0), ha='center', size=self.tlabel)
            for etiqueta, xi, yi in zip(subset_df_alt['Cod_Alteracion_Predict'].astype(int), subset_df_alt['Actual East'],subset_df_alt['Actual North']):
                plt.annotate(etiqueta, (xi, yi), textcoords="offset points", xytext=(self.offlb,0), ha='center', size=self.tlabel)
            plt.axis('equal')
            plt.title(f'Alteracion: {self.Malla_Sel} ')
            plt.xlabel('Este')
            plt.ylabel('Norte') 
            formatter = FuncFormatter(lambda x, _: f'{int(x)}')
            plt.gca().get_yaxis().set_major_formatter(formatter)
            plt.show()
        except Exception as e:
            mensaje = f"Error: {e}. Revisar los valores ingresados"
            QMessageBox.critical(self, "Error al plotear", mensaje)
            self.carga.clear()
    def exportar_dataframe(self):
        self.error1.clear()
        exportFile, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar archivo", "", "CSV Files (*.csv)")
        if exportFile != "":
             print ("Direccion", exportFile)
             self.export.to_csv(str(exportFile), index=False)
        self.error1.setText("Archivo Exportado")
        

    def plotear_alteracion(self):
        leyendaA = {
            "Potasica": "#993300",
            "Skarn de serpentina-magnetita": '#00FF00',
            'Skarn de Actinolita-Tremolita': '#006600',
            'Skarn de magnetita': '#0000FF',
            'Hornfels de Diopsido': '#0066CC',
            'Sedimentos calcareos - marmol': '#00FFFF',
            'Filica': '#FFFF00',
            'Propilitica': '#00FF99',
            'Silicificacion': '#990099',
            25: '#D9D9D9'
        }
        PredictA = self.result_clean['Alteracion_Predict'].unique()
        OriginalA = self.result_clean["Alteracion"].unique()
        ColorPA = []
        ColorOA = []
        for element in PredictA:
            try:
                ColorPA.append(leyendaA[element])
            except KeyError:
                ColorPA.append('#FFFFFF')  
        for element in OriginalA:
            try:
                ColorOA.append(leyendaA[element])
            except KeyError:
                ColorOA.append('#FFFFFF') 
        fig, axes = plt.subplots(nrows=1, ncols=2, figsize=(30, 13)) 
        sns.scatterplot(
            x="Actual East", y="Actual North", data=self.result_clean,
            hue="Alteracion_Predict", palette=ColorPA, s=25, alpha=0.8, ax=axes[0]
        )
        axes[0].legend(
            fontsize=8, facecolor="lightgray", markerscale=1.5,
            edgecolor="black", title="Alteración", title_fontsize=12
        )
        axes[0].set_title("Clasificacion Machine Learning - Alteración", fontsize=15)
        axes[0].axis('equal')
        axes[0].set_xlabel("Este", fontsize=8)
        axes[0].set_ylabel("Norte", fontsize=8)
        axes[0].set_ylim(8716000, 8717600)
        axes[0].tick_params(axis='y', labelsize=8)
        axes[0].tick_params(axis='x', labelsize=8)
        axes[0].grid()
        sns.scatterplot(
            x="Actual East", y="Actual North", data=self.result_clean,
            hue="Alteracion", palette=ColorOA, s=25, alpha=0.8, ax=axes[1]
        )
        axes[1].legend(
            fontsize=8, facecolor="lightgray", markerscale=1.5,
            edgecolor="black", title="Alteración", title_fontsize=12
        )
        axes[1].set_title("Logueo Geológico - Alteración", fontsize=15)
        axes[1].axis('equal')
        axes[1].set_xlabel("Este", fontsize=8)
        axes[1].set_ylabel("Norte", fontsize=8)
        axes[1].set_ylim(8716000, 8717600)
        axes[1].tick_params(axis='y', labelsize=8)
        axes[1].tick_params(axis='x', labelsize=8)
        axes[1].grid()
        plt.tight_layout()
        plt.show()  
          
    def plotear_litologia(self):
        
        leyendaL = {
            "Skarn": "#548235",
            "Skarn magnetita": '#0000FF',
            'Hornfels': '#99FF66',
            'Porfido feldespatico': '#F8CBAD',
            'Brecha con fragmentos sedimentarios': '#ADFF2F',
            'Granodiorita': '#FFFF00',
            'Brecha con fragmentos igneos': '#FFEBD7',
            'Endoskarn': '#ED7D07',
            'Porfido cuarcifero': '#FF0000',
            25: '#D9D9D9',
            'Sedimentos calcareos':'#00FFFF',
            'Diorita':'#C55A11',
            'Porfido yantac':'#FF6600',
            'Porfido dacitico':'#FF66FF',
            'Basalto montero':'#BFBFBF'
        }
        PredictL = self.result_clean['Litologia_Predict'].unique()
        OriginalL = self.result_clean["Litologia"].unique()
        ColorPL = []
        ColorOL = []
        for element in PredictL:
            try:
                ColorPL.append(leyendaL[element])
            except KeyError:
                ColorPL.append('#FFFFFF') 
        for element in OriginalL:
            try:
                ColorOL.append(leyendaL[element])
            except KeyError:
                ColorOL.append('#FFFFFF') 
        fig, axes = plt.subplots(nrows=1, ncols=2, figsize=(30, 13))
        sns.scatterplot(
            x="Actual East", y="Actual North", data=self.result_clean,
            hue="Litologia_Predict", palette=ColorPL, s=25, alpha=0.8, ax=axes[0]
        )
        axes[0].legend(
            fontsize=8, facecolor="lightgray", markerscale=1.5,
            edgecolor="black", title="Litología", title_fontsize=12
        )
        axes[0].set_title("Clasificacion Machine Learning - Litología", fontsize=15)
        axes[0].axis('equal')
        axes[0].set_xlabel("Este", fontsize=8)
        axes[0].set_ylabel("Norte", fontsize=8)
        axes[0].set_ylim(8716000, 8717600)
        axes[0].tick_params(axis='y', labelsize=8)
        axes[0].tick_params(axis='x', labelsize=8)
        axes[0].grid()
        sns.scatterplot(
            x="Actual East", y="Actual North", data=self.result_clean,
            hue="Litologia", palette=ColorOL, s=25, alpha=0.8, ax=axes[1]
        )
        axes[1].legend(
            fontsize=8, facecolor="lightgray", markerscale=1.5,
            edgecolor="black", title="Litología", title_fontsize=12
        )
        axes[1].set_title("Logueo Geológico - Litología", fontsize=15)
        axes[1].axis('equal')
        axes[1].set_xlabel("Este", fontsize=8)
        axes[1].set_ylabel("Norte", fontsize=8)
        axes[1].set_ylim(8716000, 8717600)
        axes[1].tick_params(axis='y', labelsize=8)
        axes[1].tick_params(axis='x', labelsize=8)
        axes[1].grid()
        plt.tight_layout()
        plt.show()
        
    def toggle_text(self):
        if self.label.isHidden():
            self.label.setText("Dessarrollado por: Felix Recines Trinidad")
            self.label.show()
        else:
            self.label.clear()
            self.label.hide()
        
def _error_no_controlado(tipo, valor, tb):
    # PyQt5 cierra la aplicacion ante cualquier excepcion no capturada; aqui se registra y se muestra
    registrar("Error no controlado:\n" + "".join(traceback.format_exception(tipo, valor, tb)))
    try:
        mensaje = f"{tipo.__name__}: {valor}"
        if LOG_PATH:
            mensaje += f"\n\nDetalle guardado en: {LOG_PATH}"
        QMessageBox.critical(None, "Error inesperado", mensaje)
    except Exception:
        pass


if __name__ == "__main__":
    sys.excepthook = _error_no_controlado
    registrar("Inicio de la aplicacion\n" + diagnostico_entorno())
    app =  QtWidgets.QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(app.exec_())