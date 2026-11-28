"""Download registered MediaPipe Tasks weights and check their integrity."""
import argparse
from hashlib import sha256
from pathlib import Path
import tempfile
from urllib.request import urlopen

from .mediapipe_estimator import registry


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path(".runtime/pose-models"))
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    for entry in registry():
        if entry["status"] != "integrated" or entry["format"] != "blazepose-33":
            continue
        target = args.directory / entry["url"].rsplit("/", 1)[1]
        if target.exists() and sha256(target.read_bytes()).hexdigest() == entry["sha256"]:
            print(f"{target}: SHA-256 verified")
            continue
        with urlopen(entry["url"], timeout=30) as response:
            # The pinned Tasks bundles are smaller than 16 MiB.
            model = response.read(16 * 1024 * 1024 + 1)
        if sha256(model).hexdigest() != entry["sha256"]:
            raise ValueError(f"Model SHA-256 does not match registry: {entry['id']}")
        with tempfile.TemporaryDirectory(dir=args.directory) as staging:
            artifact = Path(staging) / target.name
            artifact.write_bytes(model)
            artifact.replace(target)
        print(f"{target}: SHA-256 verified")


if __name__ == "__main__":
    main()
