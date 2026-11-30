"""Decode explicitly configured HTTP MPEG-TS without redirects or nested URLs."""
from http.client import HTTPConnection
from ipaddress import IPv4Address, IPv4Network
from multiprocessing import get_context
from urllib.parse import urlsplit

from .sources import Image, VideoSource


PRIVATE_NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


class HttpInput:
    reconnectable = True

    def __init__(self, url, allowed):
        parsed = urlsplit(url)
        address = IPv4Address(parsed.hostname or "")
        port = parsed.port or 80
        if (parsed.scheme != "http" or parsed.username is not None or parsed.fragment
                or not any(address in network for network in PRIVATE_NETWORKS)
                or (str(address), port) not in allowed):
            raise ValueError("Camera endpoint is not authorized")
        self.address, self.port = str(address), port
        self.target = parsed.path or "/"
        if parsed.query:
            self.target += "?" + parsed.query
        self.connection = self.container = self.response = None

    @property
    def active(self):
        return self.container is not None

    def open(self):
        import av

        self.connection = HTTPConnection(self.address, self.port, timeout=2)
        self.connection.request("GET", self.target, headers={"Accept": "video/mp2t"})
        self.response = self.connection.getresponse()
        if self.response.status != 200:
            raise EOFError
        self.container = av.open(self.response, format="mpegts", mode="r",
                                 options={"protocol_whitelist": "pipe", "probesize": "32768",
                                          "analyzeduration": "500000"})
        stream = self.container.streams.video[0]
        stream.codec_context.options = {"max_pixels": str(3840 * 2160)}
        self.frames = self.container.decode(stream)

    def read(self, timeout):
        frame = next(self.frames, None)
        if frame is None:
            raise EOFError
        if not (2 <= frame.width <= 3840 and 2 <= frame.height <= 2160):
            raise ValueError("Invalid camera frame")
        return Image(frame.width, frame.height, frame.to_ndarray(format="rgb24").tobytes())

    def close(self):
        try:
            if self.container:
                self.container.close()
                self.container = None
        finally:
            if self.response:
                self.response.close()
                self.response = None
            if self.connection:
                self.connection.close()
                self.connection = None



def network_worker(connection, source):
    try:
        import av

        with av.logging.Capture():
            source.open()
        connection.send(True)
        while connection.recv() == "read":
            with av.logging.Capture():
                image = source.read(0)
            connection.send(image)
    except Exception:
        pass
    finally:
        try:
            source.close()
        finally:
            connection.close()


class NetworkSource(VideoSource):
    def __init__(self, source, open_timeout=5):
        self.source, self.open_timeout = source, open_timeout
        self.worker = self.connection = None

    @property
    def active(self):
        return self.worker is not None and self.worker.is_alive()

    def open(self):
        context = get_context("spawn")
        self.connection, child = context.Pipe()
        self.worker = context.Process(target=network_worker, args=(child, self.source), daemon=True)
        try:
            self.worker.start()
        finally:
            child.close()
        self.receive(self.open_timeout)

    def receive(self, timeout):
        if not self.connection.poll(timeout):
            raise TimeoutError
        return self.connection.recv()

    def read(self, timeout):
        try:
            self.connection.send("read")
            return self.receive(timeout)
        except (BrokenPipeError, ConnectionResetError):
            raise EOFError from None

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        if self.worker is not None:
            if self.worker.pid is not None:
                self.worker.join(0.2)
                if self.worker.is_alive():
                    self.worker.kill()
                    self.worker.join()
            self.worker.close()
            self.worker = None


class HttpSource(NetworkSource):
    reconnectable = True

    def __init__(self, url, allowed):
        super().__init__(HttpInput(url, allowed))
        self.port = self.source.port


class RtmpSource(VideoSource):
    """Receive from a local publisher using the standalone FFmpeg executable."""

    read_timeout = 5

    def __init__(self, port):
        from queue import Queue
        from threading import Event

        if not 1024 <= port <= 65535:
            raise ValueError("Invalid RTMP loopback port")
        self.port = port
        self.process = self.worker = None
        self.closed = Event()
        self.queue = Queue(maxsize=2)
        self.dropped = 0

    @property
    def active(self):
        return self.worker is not None and self.worker.is_alive()

    def open(self):
        from os import getenv
        from subprocess import CREATE_NO_WINDOW, DEVNULL, PIPE, Popen
        from threading import Thread

        self.process = Popen([getenv("GYMVISION_FFMPEG", "ffmpeg"), "-nostdin",
                              "-hide_banner", "-loglevel", "error", "-listen", "1",
                              "-listen_timeout", "8", "-protocol_whitelist", "rtmp,tcp",
                              "-analyzeduration", "100000", "-probesize", "32768",
                              "-f", "flv", "-i", f"rtmp://127.0.0.1:{self.port}/live/capture",
                              "-map", "0:v:0", "-c:v", "ppm", "-pix_fmt", "rgb24",
                              "-flush_packets", "1", "-f", "image2pipe", "pipe:1"],
                             stdin=DEVNULL, stdout=PIPE, stderr=DEVNULL, creationflags=CREATE_NO_WINDOW)
        self.worker = Thread(target=self.decode, daemon=True)
        self.worker.start()

    def decode(self):
        from queue import Full

        pipe = self.process.stdout
        try:
            while not self.closed.is_set() and pipe.readline(16) == b"P6\n":
                width, height = map(int, pipe.readline(32).split())
                if not (2 <= width <= 3840 and 2 <= height <= 2160) or pipe.readline(16) != b"255\n":
                    break
                size = width * height * 3
                rgb = pipe.read(size)
                if len(rgb) != size:
                    break
                try:
                    self.queue.put_nowait(Image(width, height, rgb))
                except Full:
                    self.dropped += 1
        except (OSError, ValueError):
            pass

    def read(self, timeout):
        from queue import Empty

        try:
            return self.queue.get(timeout=timeout)
        except Empty:
            if not self.active:
                raise EOFError from None
            raise TimeoutError from None

    def close(self):
        self.closed.set()
        if self.process is not None:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
            if self.worker is not None:
                self.worker.join()
            self.process.stdout.close()
