# prokrust-system

Install into a dedicated system namespace. This chart uses fixed resource names and a default-deny network policy.

Install the matching `prokrust-crds` release first. System includes the
installation controllers, Web API and six optional connector controllers.
Create workspaces with `prokrust-workspace`. The published chart bundles the
dependencies from `Chart.lock`. To render a source checkout, run
`helm dependency build --skip-refresh charts/prokrust-system` first.

Install cert-manager and Argo Workflows. Check the Kubernetes range in
[`Chart.yaml`](Chart.yaml). The range follows the bundled kubectl client's
[supported version skew](https://kubernetes.io/releases/version-skew-policy/#kubectl).
Provide registry pull credentials, licensing Secrets, and cluster-specific
network access through values. Controller requests and limits are configurable
under `controllers.applicationResources` and `controllers.ballistaClusterResources`.

## Choose node placement

The default `global.workloadPlacementProfile: standard` lets Kubernetes schedule
CPU workloads on AMD64 or ARM64 nodes. Use an Argo executor image that supports
every architecture available to workflow Pods.

If your installation uses a dedicated ARM pool, set
`global.workloadPlacementProfile: arm64` in the System and Workspace charts.
This selects ARM64 nodes and tolerates the `kubernetes.io/arch=arm64:NoSchedule`
taint. Keep this setting explicit when upgrading an installation that relies on
the taint toleration. CUDA workloads retain their GPU placement requirements.

## Release verification

Use the same core version for CRDs, System and every Workspace. Before installation,
verify the release manifest, bootstrap images and all three chart signatures in
your deployment pipeline. Verify the trust bundle against the independently
authenticated Prokrust distribution root. Supply the resulting
`releaseVerification.manifestDigest`, `trustDigest` and `trustRevision` in
System values. Both digests cover exact signed payload bytes, including the
final newline, and use the `sha256:` prefix. Keep the revision and both hashes
under the installation administrator’s control.

Mount the verified offline signatures using a dedicated Secret in the System
namespace. Default name is `prokrust-release-evidence`. Its `evidence.json` key
contains the signed trust bundle, manifest, Workspace runtime lock and image
proofs. Include proofs for the registered runtime images of each selected
connector, including retained versions. Install this Secret before enabling
the corresponding release. Limit write access to deployment administrators.

Both controllers verify evidence locally and reload projected file changes.
In the default `releaseVerification.mode=enforce`, missing, stale or invalid
proof blocks new work. Existing admission and cleanup services stay available.
For diagnosis, an installation administrator can select `audit` to log proof
failures without preventing work. Licensing, capacity and startup checks still
apply in both modes. Check `ProkrustPolicy/default` conditions and controller
logs after changing pins or provider registrations. Rotate trust by supplying
new independently verified revision and digest pins with the updated evidence.
Use a new Secret name when moving between releases to keep the evidence and
deployment pins together.

Operator checks both the policy and the images in newly submitted Argo
attempts, including retries reconstructed from a frozen plan. It checks
Ballista, probe and connector runtime Pods on the managed workload admission
route. With `workflowIntegrity.enabled=false`, preparation Pods must use the
current signed data-job image because their frozen plan lacks anchor admission.
Keep retained connector proofs available through finalization. The connector
controller verifies runtime identity again before releasing a scan.

The signed runtime lock covers Prokrust images. Third-party executors and
optional profiling tools retain their installer-supplied image pins.

## Install connectors with Helm

Choose one owner per provider in the installation namespace. System can
install the bundled controller or discover a separate Helm release. Installing
the same provider twice would create conflicting controllers and registry
ConfigMaps. Keep bundled controllers disabled for existing standalone releases.

### Bundled controllers

All six providers default to off. Enable each provider in the cluster's
`prokrust-crds` release first, then use the same `features.connectors` flags
in System. Configure the controller under its provider name. For example,
these System values enable S3 and grant its controller access to one workspace.

```yaml
features:
  connectors:
    s3: true
s3:
  workspaceRbacBindings: [analytics]
  imagePullSecrets:
    - name: harbor-reader
```

The available names are `synthetic`, `s3`, `gcs`, `bigquery`, `iceberg` and
`paimon`. Set each controller's API server endpoints, runtime identity and
network access for your cluster. System assigns distinct runtime ServiceAccount
names by default. Enroll workspaces and enable connector access in the
Workspace chart. System discovers enabled controllers automatically.
Disabling a flag removes its controller on upgrade. Drain accepted work first.

### Standalone controllers

For independent upgrades, set `connectors.discovery.enabled=true` and install
the selected provider charts in the System namespace. Set
`connectors.discovery.providers` to the trusted provider names, including any
bundled providers. The default list contains all six. For example, install
BigQuery with an installation-specific values file.

```sh
helm upgrade --install connector-bigquery oci://ar.prokrust.io/charts/connector-bigquery \
  --namespace prokrust-system --version 1.8.0 --values bigquery-values.yaml
```

With Kustomize, keep each standalone provider's version and values in its
own `helmCharts` entry. Operator and Web API read each provider's descriptor
and schemas from its `prokrust-connector-<provider>-registry` ConfigMap.

Restrict write access to the installation namespace. Discovery adds an
admission check for creates, updates and deletes of trusted registry ConfigMaps.
The Helm installer needs regular write permissions for the provider resources
and the `register` verb for that provider's ConfigMap. Cluster administrators
already have both. A namespace administrator can grant the additional
permission by binding the `prokrust-connector-registry-writer` Role to trusted
provider installers, or create a narrower Role restricted to one ConfigMap.
Verify any pre-existing trusted ConfigMaps before enabling discovery.

For an existing aggregate registry, keep `connectors.enabled`,
`connectors.registryConfigMap`, `connectors.registryItems` and the corresponding
Web API values. Remove aggregate registry settings before enabling discovery or bundled controllers.

## License activation during uninstall

A plain `helm uninstall` runs a pre-delete Job that releases this installation's
activation slot using its existing signing key. Installs, upgrades and rollbacks
leave the slot in place. Helm also runs uninstall when cleaning up a failed
first install with `--atomic`. If the installation never acquired a slot, the
Job succeeds without contacting the license server.

For an active installation the Job waits for vendor acknowledgement before Helm
deletes resources. Once teardown starts the controller stops activating and
reserving new licensed work. After an outage or a failed Job, keep the
installation identity, activation and entitlement Secret, restore connectivity
to the Kubernetes API and license endpoint, then retry `helm uninstall`. The
retry reuses the saved challenge after a lost response. A subsequent install
can activate again with the retained identity. For deliberate offline removal,
record the installation and activation IDs, then use `helm uninstall --no-hooks`.
Contact the license administrator to release that slot separately.

For Kustomize-rendered charts managed by Argo CD, use `leaseBootstrap.mode: argo`
and set `licensing.uninstall.argoApplication` to the owning Application:

```yaml
licensing:
  uninstall:
    argoApplication:
      namespace: argocd
      name: prokrust-system
```

Argo CD 3.5.3 recognizes the rendered Helm pre-delete annotation. The Job
requires a deletion timestamp and an Argo resource-cascade finalizer on that
exact Application. Normal syncs and orphan deletion preserve the activation.
If the Application already disappeared during orphan deletion, the Job also
succeeds without contacting the vendor. Permission and connection errors block
the Job before any licensing call. Argo mode
without an Application binding omits the uninstall hook. When applying plain
YAML with a tool that does not implement hooks, exclude Helm hooks during
rendering. With Kustomize, set `skipHooks: true` on the System `helmCharts` entry
when applying the output directly to Kubernetes.

## Workflow integrity admission

`workflowIntegrity.enabled` defaults to `true`. Set it to `false` to turn off frozen Workflow
and execution-anchor admission and full Workflow Pod validation. Reserved workload identities
continue to require their qualified controllers and owners. Licensing, startup validation,
placement, and lifecycle admission remain active.

## Training workflow log archive

Set `workflowIntegrity.trainingLogArchive.namespace` and `workflowIntegrity.trainingLogArchive.bucket`
to archive container logs for new training workflows in one workspace. The bucket must be in
`global.awsRegion`. Use the existing workspace workflow IRSA roles to write under
`logs/<namespace>/<workflow UID>/<Pod name>/main.log`. Grant Argo Server read access to that prefix
and grant viewers workflow read access through its namespaced RBAC. Configure bucket retention
for the desired log lifetime.
