# ADR-0036: the cluster refuses unsigned release images

Status: Proposed (18 December 2026). Requirement: NFR-SEC-11. Tried on a k3d cluster that day, and again on 19 December with the signer restricted to `main` and `v*` tags: a signed image is admitted, an unsigned one refused.

## Context and problem

`release.yml` builds, signs (keyless cosign) and verifies `ghcr.io/<owner>/webhooks-backend`,
`webhooks-dashboard` and `webhooks-backup`. Nothing in a cluster repeats that check, so whoever can change a manifest can
run any image under our name. NFR-SEC-11 asks that a deployment refuses unsigned images.

## Decision

`infra/k8s/overlays/release` pins these images by digest and adds a Sigstore policy-controller
`ClusterImagePolicy` in `enforce` mode.

| Part | Value |
| --- | --- |
| Scope | `ghcr.io/*/webhooks-*`, in namespaces labelled `policy.sigstore.dev/include: "true"` |
| Trusted issuer | `https://token.actions.githubusercontent.com` |
| Trusted identity | `^https://github\.com/manalPatel2557/webhook-platform/\.github/workflows/release\.yml@refs/(heads/main\|tags/v.*)$` |
| Evidence | Fulcio certificate and an entry in the public Rekor log |

Issuer and identity are the ones the `cosign verify` step of `release.yml` uses; change both places
together. A fork must put its own owner and repository in the overlay; until then its images are refused.

Alternatives: Kyverno also verifies cosign signatures, but is a general policy engine for one rule.
Checking only in CI is today's state: it does not bind what the cluster runs.

## Installing policy-controller

The overlay does not install it. Pinned version: chart 0.10.8 (controller 0.13.1).

```
helm repo add sigstore https://sigstore.github.io/helm-charts
helm install policy-controller sigstore/policy-controller --version 0.10.8 \
  --namespace cosign-system --create-namespace --wait \
  --set-string webhook.configData.no-match-policy=allow
kubectl -n cosign-system get configmap config-policy-controller -o yaml
```

- **`no-match-policy: allow` is required.** The default refuses every image that matches no policy,
  which would stop postgres, valkey and caddy. The last command must show it.
- Keep the chart's `failurePolicy: Fail`: while the controller is down, no pod starts in the namespace.

Deploy in this order, from the `release-manifests` artifact, after `tofu apply`:

1. `kubectl apply -f admission-policy.yaml`. If it fails, stop: the controller is missing, and the
   workloads would start unchecked.
2. `kubectl apply -f release.yaml`, in the stages `scripts/k8s-up.sh` uses (databases and migrations first).

## Consequences

- `infra/k8s/base` and `scripts/k8s-up.*` are unaffected: no policy, no label, local unsigned images.
- A release deployment refuses our images if they are unsigned or signed by another workflow,
  repository or issuer. Admission needs to reach GHCR, Fulcio's trust root and Rekor's keys; if it cannot, it refuses.
- If the GHCR packages are private, the pods need an `imagePullSecret`, which the controller also uses.
- OpenTofu owns the namespace and would remove a label it does not know, silently ending
  enforcement. `main.tf` therefore ignores `policy.sigstore.dev/include`.

## Limits

- Compose has no admission check; there, only the digests and the release workflow's own check apply.
- With `no-match-policy: allow`, an image under any other name is not checked. The policy protects
  our image names; it does not limit which images may run.
- Only signatures made on `main` or a `v*` tag are accepted, as in `release.yml`. Without the ref, a branch that
  edits that workflow could sign an image the cluster admits. A `v*` tag can point at any commit, so whoever may
  create one can still do that: restrict who may create `v*` tags. Tried on k3d by
  narrowing the policy to tags, which refused an image signed on `main`; no image signed from another branch existed to try.
- Whoever may edit the namespace's labels or the policy can switch the check off.
- cosign's newer bundle format holds signatures the controller may not read (its documentation lists
  attestations only). cosign v3 uses it by default, so `release.yml` pins `cosign-release` to v2,
  whatever the version of `cosign-installer`. Dependabot does not update that pin: raise it by hand
  for v2 security fixes, and try this policy again before moving it to v3.
