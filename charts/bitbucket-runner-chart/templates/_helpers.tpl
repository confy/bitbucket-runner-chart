{{- define "pool.name" -}}
{{- .Release.Name | trunc 40 | trimSuffix "-" -}}
{{- end }}

{{- define "pool.runnerNamespace" -}}
{{- .Values.runnerNamespace | default .Release.Namespace -}}
{{- end }}

{{- define "pool.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/* Merges dicts into the first one, in place. Lists are added to, and everything else is replaced. */}}
{{- define "pool.merge" -}}
{{- $base := first . }}
{{- range $layer := rest . }}
{{- range $key, $value := $layer }}
{{- $old := get $base $key }}
{{- if and (kindIs "map" $value) (kindIs "map" $old) }}
{{- include "pool.merge" (list $old $value) }}
{{- else if and (kindIs "slice" $value) (kindIs "slice" $old) }}
{{- $_ := set $base $key (concat $old $value) }}
{{- else }}
{{- $_ := set $base $key (deepCopy $value) }}
{{- end }}
{{- end }}
{{- end }}
{{- end }}
