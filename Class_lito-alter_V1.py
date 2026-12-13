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
# En el .exe los archivos empaquetados quedan en sys._MEIPASS
BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
qtCreatorFile = os.path.join(BASE_DIR, "inter1.ui")
Ui_MainWindow, QtBaseClass = uic.loadUiType(qtCreatorFile)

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
        try:
            PData = self.data1[data1Sel]
        except KeyError as e:
            mensaje = f"Error: {e}. Una o más columnas no se encontraron en la hoja BD_Mallas_DobleBanco"
            QMessageBox.critical(self, "Columnas faltantes en la hoja 'BD_Mallas_DobleBanco'", mensaje)           
            self.error1.setText("Se recomienda revisar las columnas del archivo y volver a importar")
            self.carga.clear()
            return
        except Exception as e:
            mensaje = f"Error: {e}. Una o más columnas no se encontraron en la hoja BD_Mallas_DobleBanco"
            QMessageBox.critical(self, "Columnas faltantes en la hoja 'BD_Mallas_DobleBanco'", mensaje)           
            self.error1.setText("Se recomienda revisar las columnas del archivo y volver a importar")
            self.carga.clear()
            return
        PData = PData.copy()
        PData.rename(columns={'Mo':'Mo_SGS', 'Fe':'Fe_SGS'}, inplace=True)
        mapeoLito = {1 : 'Diorita', 2: 'Granodiorita', 3:'Porfido feldespatico',
                 4: 'Porfido cuarcifero', 5 :'Porfido dacitico', 6: 'Porfido yantac',
                10 : 'Hornfels', 11: 'Skarn', 12: 'Skarn magnetita', 13:'Basalto montero', 7:'Endoskarn',
                14:'Sedimentos calcareos', 19:'Brecha con fragmentos igneos', 20: 'Brecha con fragmentos sedimentarios'}
        mapeoAlter = {10:'Skarn de serpentina-magnetita', 18:'Skarn de magnetita', 12:'Hornfels de Diopsido',
              2:'Potasica', 4:'Filica', 3:'Propilitica', 6:'Silicificacion', 9:'Skarn de Actinolita-Tremolita', 
              15:'Sedimentos calcareos - marmol'}
        PData['Litologia'] = PData['LITOLOGY'].replace(mapeoLito)
        PData['Alteracion'] = PData['ALTERATION'].replace(mapeoAlter)
        data2Sel = ['SAMPLE ID','Al', 'Ba','Be','Bi','Ca','Cd','Co','Cr','F','Ga','K','La','Factor(1.66)','Mn','Na','Ni','P',
                     'Pb','S','Sb','Sc','Sr','Ti','V','W','Y','Zn','Zr']  
        self.Barra.setValue(int(2 * (100 / total_steps)))  
        try:
           SData = self.data2[data2Sel]    
        except KeyError as e:
            mensaje = f"Error: {e}. Una o más columnas no se encontraron en la hoja LeyesLab_Externo"
            QMessageBox.critical(self, "Columnas faltantes en la hoja 'LeyesLab_Externo'", mensaje) 
            self.error1.setText("Se recomienda revisar las columnas del archivo y volver a importar")
            self.carga.clear()
            return
        except Exception as e:
            mensaje = f"Error: {e}. Una o más columnas no se encontraron en la hoja LeyesLab_Externo"
            QMessageBox.critical(self, "Columnas faltantes en la hoja 'LeyesLab_Externo'", mensaje) 
            self.error1.setText("Se recomienda revisar las columnas del archivo y volver a importar")
            self.carga.clear()
            return
        renameSData = {'SAMPLE ID':'Sample_ID', 'Al':'Al_%', 'Ba':'Ba_ppm', 'Be':'Be_ppm', 'Bi':'Bi_ppm', 'Ca':'Ca_%', 'Cd':'Cd_ppm', 'Co':'Co_ppm',
                        'Cr':'Cr_ppm','F':'F_ppm','Ga':'Ga_ppm','K':'K_%','La':'La_ppm','Factor(1.66)':'Mg_%','Mn':'Mn_ppm','Na':'Na_%',
                     'Ni':'Ni_ppm','P':'P_%','Pb':'Pb_ppm','S':'S_%','Sb':'Sb_ppm','Sc':'Sc_ppm','Sr':'Sr_ppm','Ti':'Ti_%','V':'V_ppm',
                     'W':'W_ppm','Y':'Y_ppm','Zn':'Zn_ppm','Zr':'Zr_ppm'}
        SData = SData.copy()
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
            mensaje = f"Error: {e}. Una o más columnas no se encontraron en la hoja LeyesLab_Externo"
            QMessageBox.critical(self, "Columnas faltantes en la hoja 'LeyesLab_Externo'", mensaje)
            self.error1.setText("Se recomienda revisar las columnas del archivo y volver a importar")
            self.carga.clear()
            return

        
        self.TData['Feldespato(Ort+Mic)'] = self.TData['Orthoclase'] + self.TData['Microcline']
        self.TData['Anfibol(Act+Tr)'] = self.TData['Actinolite'] + self.TData['Tremolite']
        self.TData['Serpentina(Ant+Liz)'] = self.TData['Antigorite'] + self.TData['Lizardite']
        self.TData['Plagioclasa(Olig+Alb)'] = self.TData['Oligoclase'] + self.TData['Albite']
        self.TData['Carbonatos(Dol+Cal)'] = self.TData['Calcite'] + self.TData['Dolomite']
        self.TData.replace(' ', np.nan, inplace=True)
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
        # Convertir a numero las columnas de los modelos: textos como 'IS' (muestra insuficiente),
        # formulas pegadas como texto, espacios, etc. pasan a NaN y esas filas se descartan abajo
        # en lugar de romper la conversion a float.
        filas_antes = len(self.TData.dropna(subset=self.features_Total))
        self.TData[self.features_Total] = self.TData[self.features_Total].apply(pd.to_numeric, errors='coerce')
        self.TData = self.TData.dropna(subset=self.features_Total)
        self.filas_texto_descartadas = filas_antes - len(self.TData)
        self.Barra.setValue(int(5 * (100 / total_steps)))
        self.TData[self.features_Total] = self.TData[self.features_Total].astype('float64')
        if self.filas_texto_descartadas > 0:
            self.error1.setText(f"Procesamiento de Datos Se Ejecuto Correctamente. Se descartaron {self.filas_texto_descartadas} muestras con valores no numericos (ej. 'IS')")
        else:
            self.error1.setText("Procesamiento de Datos Se Ejecuto Correctamente")
        self.Folder.setEnabled(True)
        self.carga.clear()


    def seleccionar_carpeta(self):
        self.error1.clear()
        folder_path = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta")
        if folder_path:
            try:
                self.ModelRocas = load(f'{folder_path}/1-Rocas.joblib') #1-XGBClassifier_Rocas.joblib
                self.ModelMetasedimentario = load(f'{folder_path}/2-Lito_Metased.joblib') #2-LGBMClassifier_Lito_Metased.joblib
                self.ModelIntrusivo = load(f'{folder_path}/3-Lito_Intrusivo.joblib') #3-XGBClassifier_Lito_Intrusivo.joblib
                self.ModelBrecha = load(f'{folder_path}/4-Lito_Brecha.joblib') #4-LGBMClassifier_Lito_Brecha.joblib
                self.ModelAlterInt = load(f'{folder_path}/5-Alter_Int.joblib')  #5-LGBMClassifier_Alter_Int.joblib
                self.error1.setText("Los modelos se han cargado correctamente.")
                self.Class.setEnabled(True)
            except Exception as e:
                mensaje = f"Error: {e}. Revisar que la carpeta sea la correcta, o ningun modelo se elimino"
                QMessageBox.critical(self, "Error al cargar modelos", mensaje)

    def realizar_prediccion(self):
        self.error1.clear()
        try:
            os.environ["LOKY_MAX_CPU_COUNT"] = "4" 
            total_steps = 4
            self.carga.setText("Clasificando Rocas")
            self.Barra.setValue(int(1 * (100 / total_steps)))
            self.TData['Roca_Predict'] = self.ModelRocas.predict(self.TData[self.features_Rocas])
            rocas_labels = { 0 : 'Brecha',  1:'Intrusivo',  2:'Metasedimentario'}
            self.TData['Roca_Predict'] = self.TData['Roca_Predict'].replace(rocas_labels)
            Roca_Prob = self.ModelRocas.predict_proba(self.TData[self.features_Rocas])
            max_prob_roca = np.max(Roca_Prob, axis=1)
            self.TData['Roca_Prob'] = max_prob_roca
            Metased = self.TData[self.TData['Roca_Predict'] == 'Metasedimentario']
            Intrusivo = self.TData[self.TData['Roca_Predict'] == 'Intrusivo']
            Brecha = self.TData[self.TData['Roca_Predict'] == 'Brecha']
            Metased = Metased.copy()  
            Metased['Litologia_Predict'] = self.ModelMetasedimentario.predict(Metased[self.features_Metasedimentarios])
            metased_labels = { 0 : 'Hornfels',  1:'Sedimentos calcareos',  2:'Skarn', 3:'Skarn magnetita'}
            Metased['Litologia_Predict'] = Metased['Litologia_Predict'].replace(metased_labels)
            self.carga.setText("Clasificando Litologias")
            self.Barra.setValue(int(2 * (100 / total_steps)))
            Meta_Prob = self.ModelMetasedimentario.predict_proba(Metased[self.features_Metasedimentarios])
            max_prob_sed = np.max(Meta_Prob, axis=1)
            Metased['Litologia_Prob'] = max_prob_sed
            Intrusivo = Intrusivo.copy()
            Intrusivo['Litologia_Predict'] =  self.ModelIntrusivo.predict(Intrusivo[self.features_Intrusivos])
            intrusivo_labels = { 0 : 'Diorita',  1:'Granodiorita',  2:'Porfido cuarcifero', 3:'Porfido dacitico', 4:'Porfido feldespatico', 5: 'Porfido yantac'}
            Intrusivo['Litologia_Predict'] = Intrusivo['Litologia_Predict'].replace(intrusivo_labels)
            Int_Prob = self.ModelIntrusivo.predict_proba(Intrusivo[self.features_Intrusivos])
            max_prob_int = np.max(Int_Prob, axis=1)
            Intrusivo['Litologia_Prob'] = max_prob_int
            Brecha = Brecha.copy()
            Brecha['Litologia_Predict'] = self.ModelBrecha.predict(Brecha[self.features_Brechas])
            Brecha_labels =  {0: 'Brecha con fragmentos igneos', 1: 'Brecha con fragmentos sedimentarios'}
            Brecha['Litologia_Predict'] = Brecha['Litologia_Predict'].replace(Brecha_labels)
            Bx_Prob = self.ModelBrecha.predict_proba(Brecha[self.features_Brechas])
            max_prob_bx = np.max(Bx_Prob, axis=1)
            Brecha['Litologia_Prob'] = max_prob_bx
            self.carga.setText("Clasificando Alteraciones")
            self.Barra.setValue(int(3 * (100 / total_steps)))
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
            datos_predecir['Alteracion_Predict'] = self.ModelAlterInt.predict(datos_predecir[self.feautures_Alter_Int])
            Alter_Int_labels =  {0: 'Filica', 1: 'Potasica', 2: 'Propilitica'}
            datos_predecir['Alteracion_Predict'] = datos_predecir['Alteracion_Predict'].replace(Alter_Int_labels)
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
            self.result_clean = self.result_clean.copy()
            self.result_clean['Cod_Litologia_Predict'] = self.result_clean['Litologia_Predict'].replace(mapeoCodLito)
            self.result_clean['Cod_Alteracion_Predict'] = self.result_clean['Alteracion_Predict'].replace(mapeoCodAlter)
            self.result_clean['Banco'] = self.result_clean['Sample Site Name'].str.slice(0,4)
            self.result_clean['Banco'] = self.result_clean['Banco'].astype('int')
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
            self.error1.setText("La clasificacion se completo correctamente")
            self.Export.setEnabled(True)
            self.plit.setEnabled(True)
            self.palter.setEnabled(True)
            self.selectM.setEnabled(True)
            self.MostrarMalla.setEnabled(True)
            self.carga.clear()
        except ValueError as e:
            mensaje = f"Error: {e}. Revisar que el archivo excel, incluya todos los datos completos en valores de ICP y XRD; o pruebe con otro archivo"
            QMessageBox.critical(self, "Error al clasificar", mensaje)
            self.carga.clear()
        except Exception as e:
            mensaje = f"Error: {e}. Revisar que el archivo excel, incluya todos los datos completos en valores de ICP y XRD; o pruebe con otro archivo"
            QMessageBox.critical(self, "Error al clasificar", mensaje)
            self.carga.clear()
        self.plot = self.export.copy()
        self.plot['Malla'] = self.export['Sample Site Name'].str.slice(0,10)
        self.plot['Taladro'] = self.export['Sample Site Name'].str.slice(-4)
        self.list = sorted(self.plot['Malla'].unique())
        #dflista = pd.DataFrame(self.plot['Malla'].unique())
        #dflista = dflista.rename(columns={0:"Malla"})
        #dflista = dflista.sort_values("Malla")
        #dflista = dflista.astype(str)
        self.ListaLook.addItems(self.list)
        #self.Lista.addItems(dflista['Malla'].tolist())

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
        
if __name__ == "__main__":
    app =  QtWidgets.QApplication(sys.argv)
    window = App()
    window.show()
    sys.exit(app.exec_())