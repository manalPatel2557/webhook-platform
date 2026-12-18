# ADR-0037: cluster-only DNS for pods that need no public names

Status: Proposed (18 December 2026). Requirements: NFR-SEC-07, NFR-SEC-10. No manifest has changed.

## Context and problem

`infra/k8s/base/network-policies.yaml` lets every pod ask kube-dns, and only the egress proxy reach
the internet. kube-dns also resolves public names, by forwarding to a public resolver. A compromised
pod can therefore send data out as look-ups (`<data>.attacker.example`) without opening a connection.

Who needs public names: only the egress proxy. The worker and the management API look endpoint hosts
up through its `/resolve` (ADR-0033), and everything else talks to services in the namespace.

**What no option below closes:** the worker and the management API may call the egress proxy, so a
compromised one can have it resolve any name, and the worker can have it send requests. Cluster-only
DNS helps for the pods that cannot reach the proxy: postgres, valkey, both caddies, the dashboard, the
ingestion API, migrations, partitions and backups.

## Options

| | A. CoreDNS server block | B. Resolver in the namespace | C. Accept the risk |
| --- | --- | --- | --- |
| How | kube-system's CoreDNS answers only `cluster.local` to this namespace's pods, and everything to others | A small CoreDNS here serves `cluster.local` (forwarding to kube-dns) and refuses the rest. Every pod but the egress proxy gets `dnsPolicy: None` and this resolver; the DNS policy allows only the proxy and the resolver to reach kube-dns | Nothing changes |
| What breaks | Server blocks select by queried zone, not by client. Telling clients apart needs the `view` plugin and a pod-to-namespace mapping, and the egress proxy, in the same namespace, must be exempt. A mistake breaks DNS for the whole cluster | `dnsConfig` takes an IP, so the resolver needs a fixed ClusterIP, which depends on the cluster's service range. Search domains must be repeated in each pod. The resolver must run before any other pod resolves a name | Nothing |
| Egress proxy | Must be exempt, or every delivery fails | Keeps `ClusterFirst` and kube-dns | Unchanged |
| Worker, management API | Work while `WEBHOOK_EGRESS_PROXY_URL` is set; any direct look-up of a public name would fail | The same | Unchanged |
| Enforced by | Configuration shared with the cluster, which k3s manages | Our own NetworkPolicy, in our own manifests | Nothing |
| Effort | Medium, and repeated for each cluster's DNS set-up | Medium: one Deployment, Service and ConfigMap, a policy change, and `dnsConfig` on every other workload | None |

## Proposal

Choose **B** when this risk matters to the deployment; until the author accepts it, **C** is the state.
B stays inside this repository, NetworkPolicy enforces it, and a mistake affects this namespace only.
Run two resolver replicas, or its restart stops name look-ups for every pod.

To limit the proxy path as well, `/resolve` would need a per-client rate limit and look-up logs. That
is a separate decision.

## To check if B is accepted

From each pod except the egress proxy a public name must not resolve and `postgres` must; kube-dns
must be unreachable; deliveries, endpoint creation and KEDA scaling must still work
(`scripts/k8s-smoke.sh`).
