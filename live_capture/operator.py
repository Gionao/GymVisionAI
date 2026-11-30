"""Loopback operator API and controls for the capture process."""
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from time import monotonic
from uuid import UUID, uuid4

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import insert, select, update
from sqlalchemy.exc import SQLAlchemyError

from apps.api.gymvision_api.database import BackendSettings
from apps.api.gymvision_api.repository import latest_consent, scoped
from apps.api.gymvision_api.routes import store_video
from apps.api.gymvision_api.schema_v1 import LOCAL_ORG, cameras, capture_sessions

from .devices import CameraSource, enumerate_cameras
from .mobile import Pairing
from .network import HttpSource, RtmpSource
from .sources import FileSource, SyntheticSource


class Selection(BaseModel):
    source: str
    index: int = Field(default=0, ge=0, le=31)
    width: int = Field(default=0, ge=0, le=3840)
    height: int = Field(default=0, ge=0, le=2160)
    fps: int = Field(default=0, ge=0, le=120)
    camera_id: UUID | None = None
    athlete_id: UUID | None = None


class InferenceOptions(BaseModel):
    roi: tuple[float, float, float, float] = (0, 0, 1, 1)


def consent_context(selection, kinds):
    if not selection.camera_id or not selection.athlete_id:
        raise HTTPException(422, "Servono gli identificativi di camera e atleta")
    settings = BackendSettings.load()
    engine = settings.engine
    with engine.connect() as connection:
        camera = connection.execute(select(cameras.c.kind).where(
            scoped(cameras, selection.camera_id), cameras.c.enabled.is_(True))).scalar()
        if camera not in kinds or not latest_consent(connection, selection.athlete_id):
            raise HTTPException(409, "Camera o consenso non disponibili")

    checked_at = 0
    permitted = False

    def authorized():
        nonlocal checked_at, permitted
        now = monotonic()
        if now - checked_at >= 0.5:
            with engine.connect() as connection:
                permitted = latest_consent(connection, selection.athlete_id)
            checked_at = now
        return permitted

    def begin():
        capture_id = uuid4()
        with engine.begin() as connection:
            connection.execute(insert(capture_sessions).values(
                id=capture_id, organization_id=LOCAL_ORG, camera_id=selection.camera_id,
                athlete_id=selection.athlete_id))
        return capture_id

    def end(capture_id):
        with engine.begin() as connection:
            connection.execute(update(capture_sessions).where(scoped(capture_sessions, capture_id))
                               .values(ended_at=datetime.now(timezone.utc)))

    def publish(path, capture_id):
        return store_video(settings, selection.athlete_id, path, ".mp4", capture_session_id=capture_id)[0]["id"]

    return {"camera_id": str(selection.camera_id), "authorized": authorized, "begin": begin,
            "end": end, "publish": publish}


def operator_app(session, pairing: Pairing, port, output, model, phone_origin=None,
                 fixture=None, endpoints=None, rtmp_port=None, dashboard_origin=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    output = Path(output)
    expected_host = f"127.0.0.1:{port}"
    endpoints = endpoints or {}

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        if (not request.client or request.client.host != "127.0.0.1"
                or request.headers.get("host") != expected_host
                or request.headers.get("origin") not in (None, f"http://{expected_host}", dashboard_origin)
                or request.headers.get("sec-fetch-site") == "cross-site"):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(SQLAlchemyError)
    def database_error(request, error):
        return Response("Database GymVision non disponibile", status_code=503)

    @app.exception_handler(RuntimeError)
    @app.exception_handler(ValueError)
    def capture_error(request, error):
        return Response("Operazione di cattura non disponibile", status_code=409)

    @app.get("/", response_class=HTMLResponse)
    def page():
        return OPERATOR_HTML

    @app.get("/status")
    def status():
        return session.status()

    @app.get("/sources")
    def sources():
        available = ["windows", "synthetic", *endpoints]
        if fixture is not None:
            available.append("file")
        if rtmp_port is not None:
            available.append("rtmp")
        return {"sources": available, "mobile": phone_origin is not None}

    @app.get("/devices")
    def devices():
        with session.lock:
            if session.thread is not None and session.thread.is_alive():
                raise HTTPException(409, "Arresta la sorgente prima di cercare dispositivi")
            return enumerate_cameras()

    @app.post("/source")
    def start(selection: Selection):
        if selection.source == "synthetic":
            return {"source_id": session.start(SyntheticSource())}
        if selection.source == "file" and fixture is not None:
            return {"source_id": session.start(FileSource(fixture))}
        if selection.source == "windows":
            context = consent_context(selection, {"usb", "integrated", "virtual", "capture_card"})
            source = CameraSource(selection.index, (selection.width, selection.height, selection.fps))
        elif selection.source == "rtmp" and rtmp_port is not None:
            context = consent_context(selection, {"rtmp"})
            source = RtmpSource(rtmp_port)
        elif selection.source in endpoints:
            context = consent_context(selection, {"ip"})
            source = HttpSource(*endpoints[selection.source])
        else:
            raise HTTPException(404)
        return {"source_id": session.start(source, **context)}

    @app.post("/stop")
    def stop():
        pairing.revoke()
        session.close()
        return {"state": "stopping"}

    @app.post("/pair")
    def pair(selection: Selection):
        if phone_origin is None:
            raise HTTPException(409, "Ingresso WebRTC disattivato")
        context = consent_context(selection, {"iphone", "smartphone"})
        return {"url": f"{phone_origin}/#{pairing.issue(context)}", "expires_in_seconds": pairing.lifetime_seconds}

    @app.post("/revoke")
    def revoke():
        pairing.revoke()
        return {"state": "revoked"}

    @app.post("/qr")
    def render_qr(url: str = Body(embed=True, max_length=256)):
        import qrcode
        import qrcode.image.svg

        if phone_origin is None or not url.startswith(phone_origin + "/#"):
            raise HTTPException(422)
        image = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage)
        data = BytesIO()
        image.save(data)
        return Response(data.getvalue(), media_type="image/svg+xml")

    @app.get("/preview")
    def preview(raw: bool = False):
        from PIL import Image

        with session.lock:
            frame = session.latest
            if session.state != "active" or frame is None:
                return Response(status_code=204)
            consumer = session.consumers.get("pose")
            sample = consumer.latest if consumer and not consumer.stop.is_set() else None
            image = sample[1] if not raw and sample and sample[0].index == frame.index else frame.image
        data = BytesIO()
        Image.frombytes("RGB", (image.width, image.height), image.rgb).save(data, "JPEG", quality=74)
        return Response(data.getvalue(), media_type="image/jpeg")

    @app.get("/overlay")
    def overlay():
        from PIL import Image

        with session.lock:
            consumer = session.consumers.get("pose")
            sample = consumer.latest if consumer and not consumer.stop.is_set() else None
            if sample is None or session.state != "active":
                return Response(status_code=204)
            frame, image = sample
        data = BytesIO()
        Image.frombytes("RGB", (image.width, image.height), image.rgb).save(data, "JPEG", quality=78)
        return Response(data.getvalue(), media_type="image/jpeg", headers={"X-Frame-Index": str(frame.index)})

    @app.post("/record")
    def record():
        from .recording import Recording

        output.mkdir(parents=True, exist_ok=True)
        destination = output / str(uuid4())
        recording = Recording(destination)
        with session.lock:
            source_id, publish, capture_id = session.source_id, getattr(session, "publish", None), session.capture_id

        def finish(state):
            recording.finish(state)
            if publish and state in {"finished", "overflow"} and destination.exists():
                video_id = publish(destination / "original.mp4", capture_id)
                (destination / "video-id.txt").write_text(str(video_id), encoding="utf-8")

        try:
            session.add_consumer("record", recording, finish, source_id=source_id)
        except Exception:
            recording.finish("failed")
            raise
        return {"artifact": destination.name}

    @app.post("/infer")
    def infer(options: InferenceOptions):
        from .inference import LivePose

        output.mkdir(parents=True, exist_ok=True)
        artifact = output / f"{uuid4()}.jsonl"
        pose = LivePose(model, options.roi, artifact)
        session.add_consumer("pose", pose, pose.finish, capacity=1, adaptive=True)
        return {"artifact": artifact.name}

    @app.post("/consumers/{name}/stop")
    def stop_consumer(name: str):
        session.stop_consumer(name)
        return {"state": "stopping"}

    return app


OPERATOR_HTML = """<!doctype html><html lang="it"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Cattura GymVision</title>
<style>body{font:1rem system-ui;margin:2rem auto;max-width:68rem;padding:0 1rem}
button,input{font:inherit;margin:.25rem}section{margin:1rem 0}img{max-width:100%}
.preview{display:flex;flex-wrap:wrap;gap:1rem}pre{white-space:pre-wrap}</style>
<h1>Cattura live</h1>
<section><label>Sorgente <input id="source" list="sources" value="synthetic"></label>
<datalist id="sources"><option value="synthetic">Sintetica</option><option value="file">Fixture locale</option>
<option value="windows">Camera Windows</option><option value="rtmp">RTMP sperimentale</option></datalist>
<label>Indice camera <input id="index" type="number" min="0" max="31" value="0"></label>
<button id="devices">Cerca dispositivi</button>
<label>Larghezza <input id="width" type="number" min="0" value="0"></label>
<label>Altezza <input id="height" type="number" min="0" value="0"></label>
<label>FPS richiesti <input id="fps" type="number" min="0" value="0"></label>
<label>ID camera <input id="camera"></label><label>ID atleta <input id="athlete"></label>
<button id="open">Attiva</button><button id="close">Disattiva</button></section>
<section><button id="pair">Genera QR smartphone</button><button id="revoke">Revoca pairing</button>
<a id="link"></a><img id="qr" alt="QR di pairing" width="180" hidden></section>
<section><button id="record">Registra</button><button id="endRecord">Ferma registrazione</button>
<label>Regione soggetto (L, A, R, B) <input id="roi" value="0,0,1,1"></label>
<button id="infer">Avvia posa</button><button id="endInfer">Ferma posa</button></section>
<p id="notice" role="status"></p>
<div class="preview"><figure><figcaption>Anteprima</figcaption><img id="preview" width="400" alt=""></figure>
<figure><figcaption>Ultimo fotogramma analizzato</figcaption><img id="overlay" width="400" alt=""></figure></div>
<pre id="status"></pre>
<script>
const el = id => document.getElementById(id);
const selection = () => ({source: el("source").value, index: +el("index").value,
    width: +el("width").value, height: +el("height").value, fps: +el("fps").value,
    camera_id: el("camera").value || null, athlete_id: el("athlete").value || null});
async function call(path, value) {
    const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"},
                                  body: JSON.stringify(value || {})});
    if (!r.ok) throw Error("Operazione non disponibile (" + r.status + ")");
    return r.json();
}
function bind(id, action) {
    el(id).onclick = async () => {
        el(id).disabled = true;
        try {const result = await action(); el("notice").textContent = result ? JSON.stringify(result) : "";}
        catch (e) {el("notice").textContent = e.message;}
        finally {el(id).disabled = false;}
    };
}
function clearPair() {
    el("qr").hidden = true;
    if (el("qr").src.startsWith("blob:")) URL.revokeObjectURL(el("qr").src);
    el("link").removeAttribute("href"); el("link").textContent = "";
}
bind("open", () => call("/source", selection()));
bind("close", () => {clearPair(); return call("/stop");});
bind("devices", async () => {const r = await fetch("/devices"); if (!r.ok) throw Error("Ricerca non disponibile"); return r.json();});
bind("record", () => call("/record"));
bind("endRecord", () => call("/consumers/record/stop"));
bind("infer", () => call("/infer", {roi: el("roi").value.split(",").map(Number)}));
bind("endInfer", () => call("/consumers/pose/stop"));
bind("revoke", () => {clearPair(); return call("/revoke");});
bind("pair", async () => {
    clearPair();
    const {url} = await call("/pair", selection());
    const qr = await fetch("/qr", {method: "POST", headers: {"Content-Type": "application/json"},
                                  body: JSON.stringify({url})});
    if (!qr.ok) throw Error("QR non disponibile");
    el("qr").src = URL.createObjectURL(await qr.blob()); el("qr").hidden = false;
    el("link").href = url; el("link").textContent = "Apri il link di pairing";
});
async function refreshImage(id) {
    const response = await fetch("/" + id);
    if (el(id).src.startsWith("blob:")) URL.revokeObjectURL(el(id).src);
    if (response.status === 200) el(id).src = URL.createObjectURL(await response.blob());
    else el(id).removeAttribute("src");
}
async function refresh() {
    try {
        const r = await fetch("/status");
        const status = await r.json();
        el("status").textContent = JSON.stringify(status, null, 2);
        await Promise.all([refreshImage("preview"), refreshImage("overlay")]);
    } catch {}
    finally {setTimeout(refresh, 250);}
}
refresh();
</script></html>"""
