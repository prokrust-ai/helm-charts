# Prokrust Helm charts

Install published charts from `oci://ar.prokrust.io/charts`. Each connector repository publishes its own controller and CRD charts.

To render a parent chart from a checkout, fetch the dependencies pinned in its `Chart.lock`. For example, run

```sh
cd charts/prokrust-system
helm dependency build --skip-refresh .
sha256sum --check dependencies.sha256
helm template prokrust . --kube-version 1.35.0
```

Use the same steps for `prokrust-crds`. Set `features.connectors.<provider>=true` in each chart to enable the corresponding CRD and controller. Keep controllers disabled in System if you install them separately.

The release workflow checks each downloaded archive against the publisher's checksums before packaging. The published parent contains the dependencies. Leave the downloaded files out of Git.
