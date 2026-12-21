import gzip
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from scripts import publish_chart as publisher


NAME = "ballista"
SOURCE = "https://github.com/prokrust-ai/helm-charts/tree/main/charts/" + NAME


def package(timestamp, values=b"image: abc\n"):
    stream = io.BytesIO()
    with tarfile.open(mode="w", fileobj=stream) as archive:
        for filename, data in [("Chart.yaml", b"name: ballista\n"), ("values.yaml", values)]:
            item = tarfile.TarInfo(f"{NAME}/{filename}")
            item.size = len(data)
            item.mtime = timestamp
            archive.addfile(item, io.BytesIO(data))
    return gzip.compress(stream.getvalue(), mtime=timestamp)


class Publication(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def check(self, version="1.2.3", *, stored=True, values=b"image: abc\n",
              source=SOURCE, moved=False, corrupt=False):
        archive = self.root / f"{NAME}-{version}.tgz"
        archive.write_bytes(package(101))
        path = "prerelease/charts" if "-rc." in version else "charts"
        repository = f"ar.prokrust.io/{path}/{NAME}"
        blobs = {}

        def descriptor(media, data):
            key = publisher.digest(data)
            blobs[key] = data
            return {"mediaType": "application/vnd.cncf.helm." + media, "digest": key, "size": len(data)}

        metadata = dict(name=NAME, version=version, home=SOURCE, sources=[source])
        manifest = json.dumps({
            "schemaVersion": 2,
            "config": descriptor("config.v1+json", json.dumps(metadata).encode()),
            "layers": [descriptor("chart.content.v1.tar+gzip", package(202, values))],
            "annotations": {"org.opencontainers.image.title": NAME,
                            "org.opencontainers.image.version": version,
                            "org.opencontainers.image.source": SOURCE},
        }).encode()
        pin = publisher.digest(manifest)

        def read(command):
            if command[:3] == ["oras", "manifest", "fetch"]:
                self.assertEqual(command[3], repository + "@" + pin)
                return manifest
            self.assertEqual(command[:5], ["oras", "blob", "fetch", "-o", "-"])
            return blobs[command[-1].split("@")[1]] + (b"!" if corrupt else b"")

        results = ([] if stored else [None]) + [pin, "sha256:" + "0" * 64 if moved else pin]
        with (patch.object(publisher, "resolve", side_effect=results),
              patch.object(subprocess, "check_output", side_effect=read),
              patch.object(subprocess, "run") as push):
            try:
                self.assertEqual(publisher.publish(archive, repository, NAME, version), pin)
            finally:
                if stored:
                    push.assert_not_called()
                else:
                    push.assert_called_once_with(["helm", "push", archive, f"oci://ar.prokrust.io/{path}"],
                                                 check=True, stdout=subprocess.DEVNULL)

    def test_first_publication_and_retries_ignore_package_timestamps(self):
        for version in ["1.2.3", "1.3.0-rc.1"]:
            for stored in [False, True]:
                with self.subTest(version=version, stored=stored):
                    self.check(version, stored=stored)

    def test_conflict_never_replaces_existing_tag(self):
        for changes in [dict(source="untrusted"), dict(values=b"image: xyz\n"),
                        dict(moved=True), dict(corrupt=True)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.check(**changes)

    def test_only_explicit_not_found_permits_a_push(self):
        tag = "ar.prokrust.io/charts/ballista:1.2.3"
        missing = f"Error response from registry: failed to resolve digest: {tag}: not found"
        with patch.object(subprocess, "run") as command:
            command.return_value = subprocess.CompletedProcess([], 1, "", missing)
            self.assertIsNone(publisher.resolve(tag))
            for message in ["denied", "timed out", "not found", missing + " (proxy)"]:
                command.return_value = subprocess.CompletedProcess([], 1, "", message)
                with self.assertRaises(subprocess.CalledProcessError):
                    publisher.resolve(tag)
