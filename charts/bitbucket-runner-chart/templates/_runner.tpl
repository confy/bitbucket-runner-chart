{{- define "pool.runnerContainer" -}}
name: runner
command: [sh, /scripts/runner-start.sh]
env:
  - name: POD_NAME
    valueFrom:
      fieldRef:
        fieldPath: metadata.name
  - name: WORKING_DIRECTORY
    value: /tmp
lifecycle:
  preStop:
    exec:
      command: [sh, /scripts/runner-drain.sh]
volumeMounts:
  - {name: scripts, mountPath: /scripts}
  - {name: credentials, mountPath: /credentials, readOnly: true}
  - {name: tmp, mountPath: /tmp}
  - {name: var-run, mountPath: /var/run}
  - {name: docker-containers, mountPath: /var/lib/docker/containers, readOnly: true}
{{- end }}

{{- define "pool.dindContainer" -}}
name: dind
restartPolicy: Always
command: [sh, /scripts/dind-start.sh]
securityContext:
  privileged: true
startupProbe:
  exec:
    command: [docker, info]
  periodSeconds: 2
  timeoutSeconds: 5
  failureThreshold: 60
volumeMounts:
  - {name: scripts, mountPath: /scripts}
  - {name: tmp, mountPath: /tmp}
  - {name: var-run, mountPath: /var/run}
  - {name: docker-data, mountPath: /var/lib/docker}
  - {name: docker-containers, mountPath: /var/lib/docker/containers}
{{- end }}

{{- define "pool.podSpec" -}}
automountServiceAccountToken: false
enableServiceLinks: false
volumes:
  - name: scripts
    configMap:
      name: {{ .fullName }}
  - name: credentials
    secret:
      secretName: {{ .name }}-credentials
  - name: tmp
    emptyDir: {}
  - name: var-run
    emptyDir: {}
  - name: docker-containers
    emptyDir: {}
{{- end }}
