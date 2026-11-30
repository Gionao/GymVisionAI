"""Single-source capture with independent bounded consumers."""
from dataclasses import dataclass
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from time import perf_counter_ns
from typing import Callable
from uuid import uuid4

from .sources import Image, VideoSource


@dataclass(frozen=True)
class Frame:
    source_id: str
    camera_id: str | None
    index: int
    monotonic_ns: int
    image: Image


class Consumer:
    def __init__(self, process, finish, capacity, adaptive):
        self.queue = Queue(maxsize=capacity)
        self.process, self.finish = process, finish
        self.adaptive = adaptive
        self.stop = Event()
        self.state = "active"
        self.skipped = self.completed = 0
        self.latency_ns = None
        self.latest = None
        self.due = 0
        self.thread = Thread(target=self.run, daemon=True)
        self.thread.start()

    def offer(self, frame):
        if self.stop.is_set():
            return
        if self.adaptive and (frame.monotonic_ns < self.due or self.queue.unfinished_tasks):
            self.skipped += 1
            return
        try:
            self.queue.put_nowait(frame)
        except Full:
            self.skipped += 1
            self.state = "overflow"
            self.stop.set()

    def run(self):
        try:
            while not self.stop.is_set() or not self.queue.empty():
                try:
                    frame = self.queue.get(timeout=0.05)
                except Empty:
                    continue
                started = perf_counter_ns()
                try:
                    result = self.process(frame)
                    elapsed = perf_counter_ns() - started
                    self.latest = (frame, result)
                    self.latency_ns = perf_counter_ns() - frame.monotonic_ns
                    self.completed += 1
                    if self.adaptive:
                        self.due = max(self.due, started + max(100_000_000, min(1_000_000_000, elapsed * 2)))
                finally:
                    self.queue.task_done()
        except Exception:
            self.state = "failed"
            self.stop.set()
        finally:
            try:
                self.finish("finished" if self.state == "active" else self.state)
                if self.state == "active":
                    self.state = "finished"
            except Exception:
                self.state = "failed"

    def status(self):
        return {"state": self.state, "completed": self.completed, "skipped": self.skipped,
                "latency_ns": self.latency_ns}


class Session:
    def __init__(self, read_timeout=1.0, retries=2):
        self.lock = Lock()
        self.read_timeout, self.retries = read_timeout, retries
        self.thread = None
        self.state = "idle"
        self.latest = None
        self.consumers = {}
        self.source_id = self.camera_id = None
        self.count = self.timeouts = self.reconnects = 0
        self.first_ns = None
        self.negotiated = {}
        self.source = None
        self.capture_id = None

    def start(self, source: VideoSource, camera_id=None, authorized=lambda: True, begin=lambda: None, end=lambda capture_id: None, publish=None):
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                raise RuntimeError("A capture source is already active")
            if any(worker.thread.is_alive() for worker in self.consumers.values()):
                raise RuntimeError("Previous consumers are still finalizing")
            self.stop = Event()
            self.source_id, self.camera_id = str(uuid4()), camera_id
            self.count = self.timeouts = self.reconnects = 0
            self.latest = self.first_ns = None
            self.consumers.clear()
            self.source = source
            self.negotiated = {}
            self.capture_id = None
            self.authorized = authorized
            self.publish = publish
            self.state = "opening"
            self.thread = Thread(target=self.run, args=(source, authorized, begin, end), daemon=True)
            self.thread.start()
            return self.source_id

    def run(self, source, authorized, begin, end):
        previous = 0
        retries = 0
        try:
            if not authorized():
                self.state = "consent_required"
                return
            source.start()
            self.negotiated = source.capabilities()
            self.capture_id = begin()
            self.state = "active"
            while not self.stop.is_set():
                if not authorized():
                    self.state = "consent_revoked"
                    return
                try:
                    image = source.read(getattr(source, "read_timeout", self.read_timeout))
                except (TimeoutError, EOFError, ConnectionError) as error:
                    self.timeouts += isinstance(error, TimeoutError)
                    if retries >= self.retries or not getattr(source, "reconnectable", False):
                        self.state = "timeout" if isinstance(error, TimeoutError) else "disconnected"
                        return
                    retries += 1
                    source.stop()
                    self.state = "reconnecting"
                    if self.stop.wait(min(retries, 2)):
                        break
                    source.start()
                    self.negotiated = source.capabilities()
                    self.reconnects += 1
                    self.state = "active"
                    continue
                retries = 0
                if self.stop.is_set() or not authorized():
                    self.state = "stopped" if self.stop.is_set() else "consent_revoked"
                    return
                if not (2 <= image.width <= 3840 and 2 <= image.height <= 2160
                        and len(image.rgb) == image.width * image.height * 3):
                    raise ValueError("Invalid frame")
                previous = max(perf_counter_ns(), previous + 1)
                with self.lock:
                    frame = Frame(self.source_id, self.camera_id, self.count, previous, image)
                    if self.first_ns is None:
                        self.first_ns = previous
                    self.latest = frame
                    self.count += 1
                    for consumer in self.consumers.values():
                        consumer.offer(frame)
            self.state = "stopped"
        except Exception:
            self.state = "failed"
        finally:
            try:
                source.stop()
            except Exception:
                self.state = "release_failed"
            finally:
                with self.lock:
                    for consumer in self.consumers.values():
                        consumer.stop.set()
            if self.capture_id is not None:
                try:
                    end(self.capture_id)
                except Exception:
                    self.state = "persistence_failed"

    def add_consumer(self, name, process: Callable, finish=lambda state: None, capacity=8, adaptive=False, source_id=None):
        with self.lock:
            if (self.state != "active" or self.stop.is_set() or not self.authorized()
                    or source_id is not None and source_id != self.source_id):
                raise RuntimeError("No active source")
            previous = self.consumers.get(name)
            if previous and previous.thread.is_alive():
                raise RuntimeError("Consumer is already active")
            self.consumers[name] = Consumer(process, finish, capacity, adaptive)

    def stop_consumer(self, name):
        with self.lock:
            consumer = self.consumers.get(name)
            if consumer:
                consumer.stop.set()

    def close(self):
        with self.lock:
            if self.thread is not None:
                self.stop.set()

    def join(self):
        if self.thread is not None:
            self.thread.join()
        for consumer in self.consumers.values():
            consumer.thread.join()

    def status(self):
        with self.lock:
            elapsed = self.latest.monotonic_ns - self.first_ns if self.latest else 0
            return {"state": self.state, "source_id": self.source_id, "camera_id": self.camera_id,
                    "width": self.latest.image.width if self.latest else None,
                    "height": self.latest.image.height if self.latest else None,
                    "observed_fps": (self.count - 1) * 1e9 / elapsed if elapsed else None,
                    "received": self.count, "negotiated": self.negotiated,
                    "capture_id": str(self.capture_id) if self.capture_id else None,
                    "source_dropped": getattr(self.source, "dropped", None),
                    "transport": getattr(self.source, "transport", None), "timeouts": self.timeouts, "reconnects": self.reconnects,
                    "consumers": {name: worker.status() for name, worker in self.consumers.items()}}
