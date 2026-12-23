import grpc
import chat_pb2, chat_pb2_grpc

SERVIDOR = "3.149.102.2:3025"

with grpc.insecure_channel(SERVIDOR) as canal:
    stub = chat_pb2_grpc.ChatStub(canal)

    try:
        stub.Signup(chat_pb2.PeticionSignup(usuario="prueba", password="1234", avatar=1), timeout=10)
    except grpc.RpcError as e:
        print("Signup:", e.code().name, e.details())  # normal si prueba ya existe

    r = stub.Login(chat_pb2.PeticionLogear(usuario="prueba", password="1234"), timeout=10)
    print("Login:", r.id_usuario, r.nombre)

    stub.ChatGeneral(
        chat_pb2.PeticionChatGeneral(chat_id=1, contenido="hola"),
        metadata=(("token", r.token),), timeout=10)
    print("Mensaje enviado")
