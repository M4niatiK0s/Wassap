import grpc
import chat_pb2, chat_pb2_grpc

SERVIDOR = "3.149.102.2:3025"

with grpc.insecure_channel(SERVIDOR) as canal:
    stub = chat_pb2_grpc.ChatStub(canal)

    try:
        stub.Signup(chat_pb2.PeticionSignup(usuario="beto", password="1234", avatar=2), timeout=10)
    except grpc.RpcError as e:
        print("Signup:", e.code().name, e.details())  # normal si beto ya existe

    r = stub.Login(chat_pb2.PeticionLogear(usuario="beto", password="1234"), timeout=10)
    print("Beto escuchando... (Ctrl+C para salir)")

    for evento in stub.Escuchar(chat_pb2.Vacio(), metadata=(("token", r.token),)):
        if evento.WhichOneof("tipo_evento") == "mensaje":
            print(evento.mensaje.nombre_remitente, ":", evento.mensaje.contenido)
        else:
            print("Conectados:", [u.nombre for u in evento.activos.usuarios])
