"""
@file server_grpc.py
@author Maniacos (maniatikoscibernetikos@gmail.com)
@boletas: 2025640260,2025640251, 2025640030
@brief Lógica del servidor detrás del wasap, qeu se conecta a la base de datos.
@practica practica_2
@version 0.1
@date 2026-12-21

@copyright Copyright (c) 2026
"""

import asyncio
import grpc
import secrets
import chat_pb2, chat_pb2_grpc
from BaseDatos import BaseDatos


def registrar(usuario, password, avatar):
    with BaseDatos() as db:
        return db.registrar_usuario(usuario, password, avatar)

def ingresar(usuario,password):
    with BaseDatos() as db:
        respuesta = db.validar_login(usuario,password)
        if respuesta["ok"]:
            datos = respuesta["datos"]
            datos["grupos"] = db.obtener_grupos_usuario(datos["id"])["datos"] or []
            datos["canales"] = db.obtener_canales_usuario(datos["id"])["datos"] or []
        return respuesta
    
def chat_general(id, chat_id,contenido):
    with BaseDatos() as db:
        return db.enviar_mensaje_general(id,chat_id,contenido)

def nuevo_canal(nombre, creador_id):
    with BaseDatos() as db:
        return db.crear_canal(nombre,creador_id)

def crear_grupo(nombre, creador_id):
    with BaseDatos() as db:
        return db.crear_grupo(nombre,creador_id)

def chat_privado(remitente_id,destino_id,contenido):
    with BaseDatos() as db:
        return db.enviar_mensaje_privado(remitente_id,destino_id,contenido)
    

def chat_grupo(remitente_id, grupo_id, contenido):
    with BaseDatos() as db:
        return db.enviar_mensaje_grupo(remitente_id, grupo_id, contenido)

def chat_canal(usuario_id, canal_id, contenido):
    with BaseDatos() as db:
        return db.enviar_mensaje_canal(usuario_id, canal_id, contenido)

def suscribir(usuario_id, canal_id):
    with BaseDatos() as db:
        respuesta = db.suscribirse_canal(usuario_id, canal_id)
        if respuesta["ok"]:
            canales = db.obtener_canales_usuario(usuario_id)
            for fila in canales["datos"] or []:
                if fila["id"] == canal_id:
                    respuesta["datos"]["nombre"] = fila["nombre"]
        return respuesta

def unirse_grupo(usuario_id,grupo_id):
    with BaseDatos() as db:
        respuesta = db.unirse_grupo(usuario_id, grupo_id)
        if respuesta["ok"]:
            grupos = db.obtener_grupos_usuario(usuario_id)
            for fila in grupos["datos"] or []:
                if fila["id"] == grupo_id:
                    respuesta["datos"]["nombre"] = fila["nombre"]
        return respuesta
    
def historial(tipo, destino_id, usuario_id):
    with BaseDatos() as db:
        return db.obtener_historial(tipo, destino_id, usuario_id)

class ServicioChat(chat_pb2_grpc.ChatServicer):    
    def __init__(self):
        self.sesiones = {}
        self.buzones = {}
    
    async def Signup(self, request, context):
        respuesta = await asyncio.to_thread(registrar,request.usuario,request.password,request.avatar)

        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])

        return chat_pb2.Vacio()
    
    async def Login(self,request,context):
        respuesta = await asyncio.to_thread(ingresar,request.usuario,request.password)
        
        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])

        datos = respuesta["datos"]
        token = secrets.token_hex(32)
        self.sesiones[token] = datos
        return chat_pb2.RespuestaLogin(
            id_usuario = datos["id"],
            nombre = datos["usuario"],
            avatar = datos["imagen_local_id"],
            token = token,
            grupos = [chat_pb2.Sala(id=f["id"], nombre=f["nombre"]) for f in datos["grupos"]],
            canales = [chat_pb2.Sala(id=f["id"], nombre=f["nombre"]) for f in datos["canales"]]
        )
            
    async def ChatGeneral(self,request,context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(chat_general,usuario["id"],request.chat_id,request.contenido)
                
        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])

        mensaje = chat_pb2.MensajeRecibido(
            tipo = "general",
            remitente_id  = usuario["id"],
            nombre_remitente =  usuario["usuario"],
            chat_id = request.chat_id,
            contenido = request.contenido
        )
        evento = chat_pb2.Evento(mensaje=mensaje)
        
        for id_destino, buzon in self.buzones.items():
            if id_destino != usuario["id"]:
                await buzon.put(evento)
                
        return chat_pb2.Vacio()
                
    async def usuario_de(self, context):
        token = dict(context.invocation_metadata()).get("token")
        if token not in self.sesiones:
            await context.abort(grpc.StatusCode.UNAUTHENTICATED, "Inicia sesion primero")
        return self.sesiones[token]
    
    async def Escuchar(self, request, context):
        usuario = await self.usuario_de(context)
        buzon = asyncio.Queue()
        self.buzones[usuario["id"]]=buzon
        await self.avisar_conectados()
        try:
            while True:
                # Espera los mensajes qeu son para ese usario
                yield await buzon.get()
        finally:
             # Aqui ya se desconecto el usuario
            self.buzones.pop(usuario["id"],None)
            await self.avisar_conectados()
            
    async def CrearCanal(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(nuevo_canal,request.nombre,usuario["id"])

        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        return chat_pb2.Sala(id=respuesta["datos"]["canal_id"],nombre=respuesta["datos"]["nombre"])
        
    async def CrearGrupo(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(crear_grupo,request.nombre,usuario["id"])

        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        return chat_pb2.Sala(id=respuesta["datos"]["grupo_id"],nombre=respuesta["datos"]["nombre"])

    async def ChatPrivado(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(chat_privado,usuario["id"],request.destino_id,request.contenido)
        
        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        mensaje = chat_pb2.MensajeRecibido(
            tipo = "privado",
            remitente_id  = usuario["id"],
            nombre_remitente =  usuario["usuario"],
            contenido = request.contenido
        )
        evento = chat_pb2.Evento(mensaje=mensaje)
        
        buzon = self.buzones.get(request.destino_id)
        if buzon:
            await buzon.put(evento)    

        return chat_pb2.Vacio()
    
    async def ChatGrupo(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(chat_grupo,usuario["id"],request.destino_id,request.contenido)
        
        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        mensaje = chat_pb2.MensajeRecibido(
            tipo = "grupo",
            remitente_id  = usuario["id"],
            nombre_remitente =  usuario["usuario"],
            chat_id = request.destino_id,
            contenido = request.contenido
        )
        evento = chat_pb2.Evento(mensaje=mensaje)
        
        for id_destino in respuesta["datos"]["destinatarios"]:
            if id_destino != usuario["id"]:
                buzon = self.buzones.get(id_destino)
                if buzon:
                    await buzon.put(evento) 

        return chat_pb2.Vacio()
    
    
    async def ChatCanal(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(chat_canal,usuario["id"],request.destino_id,request.contenido)
        
        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.PERMISSION_DENIED, respuesta["mensaje"])
            
        mensaje = chat_pb2.MensajeRecibido(
            tipo = "canal",
            remitente_id  = usuario["id"],
            nombre_remitente =  usuario["usuario"],
            chat_id = request.destino_id,
            contenido = request.contenido
        )
        evento = chat_pb2.Evento(mensaje=mensaje)
        
        for id_destino in respuesta["datos"]["destinatarios"]:
            buzon = self.buzones.get(id_destino)
            if buzon:
                await buzon.put(evento) 

        return chat_pb2.Vacio()
        
    async def SuscribirCanal(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(suscribir,usuario["id"],request.id)

        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        return chat_pb2.Sala(id=respuesta["datos"]["canal_id"],nombre=respuesta["datos"]["nombre"])
    
    async def UnirseGrupo(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(unirse_grupo,usuario["id"],request.id)

        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        return chat_pb2.Sala(id=respuesta["datos"]["grupo_id"],nombre=respuesta["datos"]["nombre"])
            
    async def Historial(self, request, context):
        usuario = await self.usuario_de(context)
        respuesta = await asyncio.to_thread(historial,request.tipo,request.destino_id,usuario["id"])
        
        if not respuesta["ok"]:
            await context.abort(grpc.StatusCode.INVALID_ARGUMENT, respuesta["mensaje"])
        
        mensajes = []
        for fila in respuesta["datos"]:
            mensajes.append(chat_pb2.MensajeRecibido(
                tipo=request.tipo,
                nombre_remitente=fila["usuario"],
                chat_id=request.destino_id,
                contenido=fila["contenido"],
            ))
        return chat_pb2.RespuestaHistorial(mensajes=mensajes)
    
    async def avisar_conectados(self):
        conectados = {d["id"]: d for d in self.sesiones.values() if d["id"] in self.buzones}

        lista = [chat_pb2.Usuario(id=conectado["id"], nombre=conectado["usuario"], avatar=conectado["imagen_local_id"])
        for conectado in conectados.values()]

        evento = chat_pb2.Evento(activos=chat_pb2.UsuariosActivos(usuarios=lista))

        for buzon in list(self.buzones.values()):
            await buzon.put(evento)
        
        return 0
                
    async def usuario_de(self, context):
        token = dict(context.invocation_metadata()).get("token")
        if token not in self.sesiones:
            await context.abort(grpc.StatusCode.UNAUTHENTICATED, "Inicia sesion primero")
        return self.sesiones[token]
    
async def iniciar_servidor():
    servidor = grpc.aio.server()
    chat_pb2_grpc.add_ChatServicer_to_server(ServicioChat(), servidor)
    servidor.add_insecure_port("0.0.0.0:3025")
    print("Servidor gRPC escuchando en el puerto 3025...")
    await servidor.start()
    await servidor.wait_for_termination()


if __name__ == "__main__":
    asyncio.run(iniciar_servidor())