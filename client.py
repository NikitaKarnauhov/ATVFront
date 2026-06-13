import asyncio
import logging
import queue

from PySide6.QtCore import QThread, Signal, QObject, QTimer

from androidtvremote2 import (
    AndroidTVRemote, CannotConnect, InvalidAuth, ConnectionClosed,
)

log = logging.getLogger(__name__)


class RemoteClient(QObject):
    connected = Signal()
    connection_failed = Signal(str)
    pairing_ready = Signal()
    pairing_done = Signal()
    pairing_failed = Signal(str)

    def __init__(self, client_name, certfile, keyfile, host, port=6466, parent=None):
        super().__init__(parent)
        self._client_name = client_name
        self._certfile = certfile
        self._keyfile = keyfile
        self._host = host
        self._port = port
        self._runner = _LoopRunner()
        self._runner.start()
        self._alive = True
        self._pairing_future = None
        self._remote = None

        self._q = queue.Queue()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._poll)
        self._timer.start(50)

    def connect_to(self):
        self._submit(self._do_connect(), "connected")

    def start_pairing(self):
        self._runner.wait_ready()
        loop = self._runner._loop
        self._pairing_future = loop.create_future()
        self._submit(self._do_full_pairing(), "pairing_done")

    def finish_pairing(self, code):
        if self._pairing_future and not self._pairing_future.done():
            self._runner._loop.call_soon_threadsafe(
                lambda: self._pairing_future.set_result(code)
            )

    def shutdown(self):
        self._alive = False
        self._timer.stop()
        if self._remote:
            try:
                self._runner._loop.call_soon_threadsafe(self._remote.disconnect)
            except Exception:
                pass
            self._remote = None
        self._runner.stop()
        if not self._runner.wait(3000):
            self._runner.terminate()
            self._runner.wait(1000)

    def send_key(self, key_code, direction=0):
        if not self._remote:
            return
        self._runner._loop.call_soon_threadsafe(
            self._remote.send_key_command, key_code, direction,
        )
        log.info("Sent %s", key_code)

    def _poll(self):
        try:
            while True:
                kind, payload = self._q.get_nowait()
                if kind == "connected":
                    self.connected.emit()
                elif kind == "connection_failed":
                    self.connection_failed.emit(payload)
                elif kind == "pairing_ready":
                    self.pairing_ready.emit()
                elif kind == "pairing_done":
                    self.pairing_done.emit()
                elif kind == "pairing_failed":
                    self.pairing_failed.emit(payload)
        except queue.Empty:
            pass

    def _submit(self, coro, result_kind):
        self._runner.wait_ready()
        future = asyncio.run_coroutine_threadsafe(coro, self._runner._loop)

        def _done(fut):
            if not self._alive:
                return
            try:
                _ = fut.result()
            except asyncio.TimeoutError:
                self._q.put(("connection_failed", "connection_timeout"))
            except CannotConnect:
                self._q.put(("connection_failed", "cannot_connect"))
            except InvalidAuth:
                self._q.put(("connection_failed", "invalid_auth"))
            except ConnectionClosed:
                err_kind = "pairing_failed" if result_kind == "pairing" else "connection_failed"
                self._q.put((err_kind, "connection_closed"))
            except Exception as exc:
                err_kind = "pairing_failed" if result_kind == "pairing" else "connection_failed"
                self._q.put((err_kind, str(exc)))
            else:
                self._q.put((result_kind, None))

        future.add_done_callback(_done)

    async def _do_connect(self):
        remote = AndroidTVRemote(
            client_name=self._client_name,
            certfile=self._certfile,
            keyfile=self._keyfile,
            host=self._host,
            api_port=self._port,
        )
        await remote.async_generate_cert_if_missing()
        await asyncio.wait_for(remote.async_connect(), timeout=8)
        self._remote = remote
        log.info("Connected to %s:%d", self._host, self._port)

    async def _do_full_pairing(self):
        remote = AndroidTVRemote(
            client_name=self._client_name,
            certfile=self._certfile,
            keyfile=self._keyfile,
            host=self._host,
            api_port=self._port,
        )
        await remote.async_generate_cert_if_missing()
        await asyncio.wait_for(remote.async_start_pairing(), timeout=10)
        log.info("Pairing started — code shown on TV")
        self._q.put(("pairing_ready", None))

        code = await asyncio.wait_for(self._pairing_future, timeout=60)
        log.info("Sending pairing code: %s", code)
        await remote.async_finish_pairing(code)
        remote.disconnect()
        log.info("Pairing completed")


class _LoopRunner(QThread):
    def __init__(self):
        super().__init__()
        self._loop = None
        self._ready = __import__("threading").Event()

    def run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._ready.set()
        self._loop.run_forever()
        self._loop.close()

    def stop(self):
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

    def wait_ready(self, timeout=5):
        self._ready.wait(timeout)
