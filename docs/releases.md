# Verify a Tavan release

Use this guide to decide whether the Tavan chart and its 5 images belong to the commit you reviewed. An image tag alone cannot answer that question.

[Product guide](guide/en/index.md) · [Install and recover](guide/en/deployment.md) · [CI](../.github/workflows/ci.yml) · [Release workflow](../.github/workflows/release.yml) · [Image inventory](../.github/release.json)

```mermaid
flowchart LR
  T["Reviewed Git commit"] --> G{"CI passes?"}
  G -->|No| X["Stop and inspect logs"]
  G -->|Yes| B["Build 5 images for amd64 and arm64"]
  B --> I["Sign image digests"]
  I --> H["Pin and render tavan"]
  H --> O["Push, pull and compare the OCI chart"]
  O --> R["Sign checksums and download release assets"]
  R --> V["Verify before rollout"]
```

## Prepare assessments and scoring together

The assessment overview reads scoring data even for a new draft. Both schemas must be in the same PostgreSQL database. In Compose, wait for the `migrate` and `migrate-grader` services to finish before opening the first assessment. In Helm, the migration Job runs the API upgrade in an init container, then the grader upgrade in its main container. Each step uses the image pinned for that service.

Give the grader its runtime connection through `TAVAN_GRADER_DATABASE_URL`. For a separate migration role, create a namespace Secret with the key `TAVAN_MIGRATION_DATABASE_URL` and pass its name as `migrations.databaseSecret`. The Job uses this connection for both upgrades. Without the override, each step uses the corresponding service connection.

If either step fails, inspect the `migrate` and `migrate-grader` logs before retrying. Check that a published assessment with no attempts displays a zero count, then create a link-only invitation for a test participant. Keep automated invitations disabled while validating a new installation.

## Size checks for assessment images

CI measures two compressed images from the same Dockerfile. The Python worker must fit in 120 MiB before the language tools are added. The published sandbox includes the worker, Node 24 for JavaScript and TypeScript, the JDK, Go, PHP and the C++ compiler. The entire image must fit in 512 MiB. Only this full image is published for running assessments.

The build starts the final image as UID 10001 with networking disabled, checks the installed runtimes and executes a typed TypeScript expression. A successful runtime check is independent of the production isolation requirements in [the sandbox deployment notes](adr/0004-sandbox-hardening.md).

## What starts a release

A pull request or a review branch runs a preview. Its local Helm package carries synthetic digests and `preview: true`. It proves that the chart renders and the image references fit together. Discard that package after the check.

The publishing job waits for the required CI jobs. A release tag like `v1.2.3` or `v1.2.3-rc.1` must resolve to the exact commit under test. The chart version and image tags omit the leading `v`. A prerelease stays off the latest release pointer.

Push a version tag on the reviewed main commit to publish its signed images, chart and release files. For an automated version pull request, enable pull request creation for GitHub Actions and set the repository variable `RESANA_RELEASE_PLEASE` to `true`. Release Please then prepares the pull request after a successful main branch run. When that pull request lands, the same run packages its tag. An ordinary main branch update without a new release skips publication.

> [!IMPORTANT]
> Protect release tags and the main branch. Allow GitHub Actions to write repository releases and packages and obtain an OIDC token. Existing GHCR packages must permit writes by this repository. Keyless signing records the workflow identity and artifact digest in a public transparency log. Review that disclosure before publishing a private project.

## Where artifacts go

The chart repository is `oci://ghcr.io/resana-ai/charts/tavan`. Each target gets an image index for Linux on AMD64 and ARM64, with build provenance and a software bill of materials.

- `api` → `ghcr.io/resana-ai/tavan/api`
- `grader` → `ghcr.io/resana-ai/tavan/grader`
- `sandbox` → `ghcr.io/resana-ai/tavan/sandbox`
- `web` → `ghcr.io/resana-ai/tavan/web`
- `player` → `ghcr.io/resana-ai/tavan/player`

The GitHub release contains `tavan-<version>.tgz`, `images.json`, `chart-oci.txt`, `checksums.sha256` and the signature bundle `checksums.sigstore.json`. It also includes `openapi.json` and `event-schemas.tar.gz`.

## Rehearse without publishing

Run this from the repository root with Bash, Python 3.13, Docker Buildx, Helm 3 and Git. A clean checkout supplies all chart sources. The driver asks Buildx to print the build graph. It does not push any images or contact a Kubernetes cluster.

```bash
set -euo pipefail
work="$(mktemp -d)"
python3 -m venv "$work/env"
"$work/env/bin/python" -m pip install PyYAML==6.0.3
export GITHUB_REPOSITORY=resana-ai/tavan
export GITHUB_SHA="$(git rev-parse HEAD)"
"$work/env/bin/python" .github/scripts/release.py preview --out "$work/preview"
(cd "$work/preview" && sha256sum --check checksums.sha256)
```

## Check a published build

Start with a clean clone and fetch the protected tag. Use a Linux shell with Git, GitHub CLI, jq, Cosign, Helm, Docker Buildx and GNU coreutils. Sign in to GitHub and GHCR if private. Choose the tag from the successful release run. For a release created by a main branch run, use `ref=refs/heads/main` at the ref assignment below. Use the ref from the run that actually produced the release.

```bash
set -euo pipefail
repo=resana-ai/tavan
read -r -p "Verified release tag (including v) " tag
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[A-Za-z0-9.-]+)?$ ]]
sha="$(git rev-parse --verify "refs/tags/$tag^{commit}")"
version=${tag#v}
ref="refs/tags/$tag"
issuer="https://token.actions.githubusercontent.com"
identity="https://github.com/$repo/.github/workflows/release.yml@$ref"
dest="$(mktemp -d)"
gh release download "$tag" --repo "$repo" --dir "$dest" --pattern '*'
cd "$dest"
cosign verify-blob --bundle checksums.sigstore.json \
  --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" checksums.sha256
sha256sum --check checksums.sha256
jq -e --arg sha "$sha" --arg ver "$version" '
  .revision == $sha and .version == $ver and .preview == false and
  .chart == "tavan" and (.images | length == 5) and
  all(.images[]; .revision == $sha and .version == $ver and .preview == false)
' images.json
```

Keep the same shell. Verify the chart and each image at its recorded digest. Pull the versioned chart separately to catch a moved tag.

```bash
chart="$(cat chart-oci.txt)"
[[ "$chart" == "ghcr.io/resana-ai/charts/tavan@sha256:"* ]]
cosign verify --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" "$chart"
mkdir retrieved
helm pull oci://ghcr.io/resana-ai/charts/tavan --version "$version" --destination retrieved
cmp "tavan-$version.tgz" "retrieved/tavan-$version.tgz"
jq -r '.images[] | .repository + "@" + .digest' images.json > images.txt
while IFS= read -r image; do
  cosign verify --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" "$image"
  docker buildx imagetools inspect "$image"
done < images.txt
```

> [!CAUTION]
> Stop if a digest, signer, chart version or commit differs. Keep the last verified release. A partial upload can leave some packages in GHCR after a failed workflow.

## Before rollout

Review the [Kubernetes procedure](guide/en/deployment.md#deploy-kubernetes) with the environment owner. Render the downloaded archive with the target values, check Secret references and compare every workload image with `images.json`. Use one release owner for Helm, Ansible, OpenTofu, Terraform or Flux. After deployment, verify a real Tavan workflow with a test account.

A main branch release can propose a staging change if the GitOps app is configured and `RESANA_STAGE_RELEASE` is true. Review and merge that separate change before expecting a rollout.

For a private repository, enable `RESANA_GITHUB_ATTESTATIONS` only if the repository can produce GitHub attestations. Cosign verification applies independently.
