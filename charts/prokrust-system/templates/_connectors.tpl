{{- define "operator.connectorRegistry" -}}
{{- $settings := .Values.connectors | default dict -}}
{{- $discovery := $settings.discovery | default dict -}}
{{- $providers := list -}}
{{- if $discovery.enabled -}}
  {{- $providers = $discovery.providers -}}
{{- end -}}
{{- range $slug, $enabled := .Values.features.connectors -}}
  {{- if hasKey $settings $slug -}}
    {{- fail (printf "Use features.connectors.%s or install connector-%s as a separate Helm release" $slug $slug) -}}
  {{- end -}}
  {{- if $enabled -}}
    {{- if $discovery.enabled -}}
      {{- if not (has $slug $providers) -}}
        {{- fail (printf "connectors.discovery.providers must include bundled provider %s" $slug) -}}
      {{- end -}}
    {{- else -}}
      {{- $providers = append $providers $slug -}}
    {{- end -}}
  {{- end -}}
{{- end -}}
{{- if $providers -}}
  {{- if or $settings.enabled $settings.registryConfigMap $settings.registryItems -}}
    {{- fail "Connector discovery cannot be combined with external aggregate registry settings" -}}
  {{- end -}}
  {{- $web := (index .Values "web-api").webApi -}}
  {{- if and $web.enabled (not $web.renderFromParent) -}}
    {{- fail "Connector discovery requires the integrated Web API renderer" -}}
  {{- end -}}
  {{- if or $web.connectorRegistryConfigMap $web.connectorRegistryItems -}}
    {{- fail "Connector discovery cannot be combined with external Web API registry settings" -}}
  {{- end -}}
  {{- dict "enabled" true "providers" (sortAlpha $providers) | toJson -}}
{{- else -}}
  {{- dict "enabled" ($settings.enabled | default false) | toJson -}}
{{- end -}}
{{- end -}}
