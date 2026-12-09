import socket
import threading
from datetime import datetime
from pathlib import Path

_SERVIDOR_INICIADO = False
_LOCK = threading.Lock()


def _manejar_cliente_smtp(conn: socket.socket, addr, archivo_log: Path | None):
    with conn:
        conn.sendall(b"220 localhost SimpleSMTP OIRS Padre Las Casas Ready\r\n")
        buffer = b""
        en_datos = False
        lineas_mensaje = []
        remitente = ""
        destinatarios = []

        while True:
            chunk = conn.recv(4096)
            if not chunk:
                break
            buffer += chunk

            while b"\r\n" in buffer:
                linea_bytes, buffer = buffer.split(b"\r\n", 1)
                linea = linea_bytes.decode("utf-8", errors="replace")

                if en_datos:
                    if linea == ".":
                        en_datos = False
                        cuerpo = "\n".join(lineas_mensaje)
                        marca = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        registro = (
                            f"\n{'='*60}\n"
                            f"[SMTP LOCAL {marca}] De: {remitente} | Para: {', '.join(destinatarios)}\n"
                            f"{'-'*60}\n{cuerpo}\n{'='*60}\n"
                        )
                        print(registro, flush=True)
                        if archivo_log:
                            archivo_log.parent.mkdir(parents=True, exist_ok=True)
                            with archivo_log.open("a", encoding="utf-8") as f:
                                f.write(registro)
                        lineas_mensaje = []
                        conn.sendall(b"250 2.0.0 OK Mensaje aceptado por SMTP local\r\n")
                    else:
                        if linea.startswith(".."):
                            linea = linea[1:]
                        lineas_mensaje.append(linea)
                    continue

                cmd = linea.upper()
                if cmd.startswith("EHLO") or cmd.startswith("HELO"):
                    conn.sendall(b"250-localhost\r\n250 OK\r\n")
                elif cmd == "STARTTLS":
                    conn.sendall(b"502 5.5.1 STARTTLS not supported on local server\r\n")
                elif cmd.startswith("MAIL FROM:"):
                    remitente = linea.split(":", 1)[1].strip()
                    conn.sendall(b"250 2.1.0 Sender OK\r\n")
                elif cmd.startswith("RCPT TO:"):
                    destinatarios.append(linea.split(":", 1)[1].strip())
                    conn.sendall(b"250 2.1.5 Recipient OK\r\n")
                elif cmd == "DATA":
                    en_datos = True
                    lineas_mensaje = []
                    conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                elif cmd == "RSET":
                    remitente = ""
                    destinatarios = []
                    lineas_mensaje = []
                    conn.sendall(b"250 2.0.0 Reset OK\r\n")
                elif cmd == "NOOP":
                    conn.sendall(b"250 2.0.0 OK\r\n")
                elif cmd == "QUIT":
                    conn.sendall(b"221 2.0.0 Bye\r\n")
                    return
                else:
                    conn.sendall(b"250 2.0.0 OK\r\n")


def iniciar_servidor_smtp_local(host: str = "127.0.0.1", port: int = 1025, archivo_log: Path | None = None):
    """Inicia un servidor SMTP local en segundo plano (daemon) si el puerto está libre."""
    global _SERVIDOR_INICIADO
    with _LOCK:
        if _SERVIDOR_INICIADO:
            return

        def _bucle_servidor():
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
                    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    srv.bind((host, port))
                    srv.listen(5)
                    while True:
                        conn, addr = srv.accept()
                        t = threading.Thread(
                            target=_manejar_cliente_smtp,
                            args=(conn, addr, archivo_log),
                            daemon=True,
                        )
                        t.start()
            except OSError:
                # Si el puerto ya está en uso (ej. autoreload de Django), no interrumpe el arranque
                pass

        hilo = threading.Thread(target=_bucle_servidor, daemon=True)
        hilo.start()
        _SERVIDOR_INICIADO = True