# prokrust-system

Install into a dedicated system namespace. This chart uses fixed resource names and a default-deny network policy.

Install the matching `prokrust-crds` release first. System includes the
installation controllers, Web API and twelve optional connector controllers.
Create workspaces with `prokrust-workspace`. The published chart bundles the
dependencies from `Chart.lock`. The publisher also adds signed runtime
evidence to the chart. A development checkout requires test fixtures or
explicit external evidence to render.

Install cert-manager and Argo Workflows. Check the Kubernetes range in
[`Chart.yaml`](Chart.yaml). The range follows the bundled kubectl client's
[supported version skew](https://kubernetes.io/releases/version-skew-policy/#kubectl).
Provide registry pull credentials, licensing Secrets, and cluster-specific
network access through values. Controller requests and limits are configurable
under `controllers.applicationResources` and `controllers.ballistaClusterResources`.

## Private inference playground

The playground is disabled by default. To enable it, apply these System
values through your normal Helm upgrade or GitOps workflow.

```yaml
serving:
  enabled: true
web-api:
  webApi:
    enabled: true
    inferencePlayground:
      enabled: true
```

This enables the Web API handler, advertises it to the UI and permits
egress to controller-managed predictor pods on TCP 8080 in namespaces
labeled `prokrust.ai/installation=<system namespace>`. Protect that label
and the System namespace. Only opt in workspaces that should receive
requests by enabling `serving.inferencePlayground.enabled` in their
Workspace values. Keep default-deny ingress and grant `get` and `predict`
on named InferenceEndpoints to authorized callers. No public predictor
address or cluster-wide permission is required.

## Choose the System trust boundary

**System has access to all artifact data in every enrolled workspace.** Install
a separate System with its own namespace and cloud trust for each group that
must be isolated from the others. Share compatible cluster CRDs. Namespaces
do not isolate data from cluster administrators.

For S3 with IRSA, leave `artifactCredentials` and
`web-api.webApi.artifactWorkloadIdentity` unset. The default
`artifactCredentials.authMode` is `workspace-irsa`. System projects a rotating
`sts.amazonaws.com` token into the application controller and Web API. Each
exchanges its own token directly for the enrolled workspace writer. The
Web API requests a read-only session. Whoever controls System can assume
the full writer role. Keep both System accounts free of fixed role annotations
and Pod Identity associations. The System Ballista controller needs no
artifact role in this mode. Allow regional STS, S3, DNS and Kubernetes API
egress. Set `global.awsRegion` to the EKS cluster region even if you manage
egress externally. Both controllers use it to validate regional settings injected
into worker Pods. Each Workspace selects its own bucket region and roles.

For mounted S3 keys choose `mounted-secret` and supply the controller Secret
in System. For GCS ADC, GCS federation or a fixed AWS identity choose
`workload-identity` and configure the corresponding provider for both clients.
These modes retain their installation-wide credential requirements.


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

Install or upgrade CRDs, System and every Workspace at the same core version.
With the published charts, keep `releaseVerification` at its defaults. System
creates a ConfigMap containing signed runtime evidence and mounts it in both
controllers. Helm updates the Pod templates when the evidence changes and
removes the old ConfigMap. Verification needs no registry access from the
controllers. Kubernetes still needs access to pull images.

Each controller uses its embedded distribution root to authenticate the
trust bundle, runtime manifest, Workspace lock and image proofs. Only
connectors enabled under `features.connectors` are selected from the bundled
proofs. Keep their published controller and runtime images together. Drain
accepted work before changing or disabling a connector.

The default `enforce` mode blocks new work if evidence is missing, invalid or
expired. Controllers continue to serve licensing and cleanup. Check controller
logs and the conditions on `ProkrustPolicy/default`. Upgrade to a release with
renewed trust before the current trust bundle expires. For diagnosis,
`releaseVerification.mode=audit` logs verification failures and permits work
despite those failures. Licensing, capacity and startup checks still apply.

### External evidence

For installations managing their own offline evidence, including standalone
providers or retained connector versions, supply both
`releaseVerification.manifestDigest` and `releaseVerification.trustDigest`
along with the matching `releaseVerification.trustRevision`. These digests
are the `sha256:` hashes of the independently verified signed payloads,
including the final newline. Set `releaseVerification.evidenceSecret` to a
dedicated Secret in the System namespace (default `prokrust-release-evidence`).
Include the full evidence document under `evidence.json`, with proofs for
every active and retained connector runtime.

In this mode both controllers mount the Secret instead of the bundled
ConfigMap. Limit write access to deployment administrators. For upgrades and
trust rotation, prepare a new Secret and update its name and the pins together.
To return to automatic verification, remove all external evidence overrides.

### Workload checks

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

New stable connector images are public at
`ar.prokrust.io/connectors/connector-<provider>`. The controller and runtime
must match the signed digest for that provider. Existing private versions
remain pinned under `ar.prokrust.io/prokrust` and require pull credentials.
Release candidates stay private under `ar.prokrust.io/prerelease`.
The Operator and other core images still require pull credentials.

Choose one owner per provider in the installation namespace. System can
install the bundled controller or discover a separate Helm release. Installing
the same provider twice would create conflicting controllers and registry
ConfigMaps. Keep bundled controllers disabled for existing standalone releases.

### Bundled controllers

All twelve providers default to off. Enable each provider in the cluster's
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

The available names are `synthetic`, `s3`, `gcs`, `bigquery`, `iceberg`, `paimon`,
`github`, `databricks`, `snowflake`, `postgres`, `adls` and `redshift`. Set each controller's API server endpoints, runtime identity and
network access for your cluster. System assigns distinct runtime ServiceAccount
names by default. Enroll workspaces and enable connector access in the
Workspace chart. System discovers enabled controllers automatically.
Disabling a flag removes its controller on upgrade. Drain accepted work first.

### Standalone controllers

Standalone controllers require external evidence for their images.
For independent upgrades, set `connectors.discovery.enabled=true` and install
the selected provider charts in the System namespace. Set
`connectors.discovery.providers` to the trusted provider names, including any
bundled providers. The standalone discovery list keeps its previous six defaults
(`bigquery`, `gcs`, `iceberg`, `paimon`, `s3`, `synthetic`). Add any other trusted
providers explicitly when using this mode. For example, install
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
