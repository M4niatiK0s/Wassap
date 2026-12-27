"""
@file cliente_gui.py
@author Maniacos (maniatikoscibernetikos@gmail.com)
@boletas: 2025640260,2025640251, 2025640030 
@brief Lógica del cliente para el wassap
@practica practica_2
@version 0.1
@date 2026-12-22

@copyright Copyright (c) 2026
"""



import sys
import os
import grpc
import chat_pb2, chat_pb2_grpc
from PyQt5.QtWidgets import QApplication, QMainWindow, QMessageBox, QInputDialog
from PyQt5.QtCore import QThread, pyqtSignal
from PyQt5.QtGui import QPixmap
from principal import Ui_MainWindow

#Hilo para manejar que le  va llegando al Main
class HiloEscucha(QThread):
    mensaje_recibido = pyqtSignal(object)
    activos_recibidos = pyqtSignal(object)
    desconectados = pyqtSignal(str)
    grupo_nuevo = pyqtSignal(object)
    
    def __init__(self, stub, metadata):
        super().__init__()
        self.stub = stub
        self.metadata = metadata
        self.stream = None
        
    def run(self):
        try:
            self.stream = self.stub.Escuchar(chat_pb2.Vacio(), metadata = self.metadata)
            for evento in self.stream:
                tipo = evento.WhichOneof("tipo_evento")
                if tipo == "mensaje":
                    self.mensaje_recibido.emit(evento.mensaje)
                elif tipo == "activos":
                    self.activos_recibidos.emit(evento.activos.usuarios)
                elif tipo == "nuevo_grupo":
                    self.grupo_nuevo.emit(evento.nuevo_grupo)
        except grpc.RpcError as e:
            if e.code() != grpc.StatusCode.CANCELLED:
                self.desconectados.emit(e.details() or "Conexion perdida con el servidor")
    
    def detener(self):
        if self.stream:
            self.stream.cancel()


class MainWindow(QMainWindow, Ui_MainWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setupUi(self)
        
        self.stackedWidget.setCurrentIndex(0)
        self.setWindowTitle("Maniacos Chat - Desconectado")

        self.hilo = None
        self.canal = None
        self.token = None
        self.stub = None

        self.coneccion = None
        self.mi_id = None
        self.mi_usuario = None

        self.btn_conectar.clicked.connect(self.conectar_servidor)
        self.btn_enviar_gen.clicked.connect(self.enviar_general)
        self.btn_enviar_priv.clicked.connect(self.enviar_privado)
        self.btn_enviar_grupo.clicked.connect(self.enviar_grupo)
        self.btn_crear_grupo.clicked.connect(self.crear_grupo)
        self.btn_enviar_can.clicked.connect(self.enviar_canal)
        self.btn_crear_canal.clicked.connect(self.crear_canal)
        self.btn_suscribir.clicked.connect(self.suscribirse_canal)
        self.btn_unir_a_grupo.clicked.connect(self.agregar_a_grupo)
        self.combo_contactos.currentIndexChanged.connect(self.actualizar_vista_privado)
        self.combo_mis_grupos.currentIndexChanged.connect(self.actualizar_vista_grupo)
        self.combo_mis_canales.currentIndexChanged.connect(self.actualizar_vista_canal)
        self.avatares_usuarios = {}
        self.label_avatar.setScaledContents(True)
        

    def _metadata(self):
        return [("token",self.token)]
    
    def al_recibir_activos(self,usuarios):
            self.combo_contactos.blockSignals(True)
            self.combo_contactos.clear()
            self.avatares_usuarios.clear()
            
            for u in usuarios:
                if u.id != self.mi_id:
                    self.avatares_usuarios[str(u.id)] = u.avatar
                    self.combo_contactos.addItem(u.nombre, u.id)
            
            self.combo_contactos.blockSignals(False)
            self.actualizar_vista_privado()
    
    def al_recibir_mensaje(self, msg):
        if msg.tipo == "general":
            self.lista_general.addItem(f"{msg.nombre_remitente}: {msg.contenido}")
        
        elif msg.tipo == "privado":
            if msg.remitente_id == self.combo_contactos.currentData():
                self.lista_privada.addItem(f"{msg.nombre_remitente}: {msg.contenido}")
        
        elif msg.tipo == "grupo":
            if msg.chat_id == self.combo_mis_grupos.currentData():
                self.lista_grupo.addItem(f"{msg.nombre_remitente}: {msg.contenido}")
        elif msg.tipo == "canal":
            if msg.chat_id == self.combo_mis_canales.currentData():
                remitente = "Tu" if msg.nombre_remitente == self.mi_usuario else msg.nombre_remitente 
                self.lista_canales.addItem(f"{remitente}: {msg.contenido}")
        
    def al_desconectar(self, motivo):
        QMessageBox.warning(self,"Desconectado" ,motivo)
        self.setWindowTitle("Maniacos Chat - Desconectado")
        return self.stackedWidget.setCurrentIndex(0)
    
    
    def closeEvent(self, event):
        if self.hilo:
            self.hilo.detener()
            self.hilo.wait(1000)
        if self.canal:
            self.canal.close()
        event.accept()
    

    def conectar_servidor(self):
        host = self.inp_ip.text().strip()
        port = self.inp_puerto.text().strip()
        user = self.inp_usuario.text().strip()
        password = self.inp_password.text().strip()
                
        
        if host != "3.149.102.2" or port != "3025":
            QMessageBox.warning(self, "IP Incorrecta o Puerto Incorrecto", "Poner datos correctos")
            return
        
        if not (user and password):
            QMessageBox.warning(self, "Datos faltantes", "Por favor completa todos los campos.")
            return
        
        if self.canal is None:
            self.canal = grpc.insecure_channel(f"{host}:{port}")
            self.stub =  chat_pb2_grpc.ChatStub(self.canal)
        
        try:
            res = self.stub.Login(chat_pb2.PeticionLogear(usuario=user, password=password),timeout = 10)
        except grpc.RpcError as e:
            if "incorrectos" in e.details().lower():
                repuesta = QMessageBox.question(self, "Usuario no encontrado",
                                                f"{e.details()}.\n\n¿Deseas agregar '{user} como un usuario nuevo?",QMessageBox.Yes | QMessageBox.No)
                if repuesta != QMessageBox.Yes:
                    return
                avatar_id = int(self.combo_avatar.currentText().replace("avatar_","").replace(".png",""))
                try:
                    self.stub.Signup(
                        chat_pb2.PeticionSignup(usuario=user, password = password, avatar= avatar_id),timeout=10
                    )
                    res = self.stub.Login(chat_pb2.PeticionLogear(usuario=user,password=password),timeout=10)
                except grpc.RpcError as e2:
                    QMessageBox.warning(self, "Error de resgistro", e2.details())
                    return
            else:
                QMessageBox.warning(self,"Error",e.details())        
                return
            
        self.token = res.token
        self.mi_id = res.id_usuario
        self.mi_usuario = user
        self.combo_mis_grupos.blockSignals(True)
        self.combo_mis_grupos.clear()
        for g in res.grupos:
            self.combo_mis_grupos.addItem(f"{g.nombre} (ID: {g.id})", g.id)
        self.combo_mis_grupos.blockSignals(False)
        self.combo_mis_canales.blockSignals(True)
        self.combo_mis_canales.clear()
        for c in res.canales:
            self.combo_mis_canales.addItem(f"{c.nombre} (ID: {c.id})",c.id)
        self.combo_mis_canales.blockSignals(False)
        self.stackedWidget.setCurrentIndex(1)
        self.setWindowTitle(f"Maniacos Chat - {user} (Conectado)")
        self.hilo = HiloEscucha(self.stub, self._metadata())
        self.hilo.mensaje_recibido.connect(self.al_recibir_mensaje)
        self.hilo.activos_recibidos.connect(self.al_recibir_activos)
        self.hilo.desconectados.connect(self.al_desconectar)
        self.hilo.grupo_nuevo.connect(self.al_nuevo_grupo)
        self.hilo.start()
        self.cargar_historial("general",1,self.lista_general)
        self.actualizar_vista_grupo()
        self.actualizar_vista_canal()
        

    def enviar_general(self):
        try:
            msg = self.inp_msg_gen.text().strip()
            if msg == "":
                return
            self.stub.ChatGeneral(
                chat_pb2.PeticionChatGeneral(chat_id=1, contenido=msg),
                metadata=self._metadata(),
                timeout=10
            )
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error", e.details())
            return
        self.lista_general.addItem(f"Tú: {msg}") 
        self.inp_msg_gen.clear()

    def enviar_privado(self):
        if self.combo_contactos.count() == 0:
            QMessageBox.warning(self, "Aviso", "No tienes contacto seleccionado.")
            return
            
        dest_id = self.combo_contactos.currentData()
        if not dest_id:
            return
        
        try:
            msg = self.inp_msg_priv.text().strip()
            if msg == "":
                return
            self.stub.ChatPrivado(
                chat_pb2.PeticionChatPrivado(destino_id = int(dest_id), contenido = msg),
                metadata = self._metadata(),
                timeout = 10
            )
        except grpc.RpcError as e:
            QMessageBox.warning(self, "Error",e.details())
            return
        self.lista_privada.addItem(f"Tú: {msg}")
        self.inp_msg_priv.clear()
        
    def enviar_canal(self):
        if self.combo_mis_canales.count() == 0:
            QMessageBox.warning(self, "Aviso", "No tienes canales seleccionados.")
            return

        seleccion = self.combo_mis_canales.currentData()
        if not seleccion:
            return
        
        try:
            msg = self.inp_msg_can.text().strip()
            if msg == "":
                return
            self.stub.ChatCanal(
                chat_pb2.PeticionChatCanal(destino_id = int(seleccion),contenido = msg),
                metadata = self._metadata(),
                timeout = 10
            )
        except grpc.RpcError as e:
            QMessageBox.warning(self, "Error",e.details())
            return
        
        self.inp_msg_can.clear()
                
    def enviar_grupo(self):
        if self.combo_mis_grupos.count() == 0:
            QMessageBox.warning(self, "Aviso", "No tienes grupos seleccionados.")
            return

        seleccion = self.combo_mis_grupos.currentData()
        if not seleccion:
            return
        
        try:
            msg = self.inp_msg_grup.text().strip()
            if msg == "":
                return
            self.stub.ChatGrupo(
                chat_pb2.PeticionChatGrupo(destino_id = int(seleccion),contenido = msg),
                metadata = self._metadata(),
                timeout = 10
            )
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error",e.details())
            return
        
        texto = f"Tú: {msg}"
        self.lista_grupo.addItem(texto)        
        self.inp_msg_grup.clear()

    #Ya manda los mensajes, ahora vamos a crear grupos y canales

    def crear_grupo(self):
        nombre_grupo = self.inp_nombre_grupo.text().strip()
        if not nombre_grupo:
            return
        try:
            sala = self.stub.CrearGrupo(chat_pb2.PeticionNombre(nombre = nombre_grupo),
            metadata = self._metadata(),
            timeout = 10)
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error", e.details())
            return
            
        self.combo_mis_grupos.addItem(f"{sala.nombre} (ID: {sala.id})",sala.id )
        self.inp_nombre_grupo.clear()


    def crear_canal(self):
        nombre_canal = self.inp_nombre_canal.text().strip()
        if not nombre_canal:
            return
        
        try:
            sala = self.stub.CrearCanal(
                chat_pb2.PeticionNombre(nombre=nombre_canal),
                metadata = self._metadata(),
                timeout = 10)
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error", e.details())
            return
        
        self.combo_mis_canales.addItem(f"{sala.nombre} (ID: {sala.id})", sala.id)
        self.inp_nombre_canal.clear()
       

    def suscribirse_canal(self):
        from PyQt5.QtWidgets import QInputDialog
        canal_id, ok = QInputDialog.getText(self, "Suscribirse", "Ingresa el ID numérico del canal:")
        if not ok:
            return 
        
        if not canal_id.strip().isnumeric():
            QMessageBox.warning(self, "Aviso", "El ID del canal debe ser un número.")
            return
        
        canal_id = int(canal_id.strip())   
        try:
            sala = self.stub.SuscribirCanal(
                chat_pb2.PeticionCanal(id=canal_id),
                metadata = self._metadata(),
                timeout = 10)
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error", e.details())
            return
        
        self.combo_mis_canales.addItem(f"{sala.nombre} (ID: {sala.id})",sala.id)
    
    def agregar_a_grupo(self):
        grupo_id = self.combo_mis_grupos.currentData()
        if not grupo_id:
            QMessageBox.warning(self,"Aviso", "Seleccio a un grupo")
            return
        nombre, ok = QInputDialog.getText(self, "Agregar", "Nombre del usuario: ")
        if not ok or not nombre.strip():
            return
        
        try:
            self.stub.AgregarMiembro(
                chat_pb2.PeticionMiembro(grupo_id=grupo_id, usuario=nombre.strip()),
                metadata = self._metadata(),
                timeout=10
            )
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error",e.details())
            return
        QMessageBox.information(self,"Listo", "Usuario agregado.")
        
    def al_nuevo_grupo(self,sala):
        if self.combo_mis_grupos.findData(sala.id) == -1:
            self.combo_mis_grupos.addItem(f"{sala.nombre} (ID: {sala.id})",sala.id)
    
    
    
    def cargar_historial(self,tipo,destino_id,lista):
        lista.clear()
        try:
            res = self.stub.Historial(
                chat_pb2.PeticionHistorial(tipo=tipo,destino_id=destino_id),
                metadata = self._metadata(),
                timeout =10)
        except grpc.RpcError as e:
            QMessageBox.warning(self,"Error", e.details())
            return
        for mensaje in res.mensajes:
            lista.addItem(f"{mensaje.nombre_remitente}: {mensaje.contenido}")
    
        
    def actualizar_vista_grupo(self):
        grupo_id = self.combo_mis_grupos.currentData()
        if grupo_id:
            self.cargar_historial("grupo",grupo_id,self.lista_grupo)
            
            
    def actualizar_vista_canal(self):
        canal_id = self.combo_mis_canales.currentData()
        if canal_id:
            self.cargar_historial("canal",canal_id,self.lista_canales)
    
    def actualizar_vista_privado(self):
        self.lista_privada.clear()
        if self.combo_contactos.count() > 0:
            dest_id = self.combo_contactos.currentData()
            if not dest_id:
                return
            
            self.cargar_historial("privado", dest_id,self.lista_privada)
            
            avatar_id = self.avatares_usuarios.get(str(dest_id), "1")
            base_dir = os.path.dirname(os.path.abspath(__file__))
            carpeta = os.path.join(base_dir, "Avatar1")
            
            pixmap = QPixmap()
            nombre_avatar = f"avatar_{avatar_id}.png"
            ruta = os.path.join(carpeta,nombre_avatar)
            if os.path.exists(ruta):
                pixmap = QPixmap(ruta)   
            if not pixmap.isNull():
                self.label_avatar.setPixmap(pixmap)
            else:
                print(f"[Debug Avatar] No se encontró imagen para ID {avatar_id} en: {carpeta}")
                if os.path.exists(carpeta):
                    print("[Debug Avatar] Archivos reales en Avatar1:", os.listdir(carpeta))
                self.label_avatar.setText("Sin foto")

        else:
            self.label_avatar.clear()
        
            
    

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())