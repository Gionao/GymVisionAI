"""Local probe and proxy commands for Windows development."""
import argparse
from dataclasses import asdict
import json
import logging
import os
from pathlib import Path

from .contracts import VideoError
from .probe import VideoProbe


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffprobe", default=os.environ.get("GYMVISION_FFPROBE", "ffprobe"))
    commands = parser.add_subparsers(dest="command", required=True)
    probe_cmd = commands.add_parser("probe", help="Inspect source metadata and checksum")
    probe_cmd.add_argument("source", type=Path)
    proxy_cmd = commands.add_parser("proxy", help="Create an H.264 MP4 proxy")
    proxy_cmd.add_argument("source", type=Path)
    proxy_cmd.add_argument("destination", type=Path)
    proxy_cmd.add_argument("--max-edge", type=int, default=1280)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    probe = VideoProbe(ffprobe=args.ffprobe)

    try:
        if args.command == "probe":
            result = asdict(probe.probe(args.source))
        else:
            from .reader import VideoReader
            from .writer import VideoWriter

            if args.max_edge < 2:
                parser.error("--max-edge must be at least 2")
            reader = VideoReader(args.source, probe=probe)
            mapping = VideoWriter().write_proxy(reader, args.destination, max_edge=args.max_edge)
            result = {"mapping": asdict(mapping), "source": asdict(reader.metadata),
                      "summary": asdict(reader.summary)}
    except VideoError as error:
        logging.error("%s", error)
        return 1
    except KeyboardInterrupt:
        logging.info("Video processing cancelled")
        return 130
    print(json.dumps(result, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
