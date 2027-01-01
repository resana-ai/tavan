<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Tavan" width="64" height="64"></p>

<h1 align="center">Tavan</h1>

<p align="center"><strong>See how someone approaches the work</strong></p>

Tavan helps you design assessments around a real task. Start with the job brief, use AI to draft questions and preview the exercise as a candidate. Review the scoring criteria with a subject expert before publishing.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="11 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="137 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="2 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="81 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="7 Workloads" height="28"></a>
</p>

<p align="center">
<a href="DEVELOPMENT.md"><img src="docs/guide/badges/python.svg" alt="Python" height="28"></a>
<a href="docs/guide/en/interfaces.md"><img src="docs/guide/badges/fastapi.svg" alt="FastAPI" height="28"></a>
<a href="docs/architecture/system.json"><img src="docs/guide/badges/postgres.svg" alt="PostgreSQL" height="28"></a>
<a href="docs/guide/en/index.md"><img src="docs/guide/badges/web.svg" alt="Next.js" height="28"></a>
</p>

<p align="center">
<a href="docs/guide/en/index.md">Start here</a> · <a href="docs/guide/en/features.md">Features</a> · <a href="docs/guide/en/agents.md">AI agents</a> · <a href="docs/guide/en/deployment.md#deploy-kubernetes">Kubernetes</a> · <a href="docs/guide/en/deployment.md#deploy-infrastructure">OpenTofu &amp; Terraform</a> · <a href="docs/guide/en/interfaces.md">API and MCP</a> · <a href="docs/explore.html">Interactive manual (open from checkout)</a>
</p>

<p align="center">
<a href="docs/guide/en/features.md">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/journey.png">
  <img src="docs/images/journey.gif" alt="Tavan workflow. Turn a job brief into a draft → Preview and publish → Review a written answer" width="100%">
</picture>
</a>
</p>

**1** [Turn a job brief into a draft](docs/guide/en/features.md#topic-job-brief) · **2** [Preview and publish](docs/guide/en/features.md#topic-publish-assessment) · **3** [Review a written answer](docs/guide/en/features.md#topic-review-queue)

### Inside Tavan

Assess the work a role actually asks someone to do. Skill tests, a secure coding exam and verifiable badges: fair, without invasive proctoring.

[![Tavan home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### Try a skills assessment as a candidate

Build a short assessment from a job brief. Inspect every question, time allowance and scoring rule in the candidate view. Follow an attempt into the human review queue before comparing results.

**[Find an assessment by title, status, coding requirements and duration.](docs/guide/en/features.md#topic-job-brief)**

![Find an assessment by title, status, coding requirements and duration.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-job-brief.svg" alt="Turn a job brief into a draft" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Turn a job brief into a draft](docs/guide/en/features.md#topic-job-brief) | Check the draft against the role and the skills you want to assess. |
| 2 | [Preview and publish](docs/guide/en/features.md#topic-publish-assessment) | Preview the candidate view and check the question versions before publishing. |
| 3 | [Review a written answer](docs/guide/en/features.md#topic-review-queue) | Compare any proposed score with the rubric and record your own decision. |

**[Start an assessment from the job description for an operations analyst.](docs/guide/en/features.md#topic-job-brief)**

![Start an assessment from the job description for an operations analyst.](docs/images/workflow.png)

> [!TIP]
> **The score uses the rubric attached to the attempt.** Review the exact item revision and its initial pass mark with a subject expert. After changing an item, confirm which attempts still use the earlier version. Record the reason for a threshold change.

Question-library sales require independent expert review of question versions and their pass marks. A completed technical review records the workflow. The subject expert supplies the content decision.

**[Check the 55-minute assessment and its two parts, Excel and English grammar.](docs/guide/en/features.md#topic-publish-assessment)**

![Check the 55-minute assessment and its two parts, Excel and English grammar.](docs/images/detail.png)

### Fit the assessment to the role

Compare the skills covered by each part with the role description. Use the time estimate to shorten the assessment before publishing a version and choosing an invitation window.

**[Compare an assessment with the target role and a 60-minute time budget.](docs/guide/en/features.md#topic-compare-plans)**

![Compare an assessment with the target role and a 60-minute time budget.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Tavan" width="624"></p>

> [!NOTE]
> Review the assessments I can access in Tavan. List the skills they cover and highlight any scoring rule that needs an expert review. Leave drafts unpublished.

Choose **Find available assessments** in the workflow guide. The registered agent is `resana.hire_copilot`. This sequence uses registered tools. Confirm that reviewers assessed the same question versions and pass mark as the test. Until that evidence exists, keep the item in review. An AI suggestion cannot certify a question.

<details>
<summary>Trace the agent’s tool calls</summary>

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Tavan
    Person->>Run: tavan_library
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: list_assessments
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Tavan AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> A suggested pass mark can screen out a qualified applicant. Have a subject expert review the questions and scoring rules before using them for selection.

**[Prepare a link-only invitation with a seven-day window.](docs/guide/en/features.md#topic-invite-candidates)**

![Prepare a link-only invitation with a seven-day window.](docs/images/context.png)

## System design

Tavan keeps the assessment, invitations and attempts together. Review answers and grading notes before using a score. Code execution requires separate activation. With Core, compare available assessments and Sohbat interview rounds. Coordinate times in Vaght and record the human review separately from a candidate attempt.

[![Tavan system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Assessment author"] --> W["Item and rubric"]
  W --> P["Tavan API"]
  P --> C["Question version"]
  C --> S[("A reviewable assessment")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Assessments"]
```

</details>

**137 documented HTTP operations** · **81 MCP tools** · **2 guided workflows** · **11 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. Install uv as well as Make. The development target generates .env.dev once and starts an isolated identity service. Open the editor and the assessment player in separate profiles. Reserve test items for trial attempts.

```bash
set -eu
uv run python scripts/gen_dev_env.py
make dev
```

Open [the development site](http://localhost:3700). Reserve the published host ports `3700`, `3710`, `5432`, `6379`, `8700`, `8790` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web api player grader
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Tavan Helm chart and 7 workloads" width="624"></p>

The [tavan chart](deploy/helm/tavan/Chart.yaml) describes 7 application components. Inspect its [values](deploy/helm/tavan/values.yaml) and render a preview before selecting an environment.

```bash
set -eu
umask 077
chart=deploy/helm/tavan
helm dependency build "$chart" --skip-refresh
helm lint "$chart"
preview=$(mktemp)
helm template tavan "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 2 | 100m | 192Mi | HPA 2–8 |
| `components.player` | Yes | 3 | 150m | 192Mi | HPA 3–24 |
| `components.api` | Yes | 3 | 250m | 256Mi | HPA 3–20 |
| `components.relay` | Yes | 1 | 50m | 160Mi | Off |
| `components.consumer` | Yes | 1 | 100m | 192Mi | KEDA 1–4 |
| `components.grader` | Yes | 2 | 200m | 256Mi | KEDA 2–10 |
| `components.sandbox` | No | 3 | 1 | 1Gi | KEDA 3–40 |

At the chart minimum, 12 application pods request 1.95 CPU cores and 2,592 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Monitor grading lag separately from the player. Check one saved attempt through submission and scoring. Keep code execution isolated, with a bounded queue and reviewed network policy. A successful grade cannot replace an expert’s review of the question.

## Ansible release checks

<p>
<a href="docs/guide/en/deployment.md#deploy-ansible"><img src="docs/guide/badges/ansible.svg" alt="Ansible" height="28"></a>
</p>

Use [the release playbook](deploy/ansible/release.yml) from the product checkout. The initial check leaves the cluster unchanged. Prepare an absolute, private values file for your target environment.

```bash
python3.13 -m venv .release-venv
. .release-venv/bin/activate
python -m pip install ansible==13.8.0
ansible-galaxy collection list kubernetes.core
helm version --short
ansible-playbook -i localhost, deploy/ansible/release.yml --check
```

[Review values, rollout and recovery](docs/guide/en/deployment.md) before enabling an install. Choose a single owner for a release. Check the existing state before switching tools.

## OpenTofu, Terraform and GitOps

<p>
<a href="docs/guide/en/deployment.md#deploy-infrastructure"><img src="docs/guide/badges/tofu.svg" alt="OpenTofu" height="28"></a>
<a href="deploy/cloud/preview/main.tf"><img src="docs/guide/badges/terraform.svg" alt="Terraform" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-vagrant"><img src="docs/guide/badges/vagrant.svg" alt="Vagrant" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-flux"><img src="docs/guide/badges/flux.svg" alt="Flux GitOps" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/infrastructure.svg" alt="OpenTofu, Helm and Terraform" width="624"></p>

Compare a local render of the tavan chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **62 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

| Path | What it does |
| --- | --- |
| [OpenTofu and Terraform](deploy/cloud/preview/main.tf) | Compare resources by kind with a provider plan. The preview has no writable release. |
| [Remote state](deploy/cloud/release/main.tf) | Prepare a separate stage, review the Kubernetes namespace and lock state before applying a plan. |
| [Vagrant lab](deploy/cloud/Vagrantfile) | Package the chart at HEAD. Compare both engines in an isolated Ubuntu or Debian guest. |
| [Flux GitOps](deploy/cloud/run.py) | Generate a suspended HelmRelease for a reviewed Git source and a namespace-scoped values Secret. |

### Verify a release from GitHub and GHCR

<p>
<a href="docs/releases.md"><img src="docs/guide/badges/ghcr.svg" alt="GHCR" height="28"></a>
<a href=".github/workflows/release.yml"><img src="docs/guide/badges/signatures.svg" alt="Signatures" height="28"></a>
</p>

[Download the release package](https://github.com/resana-ai/tavan/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Tavan, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Tavan interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
