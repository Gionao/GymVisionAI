"""Isolate Windows camera drivers so timeout can release a blocked capture."""
from multiprocessing import get_context

from .sources import Image, VideoSource


def camera_worker(connection, index, mode):
    import cv2

    device = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    try:
        if not device.isOpened():
            connection.send(None)
            return
        properties = (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FPS)
        for key, value in zip(properties, mode):
            if value:
                device.set(key, value)
        connection.send(dict(zip(("width", "height", "fps"), map(device.get, properties))))
        while connection.recv() == "read":
            ok, frame = device.read()
            if not ok:
                connection.send(None)
                return
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            connection.send(Image(rgb.shape[1], rgb.shape[0], rgb.tobytes()))
    except (EOFError, OSError):
        pass
    finally:
        device.release()
        connection.close()


class CameraSource(VideoSource):
    reconnectable = True

    def __init__(self, index, mode=(0, 0, 0)):
        if not 0 <= index <= 31:
            raise ValueError("Camera index out of range")
        self.index, self.mode = index, mode
        self.worker = self.connection = None
        self.mode_report = {}

    @property
    def active(self):
        return self.worker is not None and self.worker.is_alive()

    def open(self):
        context = get_context("spawn")
        self.connection, child = context.Pipe()
        self.worker = context.Process(target=camera_worker, args=(child, self.index, self.mode), daemon=True)
        try:
            self.worker.start()
        finally:
            child.close()
        self.mode_report = self.receive(4)

    def receive(self, timeout):
        if not self.connection.poll(timeout):
            raise TimeoutError
        result = self.connection.recv()
        if result is None:
            raise EOFError
        return result

    def read(self, timeout):
        self.connection.send("read")
        return self.receive(timeout)

    def capabilities(self):
        return self.mode_report.copy()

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


def enumerate_cameras(limit=4):
    devices = []
    for index in range(limit):
        source = CameraSource(index)
        try:
            source.open()
            devices.append({"index": index, "negotiated": source.capabilities()})
        except (EOFError, OSError, TimeoutError):
            pass
        finally:
            source.close()
    return devices
