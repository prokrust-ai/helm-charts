"""Reuse a verified immutable chart digest on publication and signing retries."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def resolve(tag):
    result = subprocess.run(["oras", "resolve", tag], capture_output=True, text=True)
    if result.returncode:
        # ORAS 1.3.6 distinguishes absent manifests from denied or failed reads.
        if result.stderr.strip() == f"Error response from registry: failed to resolve digest: {tag}: not found":
            return None
        result.check_returncode()
    value = result.stdout.strip()
    require(re.fullmatch("sha256:[0-9a-f]{64}", value), "Invalid chart digest")
    return value


def contents(raw, name):
    """Ignore packaging timestamps, never extract registry content to disk."""
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for item in archive:
            require(item.isreg() and item.sparse is None and item.size <= len(raw)
                    and item.name.startswith(name + "/") and item.name not in files
                    and not {"", ".", ".."}.intersection(item.name.split("/")), "Invalid chart entry")
            files[item.name] = digest(archive.extractfile(item).read())
    require(name + "/Chart.yaml" in files, "Missing chart metadata")
    return files


def verify(repository, pin, name, version, package):
    raw = subprocess.check_output(["oras", "manifest", "fetch", repository + "@" + pin])
    require(digest(raw) == pin, "Registry returned a different manifest")
    manifest = json.loads(raw)
    require(manifest["schemaVersion"] == 2 and
            manifest.get("mediaType", "application/vnd.oci.image.manifest.v1+json")
            == "application/vnd.oci.image.manifest.v1+json", "Invalid OCI chart manifest")

    def blob(descriptor, media):
        sha = descriptor["digest"]
        require(descriptor["mediaType"] == media and re.fullmatch("sha256:[0-9a-f]{64}", sha),
                "Invalid chart descriptor")
        data = subprocess.check_output(["oras", "blob", "fetch", "-o", "-", repository + "@" + sha])
        require(len(data) == descriptor["size"] and digest(data) == sha, "Registry returned a different blob")
        return data

    source = "https://github.com/prokrust-ai/helm-charts/tree/main/charts/" + name
    annotations = manifest["annotations"]
    config = json.loads(blob(manifest["config"], "application/vnd.cncf.helm.config.v1+json"))
    require(config["name"] == name and config["version"] == version and config["home"] == source
            and config["sources"] == [source] and annotations["org.opencontainers.image.title"] == name
            and annotations["org.opencontainers.image.version"] == version
            and annotations["org.opencontainers.image.source"] == source, "Chart identity mismatch")
    layer, = manifest["layers"]
    data = blob(layer, "application/vnd.cncf.helm.chart.content.v1.tar+gzip")
    expected = gzip.decompress(package.read_bytes())
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        stored = stream.read(len(expected) + 1)
    require(len(stored) == len(expected) and contents(stored, name) == contents(expected, name),
            "Published chart conflicts with this export")


def publish(package, repository, name, version):
    path = "prerelease/charts" if "-rc." in version else "charts"
    require(re.fullmatch("[a-z][a-z0-9-]*", name) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(-rc\.[1-9][0-9]*)?", version)
            and repository == f"ar.prokrust.io/{path}/{name}" and package.name == f"{name}-{version}.tgz",
            "Package does not match the selected release channel")
    tag = f"{repository}:{version}"
    pin = resolve(tag)
    if pin is None:
        subprocess.run(["helm", "push", package, "oci://" + repository.rsplit("/", 1)[0]],
                       check=True, stdout=subprocess.DEVNULL)
        pin = resolve(tag)
        require(pin, "Missing chart after publication")
    verify(repository, pin, name, version, package)
    require(resolve(tag) == pin, "Chart tag moved before signing")
    return pin


if __name__ == "__main__":
    print(publish(Path(sys.argv[1]), sys.argv[2], os.environ["CHART"], os.environ["EXPECTED_VERSION"]))
