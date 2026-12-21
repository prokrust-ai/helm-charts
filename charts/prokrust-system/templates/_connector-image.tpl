{{- /* The signed runtime fixes the reference. Check the selected subchart's
       version separately, including exact private releases before the cutover. */ -}}
{{- define "operator.verifyConnectorImage" -}}
{{- $slug := .slug -}}
{{- $version := .version -}}
{{- $legacy := index .private $slug | default dict -}}
{{- $valid := false -}}
{{- if hasKey $legacy $version -}}
  {{- $valid = eq .image (printf "ar.prokrust.io/prokrust/connector-%s@%s" $slug (index $legacy $version)) -}}
{{- else -}}
  {{- $project := "connectors" -}}
  {{- $stable := "^(0|[1-9][0-9]*)[.](0|[1-9][0-9]*)[.](0|[1-9][0-9]*)$" -}}
  {{- $rc := printf "%s-rc[.][1-9][0-9]*$" (trimSuffix "$" $stable) -}}
  {{- if and (regexMatch $rc $version) (regexMatch $rc .system) -}}
    {{- $project = "prerelease" -}}
  {{- else if not (regexMatch $stable $version) -}}
    {{- fail (printf "Unexpected %s connector version or channel" $slug) -}}
  {{- else -}}
    {{- range $old, $_ := $legacy -}}
      {{- if semverCompare (printf "<=%s" $old) $version -}}
        {{- fail (printf "Unrecognized historical %s connector version" $slug) -}}
      {{- end -}}
    {{- end -}}
  {{- end -}}
  {{- $prefix := printf "ar.prokrust.io/%s/connector-%s@" $project $slug -}}
  {{- $digest := trimPrefix $prefix .image -}}
  {{- $valid = and (hasPrefix $prefix .image) (regexMatch "^sha256:[a-f0-9]{64}$" $digest) (ne $digest (printf "sha256:%s" (repeat 64 "0"))) -}}
  {{- range $versions := .private -}}
    {{- if has $digest (values $versions) -}}
      {{- $valid = false -}}
    {{- end -}}
  {{- end -}}
{{- end -}}
{{- if not $valid -}}
  {{- fail (printf "Unexpected image for %s connector version %s" $slug $version) -}}
{{- end -}}
{{- end -}}
