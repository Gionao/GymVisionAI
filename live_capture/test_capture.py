"""Exercise capture with generated media and a synthetic WebRTC peer."""
import asyncio
import json
from pathlib import Path
from time import monotonic, sleep

import av
import httpx
import pytest
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from fastapi.testclient import TestClient

from .inference import LivePose
from .mobile import mobile_app, Pairing, PhoneSource
from .network import HttpSource
from .operator import operator_app
from .recording import Recording
from .session import Session
from .sources import FileSource, SyntheticSource


def wait_for(predicate, timeout=8):
    deadline = monotonic() + timeout
    while not predicate():
        if monotonic() >= deadline:
            raise AssertionError("Capture condition timed out")
        sleep(0.01)


def test_recording_and_overload(tmp_path):
    session = Session()
    session.start(SyntheticSource(fps=100))
    try:
        wait_for(lambda: session.count > 0)
        with pytest.raises(RuntimeError):
            session.start(SyntheticSource())
        recording = Recording(tmp_path / "capture")
        session.add_consumer("record", recording, recording.finish, capacity=8)
        session.add_consumer("pose", lambda frame: sleep(0.09), capacity=1, adaptive=True)
        wait_for(lambda: session.count >= 45)
    finally:
        session.close()
        session.join()
    status = session.status()
    assert status["consumers"]["pose"]["skipped"] > 0
    assert status["consumers"]["pose"]["latency_ns"] > 0
    assert status["consumers"]["record"]["completed"] > status["consumers"]["pose"]["completed"]
    timeline = [json.loads(line) for line in (recording.destination / "timeline.jsonl").read_text().splitlines()]
    assert all(a["monotonic_ns"] < b["monotonic_ns"] for a, b in zip(timeline, timeline[1:]))
    with av.open(str(recording.destination / "original.mp4")) as video:
        assert [frame.pts for frame in video.decode(video=0)] == [row["pts_us"] for row in timeline]
    session.start(FileSource(recording.destination / "original.mp4"))
    session.join()
    assert session.status()["state"] == "disconnected"
    assert session.count == len(timeline)


def test_timeout_and_release():
    source = PhoneSource()
    source.read_timeout = 0.03
    session = Session()
    session.start(source)
    session.join()
    assert session.status()["timeouts"] == 1
    assert session.status()["state"] == "timeout"
    assert not source.active


def test_reconnect():
    class Recovering(SyntheticSource):
        reconnectable = True
        opens = 0

        def open(self):
            super().open()
            self.opens += 1

        def read(self, timeout):
            if self.opens == 1:
                raise TimeoutError
            return super().read(timeout)

    source = Recovering()
    session = Session()
    session.start(source)
    try:
        wait_for(lambda: session.count > 2)
        assert session.status()["reconnects"] == 1
    finally:
        session.close()
        session.join()


def test_allowlist():
    for url in ("http://localhost/video", "http://127.0.0.1:8080/",
                "http://10.0.0.12:8081/", "http://user:secret@10.0.0.12:8080/",
                "file:///something", "rtsp://10.0.0.12:8080/video"):
        with pytest.raises(ValueError):
            HttpSource(url, {("10.0.0.12", 8080)})
    assert HttpSource("http://10.0.0.12:8080/video", {("10.0.0.12", 8080)}).port == 8080


def test_pairing_expiry_and_revocation():
    pairing = Pairing()
    source = PhoneSource()
    expired = pairing.issue()
    pairing.expires = monotonic() - 1
    assert pairing.consume(expired, source) is None
    token = pairing.issue()
    assert pairing.consume(token, source) == {}
    assert pairing.consume(token, source) is None
    pairing.revoke()
    assert not source.active


def test_progressive_pose(tmp_path):
    model = Path(".runtime/pose-models/pose_landmarker_lite.task")
    if not model.is_file():
        pytest.skip("Local Pose Lite model is required")
    path = tmp_path / "pose.jsonl"
    session = Session()
    session.start(SyntheticSource())
    try:
        wait_for(lambda: session.count > 0)
        pose = LivePose(model, (0, 0, 1, 1), path)
        session.add_consumer("pose", pose, pose.finish, capacity=1, adaptive=True)
        wait_for(lambda: session.consumers["pose"].completed >= 2
                 or session.consumers["pose"].state == "failed")
        assert session.consumers["pose"].state == "active"
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(rows) >= 2
        assert rows[0]["model_id"] == "mediapipe-pose-lite"
        assert rows[0]["frame_index"] < rows[1]["frame_index"]
    finally:
        session.close()
        session.join()


def test_operator_loopback(tmp_path):
    session = Session()
    app = operator_app(session, Pairing(), 8016, tmp_path, None)
    with TestClient(app, base_url="http://127.0.0.1:8016", client=("127.0.0.1", 50100)) as client:
        assert client.post("/source", json={"source": "synthetic"},
                           headers={"Origin": "https://foreign.invalid"}).status_code == 403
        assert client.post("/source", json={"source": "synthetic"}).status_code == 200
        try:
            wait_for(lambda: session.count > 0)
            assert client.get("/preview").headers["content-type"] == "image/jpeg"
            assert client.post("/record").status_code == 200
            wait_for(lambda: session.consumers["record"].completed >= 3)
        finally:
            client.post("/stop")
            session.join()
    assert len(list(tmp_path.glob("*/original.mp4"))) == 1


def test_mobile_webrtc_video():
    async def exchange():
        import socket
        from ipaddress import ip_network

        addresses = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
        ip = next((item[4][0] for item in addresses if not item[4][0].startswith("127.")), None)
        if not ip:
            pytest.skip("WebRTC needs a non-loopback interface")
        subnet = ip_network(f"{ip}/32")
        origin = "https://gymvision.test"
        session, pairing = Session(), Pairing()
        app = mobile_app(session, pairing, origin, str(subnet))
        peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        peer.addTransceiver(VideoStreamTrack(), direction="sendonly")
        token = pairing.issue()
        try:
            await peer.setLocalDescription(await peer.createOffer())
            transport = httpx.ASGITransport(app=app, client=(ip, 50000))
            async with httpx.AsyncClient(base_url=origin, transport=transport) as client:
                offer = {"token": token, "sdp": peer.localDescription.sdp}
                assert (await client.post("/offer", json=offer)).status_code == 403
                response = await client.post("/offer", json=offer, headers={"Origin": origin})
                assert response.status_code == 200, response.text
                await peer.setRemoteDescription(RTCSessionDescription(**response.json()))
                await asyncio.to_thread(wait_for, lambda: session.count > 2, 10)
                assert (await client.post("/offer", json=offer, headers={"Origin": origin})).status_code == 403
        finally:
            pairing.revoke()
            await peer.close()
            session.close()
            await asyncio.to_thread(session.join)
            await asyncio.to_thread(wait_for, lambda: pairing.active is None)

    asyncio.run(exchange())



def test_recorder_overflow_is_explicit():
    session = Session()
    session.start(SyntheticSource(fps=120))
    finishes = []
    try:
        wait_for(lambda: session.count > 0)
        session.add_consumer("record", lambda frame: sleep(0.08), finishes.append, capacity=1)
        wait_for(lambda: bool(finishes))
        assert finishes == ["overflow"]
        assert session.status()["consumers"]["record"]["skipped"] == 1
        assert session.state == "active"
    finally:
        session.close()
        session.join()


def test_local_rtmp_ingest():
    import shutil
    import socket
    import subprocess

    from .network import RtmpSource

    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("FFmpeg executable is required")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    session = Session()
    session.start(RtmpSource(port))
    try:
        deadline = monotonic() + 7
        while session.count == 0 and monotonic() < deadline:
            try:
                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", port))
            except OSError:
                break
            sleep(0.05)
        with subprocess.Popen(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-re", "-f", "lavfi",
             "-i", "color=c=blue:s=160x120:r=20", "-t", "3", "-c:v", "libx264",
             "-tune", "zerolatency", "-f", "flv", f"rtmp://127.0.0.1:{port}/live/capture"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        ) as publisher:
            try:
                wait_for(lambda: session.count > 2 or session.state in {"failed", "disconnected", "timeout"}, 8)
                assert session.count > 2, str(session.status())
            finally:
                if publisher.poll() is None:
                    publisher.terminate()
    finally:
        session.close()
        session.join()


def test_http_redirect_is_not_followed(monkeypatch):
    from . import network

    attempted = []

    class Redirect:
        status = 302

        def close(self):
            pass

    class Connection:
        def __init__(self, host, port, timeout):
            attempted.append((host, port))

        def request(self, method, path, headers):
            assert (method, path) == ("GET", "/camera")

        def getresponse(self):
            return Redirect()

        def close(self):
            pass

    monkeypatch.setattr(network, "HTTPConnection", Connection)
    source = network.HttpInput("http://10.0.0.12:8080/camera", {("10.0.0.12", 8080)})
    try:
        with pytest.raises(EOFError):
            source.open()
    finally:
        source.close()
    assert attempted == [("10.0.0.12", 8080)]


def test_http_mpegts_decodes_video_from_pinned_endpoint(monkeypatch):
    from io import BytesIO

    from . import network

    fixture = BytesIO()
    with av.open(fixture, "w", format="mpegts") as output:
        stream = output.add_stream("libx264", rate=25)
        stream.width, stream.height, stream.pix_fmt = 160, 120, "yuv420p"
        stream.options = {"tune": "zerolatency"}
        for index in range(8):
            frame = av.VideoFrame(160, 120, "yuv420p")
            for plane, value in zip(frame.planes, (index + 100, 128, 128)):
                plane.update(bytes([value]) * plane.buffer_size)
            for packet in stream.encode(frame):
                output.mux(packet)
        for packet in stream.encode():
            output.mux(packet)

    class Response(BytesIO):
        status = 200

        def seekable(self):
            return False

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("10.0.0.12", 8080)

        def request(self, method, path, headers):
            assert (method, path) == ("GET", "/camera")
            assert headers["Accept"] == "video/mp2t"

        def getresponse(self):
            return Response(fixture.getvalue())

        def close(self):
            pass

    monkeypatch.setattr(network, "HTTPConnection", Connection)
    source = network.HttpInput("http://10.0.0.12:8080/camera", {("10.0.0.12", 8080)})
    try:
        source.open()
        frames = [source.read(1) for _ in range(8)]
        assert all((frame.width, frame.height, len(frame.rgb)) == (160, 120, 57600) for frame in frames)
        with pytest.raises(EOFError):
            source.read(1)
    finally:
        source.close()
