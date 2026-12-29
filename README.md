# bitbucket-runner-chart

Helm chart for self-hosted [Bitbucket Pipelines runners](https://support.atlassian.com/bitbucket-cloud/docs/runners/) on Kubernetes. Pick how many runners you want and their labels, and it registers them with Bitbucket and runs them.

- A stopping pod waits for its step to finish, so upgrades and node drains don't kill builds
- A runner deleted in Bitbucket is registered again, and its pod restarts to use it
- Build containers count against their pod's requests, limits and metrics (needs cgroup v2)
- You can set any Kubernetes field, for every pool or just one

Pools are a fixed size and only hold workspace runners. For autoscaling or repository runners, use Atlassian's [runners-autoscaler](https://bitbucket.org/bitbucketpipelines/runners-autoscaler).

## Installing

You need Kubernetes 1.29+ and a namespace that allows privileged pods.

1. Create an OAuth consumer in Bitbucket with the `account` and `runner:write` scopes, and put it in a Secret:

   ```sh
   kubectl create namespace ci
   kubectl label namespace ci pod-security.kubernetes.io/enforce=privileged
   kubectl -n ci create secret generic bitbucket-oauth \
     --from-literal=clientId=... --from-literal=clientSecret=...
   ```

2. Write a `values.yaml` with your workspace and pools:

   ```yaml
   bitbucket:
     workspace: my-workspace
     credentials:
       secretName: bitbucket-oauth
       keys:
         BITBUCKET_CLIENT_ID: clientId
         BITBUCKET_CLIENT_SECRET: clientSecret

   pools:
     docker:
       replicas: 2
       labels: [self.hosted, linux, my.pool]
   ```

3. Install the chart. The runners come online within about five minutes:

   ```sh
   helm install ci oci://ghcr.io/confy/charts/bitbucket-runner-chart -n ci -f values.yaml
   ```

4. Use the pool's labels in `bitbucket-pipelines.yml`:

   ```yaml
   - step:
       runs-on: [self.hosted, linux, my.pool]
   ```

To use an Atlassian API token instead, set the `ATLASSIAN_EMAIL` and `ATLASSIAN_API_TOKEN` keys. It needs the `read:workspace:bitbucket`, `read:runner:bitbucket` and `write:runner:bitbucket` scopes.

## Customizing

| Value | What it changes |
| --- | --- |
| `runner`, `dind` | The runner container and its Docker daemon |
| `shared` | Both of those containers |
| `pod`, `statefulSet` | The runner pods and their StatefulSets |
| `registration` | The CronJob that registers runners |
| `extraManifests` | Anything else you want installed |

Any `container` or `spec` takes the same fields Kubernetes does. Lists are added to what the chart sets, and everything else replaces it. `setup` is a shell script that runs when the container starts.

A pool can override all of these except `registration` and `extraManifests`:

```yaml
pools:
  large:
    replicas: 1
    labels: [self.hosted, linux, large]
    dind:
      container:
        resources:
          limits: {cpu: "8"}
    pod:
      spec:
        nodeSelector: {node-size: large}
```

A step can only mount a path that both containers have, so put mounts under `shared`. The [examples](examples) mount an SMB share and a PersistentVolumeClaim. See [values.yaml](charts/bitbucket-runner-chart/values.yaml) for every value.

## Running it

- **Applying a change:** delete the pods, or set `updateStrategy` to `RollingUpdate` to replace them one at a time. Each pod waits up to two hours for its step
- **Changing labels:** add a pool with a new name. Bitbucket only sets labels when a runner is created
- **Limiting memory:** use the step's `size`. A memory limit on `dind` kills the Docker daemon along with the build
- **Installing twice in one workspace:** use different release names, because runners are named `<release>-<pool>-<number>`
- **Uninstalling:** set every pool to `replicas: 0` and wait for the runners to leave Bitbucket first, or they stay there offline

## Security

The Docker daemon is privileged, so treat anyone who can run a pipeline as having root on the node. Run these on their own nodes, and never on a control plane node.

Only the CronJob gets your Bitbucket credential. Set `runnerNamespace` to run the pods in a different namespace from it.

## Developing

You need `uv` and `helm`.

```sh
uv sync
uv run ruff check .
uv run shellcheck -s sh -e SC1090,SC1091 charts/*/files/*.sh
uv run pytest
```
