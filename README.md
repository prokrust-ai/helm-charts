# Prokrust Helm charts

Install published charts from `oci://ar.prokrust.io/charts`. Each connector repository publishes its own controller and CRD charts.

Release candidates use `oci://ar.prokrust.io/prerelease/charts`. The publisher
reads each chart version with Helm before choosing its GitHub environment.
Stable charts use `harbor`. Numbered release candidates use `harbor-prerelease`.
Each environment supplies its own `HARBOR_USERNAME` and `HARBOR_PASSWORD`.
Keep both secrets environment-scoped. Never give the candidate publisher
write access to stable charts. Stable charts require stable dependencies.

To recover an interrupted publication, rerun the original GitHub workflow.
The job pushes only when the tag is absent. For an existing tag, it checks
the chart identity and every packaged file against the export, then verifies
or completes the signature on that same digest. A conflicting tag stops the
job without replacing its contents.

To render a parent chart from a checkout, fetch the dependencies pinned in its `Chart.lock`. For example, run

```sh
cd charts/prokrust-system
helm dependency build --skip-refresh .
sha256sum --check dependencies.sha256
helm template prokrust . --kube-version 1.35.0
```

Use the same steps for `prokrust-crds`. Set `features.connectors.<provider>=true` in each chart to enable the corresponding CRD and controller. Keep controllers disabled in System if you install them separately.

The release workflow checks each downloaded archive against the publisher's checksums before packaging. The published parent contains the dependencies. Leave the downloaded files out of Git.
