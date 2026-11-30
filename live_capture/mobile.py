"""One-shot LAN pairing and an isolated WebRTC receive application."""
import asyncio
from hashlib import sha256
from ipaddress import ip_address, ip_network
from queue import Empty, Full, Queue
from secrets import token_urlsafe
from threading import Event, Lock
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from .sources import Image, VideoSource


class Pairing:
    lifetime_seconds = 120

    def __init__(self):
        self.lock = Lock()
        self.key = None
        self.expires = 0
        self.active = None

    def issue(self, context=None):
        token = token_urlsafe(32)
        with self.lock:
            self.key = sha256(token.encode()).digest()
            self.expires = monotonic() + self.lifetime_seconds
            self.context = context or {}
        return token

    def consume(self, token, source):
        key = sha256(token.encode()).digest()
        with self.lock:
            from hmac import compare_digest

            if (self.key is None or monotonic() >= self.expires or self.active is not None
                    or not compare_digest(key, self.key)):
                return None
            self.key = None
            self.active = source
            return self.context

    def release(self, source):
        with self.lock:
            if self.active is source:
                self.active = None

    def revoke(self):
        with self.lock:
            self.key = None
            if self.active:
                self.active.close()


class PhoneSource(VideoSource):
    read_timeout = 6
    def __init__(self):
        self.closed = Event()
        self.frames = Queue(maxsize=1)
        self.dropped = 0
        self.transport = None

    @property
    def active(self):
        return not self.closed.is_set()

    def open(self):
        if self.closed.is_set():
            raise EOFError

    def close(self):
        self.closed.set()

    def feed(self, image):
        try:
            self.frames.put_nowait(image)
        except Full:
            self.dropped += 1

    def read(self, timeout):
        if self.closed.is_set():
            raise EOFError
        try:
            return self.frames.get(timeout=timeout)
        except Empty:
            if self.closed.is_set():
                raise EOFError from None
            raise TimeoutError from None


def mobile_app(session, pairing, origin, network):
    from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    subnet = ip_network(network)

    @app.middleware("http")
    async def restrict(request, call_next):
        from fastapi.responses import Response

        peer = request.client.host if request.client else ""
        if not peer or ip_address(peer) not in subnet or request.headers.get("host") != origin.split("//")[1]:
            return Response(status_code=403)
        response = await call_next(request)
        response.headers.update({"Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
                                 "Permissions-Policy": "camera=(self), microphone=()",
                                 "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'"})
        return response

    @app.get("/", response_class=HTMLResponse)
    async def page():
        return MOBILE_HTML

    @app.get("/phone.js")
    async def script():
        from fastapi.responses import Response

        return Response(MOBILE_JS, media_type="application/javascript")

    @app.post("/offer")
    async def offer(request: Request):
        if request.headers.get("origin") != origin:
            raise HTTPException(403)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 32_768:
                raise HTTPException(413)
        import json

        try:
            payload = json.loads(body)
            token, description = payload["token"], payload["sdp"]
            if not isinstance(token, str) or not isinstance(description, str):
                raise ValueError
        except (TypeError, ValueError, KeyError):
            raise HTTPException(400) from None
        lines = description.splitlines()
        if sum(line.startswith("m=") for line in lines) != 1 or not any(
                line.startswith("m=video ") for line in lines):
            raise HTTPException(400)
        # Accept connectivity checks initiated by the phone. Never resolve or dial
        # addresses supplied in its SDP.
        sdp = "\r\n".join(line for line in lines if not line.startswith(
            ("a=candidate:", "a=end-of-candidates"))) + "\r\n"
        source = PhoneSource()
        context = pairing.consume(token, source)
        if context is None:
            raise HTTPException(403)
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        tasks = set()

        async def receive(track):
            next_stats = 0
            try:
                while not source.closed.is_set():
                    frame = await asyncio.wait_for(track.recv(), 5)
                    if not (2 <= frame.width <= 3840 and 2 <= frame.height <= 2160):
                        break
                    image = Image(frame.width, frame.height, frame.to_ndarray(format="rgb24").tobytes())
                    source.feed(image)
                    if monotonic() >= next_stats:
                        reports = await pc.getStats()
                        inbound = next((report for report in reports.values()
                                        if report.type == "inbound-rtp" and report.kind == "video"), None)
                        if inbound is not None:
                            source.transport = {"packets_received": inbound.packetsReceived,
                                                "packets_lost": inbound.packetsLost,
                                                "jitter_rtp_ticks": inbound.jitter}
                        next_stats = monotonic() + 1
            except Exception:
                pass
            finally:
                source.close()

        @pc.on("track")
        def on_track(track):
            tasks.add(asyncio.create_task(receive(track)))

        async def cleanup():
            try:
                await asyncio.to_thread(source.closed.wait)
            finally:
                for task in tasks:
                    task.cancel()
                try:
                    await pc.close()
                finally:
                    pairing.release(source)

        try:
            await asyncio.wait_for(pc.setRemoteDescription(RTCSessionDescription(sdp, "offer")), 5)
            await asyncio.wait_for(pc.setLocalDescription(await pc.createAnswer()), 5)
            session.start(source, **context)
        except Exception:
            source.close()
            await cleanup()
            raise HTTPException(409, "Connessione video non disponibile") from None
        asyncio.create_task(cleanup())
        answer = [line for line in pc.localDescription.sdp.splitlines()
                  if not line.startswith("a=candidate:") or ip_address(line.split()[4]) in subnet]
        return {"sdp": "\r\n".join(answer) + "\r\n", "type": "answer"}

    return app


MOBILE_HTML = """<!doctype html><html lang="it"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Camera GymVision</title>
<h1>Camera GymVision</h1><button id="start">Collega la camera</button>
<button id="stop">Disconnetti</button><p id="status" role="status"></p>
<video id="preview" muted playsinline autoplay width="320"></video><script src="/phone.js"></script></html>"""

MOBILE_JS = """
let stream, pc;
const start = document.getElementById("start");
const status = document.getElementById("status");
const preview = document.getElementById("preview");
let token = location.hash.slice(1);
history.replaceState(null, "", location.pathname);
function stop(message) {
    pc?.close();
    stream?.getTracks().forEach(track => track.stop());
    preview.srcObject = null;
    status.textContent = message;
}
document.getElementById("stop").onclick = () => stop("Camera disconnessa");
window.addEventListener("pagehide", () => stop(""));
start.onclick = async () => {
    start.disabled = true;
    try {
        if (!token || !navigator.mediaDevices?.getUserMedia || !window.RTCPeerConnection) {
            throw new Error();
        }
        stream = await navigator.mediaDevices.getUserMedia({
            video: {facingMode: {ideal: "environment"}, width: {ideal: 1280},
                    height: {ideal: 720}, frameRate: {ideal: 30}}, audio: false
        });
        preview.srcObject = stream;
        const track = stream.getVideoTracks()[0];
        track.onended = () => stop("Camera scollegata");
        pc = new RTCPeerConnection({iceServers: []});
        pc.addTransceiver(track, {direction: "sendonly"});
        await pc.setLocalDescription(await pc.createOffer());
        const response = await fetch("/offer", {method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({token, sdp: pc.localDescription.sdp})});
        token = "";
        if (!response.ok) throw new Error();
        await pc.setRemoteDescription(await response.json());
        const mode = track.getSettings();
        status.textContent = `Camera attiva · ${mode.width ?? "?"} × ${mode.height ?? "?"} · ${mode.frameRate ?? "?"} FPS`;
        pc.onconnectionstatechange = () => {
            if (["failed", "disconnected", "closed"].includes(pc.connectionState)) {
                stop("Connessione terminata. Genera un nuovo QR sul PC.");
            }
        };
    } catch {
        stop("Camera non disponibile. Verifica HTTPS e permessi, poi genera un nuovo QR.");
    }
};
"""
