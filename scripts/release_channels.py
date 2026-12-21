"""Route changed Helm charts before any publishing credentials are available."""
import json
import os
import re
import subprocess


def destination(name, metadata):
    # Read Helm's normalized output. Dependencies are indented, unlike the
    # top-level name and version. Reject unrecognized or ambiguous identities.
    if re.findall(r"^name: (.+)$", metadata, re.M) != [name]:
        raise ValueError("Chart name does not match its directory")
    version, = re.findall(r"^version: (.+)$", metadata, re.M)
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}(?:-rc\.[1-9][0-9]*)?", version):
        raise ValueError("Expected a stable release or numbered release candidate")
    candidate = "-rc." in version
    if not candidate and ("oci://ar.prokrust.io/prerelease/" in metadata or
                          re.search(r"^  version: .*?-rc\.", metadata, re.M)):
        raise ValueError("Stable charts require stable dependencies")
    return {"chart": name, "version": version,
            "environment": "harbor-prerelease" if candidate else "harbor",
            "path": "prerelease/charts" if candidate else "charts"}


def plan(changes):
    targets = []
    for name in changes:
        if not re.fullmatch(r"[a-z][a-z0-9-]*", name):
            raise ValueError("Invalid chart directory")
        metadata = subprocess.check_output(["helm", "show", "chart", "charts/" + name], text=True)
        targets.append(destination(name, metadata))
    return targets


if __name__ == "__main__":
    print("charts=" + json.dumps(plan(json.loads(os.environ["CHANGES"]))))
