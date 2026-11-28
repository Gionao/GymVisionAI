"""Integration tests using generated MP4/MOV files only."""
from contextlib import closing
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import av
import numpy as np
import psutil

from video_processing.contracts import VideoCancelled, VideoError, VideoLimitError, VideoLimits
from video_processing.probe import VideoProbe
from video_processing.reader import VideoReader
from video_processing.writer import VideoWriter


FFMPEG = os.environ.get("GYMVISION_FFMPEG", "ffmpeg")
FFPROBE = os.environ.get("GYMVISION_FFPROBE", "ffprobe")


def command(*args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout


class VideoPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.probe = VideoProbe(ffprobe=FFPROBE)
        cls.landscape = cls.root / "landscape.mp4"
        cls.portrait = cls.root / "portrait.mov"
        cls.rotated = cls.root / "rotated.mov"
        cls.vfr = cls.root / "variable.mov"
        cls.long = cls.root / "long.mp4"
        cls.generate(cls.landscape, "96x64", 8)
        cls.generate(cls.portrait, "64x96", 8)
        cls.generate_vfr()
        cls.generate(cls.long, "320x240", 240)
        command(FFMPEG, "-v", "error", "-nostdin", "-display_rotation", "90",
                "-i", str(cls.landscape), "-c", "copy", str(cls.rotated))

    @staticmethod
    def generate(path, size, count):
        command(FFMPEG, "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                f"testsrc2=size={size}:rate=10", "-frames:v", str(count),
                "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p",
                str(path))

    @classmethod
    def generate_vfr(cls):
        # Set every packet's duration explicitly to avoid muxer-derived terminal edit lists.
        base = Fraction(1, 1000)
        pts = (1000, 1100, 1200, 1500, 1600, 1700, 1800, 1900)
        with av.open(str(cls.landscape)) as source, av.open(
                str(cls.vfr), "w", options={"video_track_timescale": "1000"}) as output:
            stream = output.add_stream("libx264", rate=10)
            stream.width, stream.height, stream.pix_fmt = 96, 64, "yuv420p"
            stream.time_base = stream.codec_context.time_base = base
            stream.codec_context.max_b_frames = 0
            stream.options = {"tune": "zerolatency"}
            for frame, start, end in zip(source.decode(video=0), pts, (*pts[1:], 2000), strict=True):
                frame.pts, frame.time_base = start, base
                packet, = stream.encode(frame)
                packet.duration = end - start
                output.mux(packet)
            if stream.encode(None):
                raise AssertionError("Synthetic fixture encoder unexpectedly delayed frames")

    def read(self, path, **options):
        return VideoReader(path, probe=self.probe, **options)

    def ffprobe_pts(self, path):
        info = json.loads(command(
            FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_frames", "-show_streams",
            "-show_entries", "stream=time_base:frame=pts", "-of", "json", str(path)))
        base = Fraction(info["streams"][0]["time_base"])
        return [int(frame["pts"]) * base for frame in info["frames"]]

    def test_landscape_portrait_and_checksum(self):
        for path, expected in ((self.landscape, (96, 64)), (self.portrait, (64, 96))):
            with self.subTest(path=path.name):
                reader = self.read(path, source_id="synthetic")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(reader.metadata.sha256, digest)
                frames = list(reader.frames())
                self.assertEqual([frame.index for frame in frames], list(range(8)))
                self.assertEqual((frames[0].width, frames[0].height), expected)
                self.assertEqual(len(frames[0].image), expected[0] * expected[1] * 3)
                self.assertEqual(frames[0].source_id, "synthetic")
                self.assertEqual(frames[0].video_id, digest)
                self.assertEqual(reader.summary.cadence, "uniform")

    def test_rotation_applied_once_and_proxy_scaled(self):
        baseline = list(self.read(self.landscape).frames())[0]
        reader = self.read(self.rotated)
        rotated = list(reader.frames())[0]
        self.assertEqual(reader.metadata.rotation_ccw, 90)
        self.assertEqual((rotated.width, rotated.height), (64, 96))
        original = np.frombuffer(baseline.image, np.uint8).reshape(64, 96, 3)
        self.assertEqual(rotated.image, np.rot90(original).tobytes())
        destination = self.root / "rotated-proxy.mp4"
        mapping = VideoWriter().write_proxy(reader, destination, max_edge=48)
        self.assertEqual((mapping.rotation_ccw, mapping.scale_x, mapping.scale_y),
                         (90, Fraction(1, 2), Fraction(1, 2)))
        proxy = self.read(destination)
        self.assertEqual((proxy.metadata.width, proxy.metadata.height, proxy.metadata.rotation_ccw),
                         (32, 48, 0))

    def test_nonzero_vfr_presentation_timestamps_and_proxy(self):
        reader = self.read(self.vfr)
        progress = []
        frames = list(reader.frames(progress=progress.append))
        pts = [frame.pts * frame.time_base for frame in frames]
        self.assertEqual(pts, self.ffprobe_pts(self.vfr))
        self.assertEqual(pts[0], 1)
        self.assertEqual(pts[3] - pts[2], Fraction(3, 10))
        self.assertEqual([frame.timestamp_us for frame in frames],
                         [int(value * 1_000_000) for value in pts])
        self.assertEqual(progress[-1].frames, 8)
        self.assertEqual(progress[-1].elapsed_us, 900_000)
        self.assertEqual(reader.summary.cadence, "variable")
        self.assertIn("capture_or_slow_motion_edit_timeline_not_reconstructed",
                      reader.summary.warnings)
        destination = self.root / "vfr-proxy.mp4"
        mapping = VideoWriter().write_proxy(reader, destination)
        self.assertEqual(mapping.source_origin, pts[0])
        self.assertEqual(mapping.frame_count, len(frames))
        self.assertEqual(self.ffprobe_pts(destination), [value - pts[0] for value in pts])
        self.assertEqual(self.read(destination).metadata.duration_us, 1_000_000)
        self.assertEqual(reader.metadata.sha256, hashlib.sha256(self.vfr.read_bytes()).hexdigest())

    def test_limits_and_corruption(self):
        for limits in (VideoLimits(max_bytes=10), VideoLimits(max_width=50),
                       VideoLimits(max_height=50), VideoLimits(max_pixels=100),
                       VideoLimits(max_duration_us=10_000)):
            with self.subTest(limits=limits), self.assertRaises(VideoLimitError):
                VideoProbe(limits=limits, ffprobe=FFPROBE).probe(self.landscape)
        bad = self.root / "corrupt.mp4"
        contents = self.landscape.read_bytes()
        bad.write_bytes(contents[:len(contents) // 2])
        with self.assertRaises(VideoError):
            self.read(bad)
        bad.write_bytes(b"not an MP4")
        with self.assertRaises(VideoError):
            self.read(bad)
        broken = self.root / "broken-payload.mp4"
        packet = json.loads(command(FFPROBE, "-v", "error", "-show_packets", "-show_entries",
                                    "packet=pos,size", "-of", "json", str(self.landscape)))["packets"][0]
        start, length = int(packet["pos"]), int(packet["size"])
        broken.write_bytes(contents[:start] + b"\xff" * length + contents[start + length:])
        with self.assertRaises(VideoError):
            list(self.read(broken).frames())

    def test_cancellation_cleanup_and_existing_destination(self):
        reader = self.read(self.landscape)
        destination = self.root / "cancel.mp4"
        stop = False

        def progress(update):
            nonlocal stop
            stop = update.frames == 3

        with self.assertRaises(VideoCancelled):
            VideoWriter().write_proxy(reader, destination, cancel=lambda: stop, progress=progress)
        self.assertFalse(destination.exists())
        self.assertEqual(list(self.root.glob(".gymvision-proxy-*")), [])
        self.assertIsNone(reader.summary)
        self.assertEqual(len(list(reader.frames())), 8)
        destination.write_bytes(b"existing")
        with self.assertRaisesRegex(VideoError, "destination already exists"):
            VideoWriter().write_proxy(reader, destination)
        self.assertEqual(destination.read_bytes(), b"existing")
        with self.assertRaises(VideoCancelled):
            self.probe.probe(self.landscape, cancel=lambda: True)

    def test_modified_input_rejected(self):
        path = self.root / "modified.mp4"
        shutil.copyfile(self.landscape, path)
        reader = self.read(path)
        with path.open("ab") as handle:
            handle.write(b"x")
        with self.assertRaisesRegex(VideoError, "Source changed"):
            list(reader.frames())

    def test_incremental_memory_and_early_close(self):
        reader = self.read(self.long)
        process = psutil.Process()
        with closing(reader.frames()) as frames:
            for _ in range(10):
                next(frames)
            baseline = process.memory_info().rss
            maximum = baseline
            count = 10
            for frame in frames:
                self.assertEqual(len(frame.image), 320 * 240 * 3)
                count += 1
                maximum = max(maximum, process.memory_info().rss)
        growth = maximum - baseline
        print(f"RSS after warmup={baseline} bytes, peak={maximum}, growth={growth}, frames={count}")
        self.assertEqual(count, 240)
        self.assertLess(growth, 40 * 1024**2)
        with closing(reader.frames()) as frames:
            next(frames)
        self.assertIsNone(reader.summary)
        self.assertEqual(len(list(self.read(self.landscape).frames())), 8)

    @unittest.skipUnless("hevc" in av.codecs_available, "PyAV HEVC decoder unavailable")
    def test_hevc_mov(self):
        path = self.root / "hevc.mov"
        encoders = command(FFMPEG, "-hide_banner", "-encoders")
        if "libx265" not in encoders:
            self.skipTest("FFmpeg libx265 encoder unavailable")
        command(FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=96x64:rate=10",
                "-frames:v", "4", "-c:v", "libx265", "-x265-params", "pools=1:frame-threads=1",
                "-tag:v", "hvc1", str(path))
        reader = self.read(path)
        self.assertEqual(reader.metadata.codec, "hevc")
        self.assertEqual(len(list(reader.frames())), 4)


if __name__ == "__main__":
    unittest.main()
