<p align="center"><img src="apps/web/public/reference/mark.svg" alt="Shafaf" width="64" height="64"></p>

<h1 align="center">Shafaf</h1>

<p align="center"><strong>See what changes between two pay offers</strong></p>

A larger monthly figure can hide longer hours or a different mix of benefits. Shafaf lets you compare salary ranges, put offers on the same basis and inspect the assumptions behind a take-home pay estimate.

<p align="center">
<a href="docs/guide/en/features.md"><img src="docs/guide/badges/features.svg" alt="13 Guides" height="28"></a>
<a href="docs/guide/en/interfaces.md#http-operations"><img src="docs/guide/badges/interfaces.svg" alt="111 API" height="28"></a>
<a href="docs/guide/en/agents.md#registered-workflows"><img src="docs/guide/badges/agents.svg" alt="3 Workflows" height="28"></a>
<a href="docs/guide/en/interfaces.md#mcp-tools"><img src="docs/guide/badges/tools.svg" alt="80 MCP tools" height="28"></a>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/kubernetes.svg" alt="6 Workloads" height="28"></a>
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
  <img src="docs/images/journey.gif" alt="Shafaf workflow. Read a salary range → Compare two offers → Estimate take-home pay" width="100%">
</picture>
</a>
</p>

**1** [Read a salary range](docs/guide/en/features.md#topic-salary-distribution) · **2** [Compare two offers](docs/guide/en/features.md#topic-offer-comparison) · **3** [Estimate take-home pay](docs/guide/en/features.md#topic-pay-calculator)

### Inside Shafaf

Put the numbers behind an offer in context. Salaries, anonymous company reviews and interview experiences, with inflation and give-to-get.

[![Shafaf home in dark mode](docs/images/resana-dark.png)](docs/guide/en/index.md)

## Start with a real task

### Compare two offers on the same terms

Compare two offers for the same role and city. Enter a consistent pay period, separate fixed compensation from variable benefits and inspect how much evidence supports the local market estimate.

**[Check access and contributions, or open Compare offers to put two offers on the same terms.](docs/guide/en/features.md#topic-offer-comparison)**

![Check access and contributions, or open Compare offers to put two offers on the same terms.](docs/images/workspace.png)

### Follow the workflow

<p align="center"><img src="docs/guide/figures/guide-salary-distribution.svg" alt="Read a salary range" width="624"></p>

| Step | Guide | How to check your work |
| --- | --- | --- |
| 1 | [Read a salary range](docs/guide/en/features.md#topic-salary-distribution) | Read the location label. A wider region may supply the range for a city with too few reports. |
| 2 | [Compare two offers](docs/guide/en/features.md#topic-offer-comparison) | Compare annual totals after commuting costs and the one-time bonus. |
| 3 | [Estimate take-home pay](docs/guide/en/features.md#topic-pay-calculator) | Check the year, source and review status of the rules used for deductions. |

**[Follow a submitted interview review while it awaits moderation.](docs/guide/en/features.md#topic-interview-review)**

![Follow a submitted interview review while it awaits moderation.](docs/images/workflow.png)

> [!TIP]
> **Both amounts use the same currency and period.** Choose the same city, seniority and pay period on both sides. If the sample is too small, record that uncertainty. Compare the offer’s fixed and variable amounts separately.

**[Choose take-home or gross pay, display units and the notifications you receive.](docs/guide/en/features.md#topic-account-preferences)**

![Choose take-home or gross pay, display units and the notifications you receive.](docs/images/detail.png)

### Describe the process you went through

Choose the stages you actually completed, how long they took and the outcome. Leave out interviewer names and other identifying details. You can check progress in My contributions after submission.

**[Record the interview stages, duration and outcome.](docs/guide/en/features.md#topic-interview-review)**

![Record the interview stages, duration and outcome.](docs/images/page.png)

## AI agents and human review

<p>
<a href="docs/guide/en/agents.md"><img src="docs/guide/badges/copilot.svg" alt="AI assistant" height="28"></a>
<a href="docs/guide/en/agents.md#access-and-effects"><img src="docs/guide/badges/permissions.svg" alt="Permissions" height="28"></a>
</p>

Open Copilot in the relevant account. Try this request against a record you can inspect.

<p align="center"><img src="docs/guide/figures/ai.svg" alt="Request, assistant and review in Shafaf" width="624"></p>

> [!NOTE]
> Check the monthly pay data available for a support specialist. Identify the location, period, currency and sample limits. If the sample is too small, tell me what is missing.

Choose **Look up role compensation** in the workflow guide. The registered agent is `resana.hire_copilot`. This sequence uses registered tools. Check the units before comparing two amounts. If the source or applicable period is missing, leave the estimate unresolved. Keep anonymous submissions free of identifying detail.

<details>
<summary>Trace the agent’s tool calls</summary>

```mermaid
sequenceDiagram
    actor Person
    participant Run as Workflow
    participant P0 as Shafaf
    Person->>Run: shafaf_salary
    Note over Person,Run: Check account, permissions and inputs
    Run->>P0: get_salary_benchmark
    P0-->>Run: Result or request for review
    Run-->>Person: Inspect the record and any outstanding decision
```

</details>

> [!IMPORTANT]
> Check the active account and workspace before confirming a proposal. If a tool stops at a permission or approval step, inspect the saved record before retrying.

[![The Shafaf AI guide and example request](docs/images/assistant-guide.png)](docs/guide/en/agents.md)

> [!CAUTION]
> A small sample can make a pay range misleading. Check the cohort size, pay period and currency before sharing a comparison.

**[Review a company and check how the form protects people on small teams.](docs/guide/en/features.md#topic-anonymous-review)**

![Review a company and check how the form protects people on small teams.](docs/images/context.png)

## System design

Shafaf separates individual submissions from published aggregates. Check the source, date, currency and sample coverage before comparing offers. Core can combine the available market facts with offer checks. Review contractual wording separately in Separ and return to Shafaf for the underlying comparison.

[![Shafaf system architecture, components and data flow](docs/images/system-design.png)](docs/images/system-design.svg)

Open the [architecture explorer](docs/architecture/explore.html) in your checkout. Select a service to follow the request, trace a Copilot review or change replica counts to see how Kubernetes resource requests change.

[Open the vector diagram](docs/images/system-design.svg) · [Diagram source](docs/architecture/system.py) · [Components and data paths](docs/architecture/system.json) · [Rendering instructions](docs/architecture/render.md)

<details>
<summary>Trace an individual request</summary>

```mermaid
flowchart LR
  U["Compensation analyst"] --> W["Role and market sample"]
  W --> P["Shafaf API"]
  P --> C["Coverage and pay period"]
  C --> S[("A pay comparison")]
  U -. "Connected workflow" .-> A["Resana Copilot"]
  A --> G["Core identity and tool policy"]
  G --> P
  A -. "Optional inference" .-> M["Model router"]
  S --> V["Salary reports"]
```

</details>

**111 documented HTTP operations** · **80 MCP tools** · **3 guided workflows** · **13 feature guides**

Use the [interface inventory](docs/guide/en/interfaces.md) to identify the operation and its product. The [interactive reference](apps/web/public/reference/index.html) includes the exported request and response definitions. A registered tool still needs the relevant user's access and an enabled product.

## Install with Docker

<p>
<a href="docs/guide/en/deployment.md#deploy-docker"><img src="docs/guide/badges/docker.svg" alt="Docker Compose" height="28"></a>
</p>

Run these commands in a checkout of this repository with Docker, Compose v2 and Make available. Use the bundled development stack with synthetic values. Check the display currency and sample period before comparing offers. Keep personal salary submissions out of console output and screenshots.

```bash
set -eu
make dev
```

Open [the development site](http://localhost:3000). Reserve the published host ports `2525`, `3000`, `3001`, `5432`, `8000`, `8025`, `8080` when running the complete development stack. Use the same Compose project when reading the logs.

```bash
docker compose ps
docker compose logs --tail=60 web api ingest analytics
```

[Deployment guide](docs/guide/en/deployment.md) · [First workflow](docs/guide/en/features.md) · [Developer setup](DEVELOPMENT.md)

## Kubernetes and Helm

<p>
<a href="docs/guide/en/deployment.md#deploy-kubernetes"><img src="docs/guide/badges/helm.svg" alt="Helm" height="28"></a>
</p>

<p align="center"><img src="docs/guide/figures/kubernetes.svg" alt="Shafaf Helm chart and 6 workloads" width="624"></p>

The [shafaf chart](deploy/helm/shafaf/Chart.yaml) describes 6 application components. Inspect its [values](deploy/helm/shafaf/values.yaml) and render a preview before selecting an environment.

```bash
set -eu
umask 077
chart=deploy/helm/shafaf
helm dependency build "$chart" --skip-refresh
helm lint "$chart"
preview=$(mktemp)
helm template shafaf "$chart" --namespace resana > "$preview"
grep '^kind:' "$preview" | sort | uniq -c
printf 'Review %s locally\n' "$preview"
```

| Chart key | Enabled | Replicas | CPU request | Memory request | Autoscaling |
| --- | --- | --- | --- | --- | --- |
| `components.web` | Yes | 3 | 150m | 192Mi | HPA 3–16 |
| `components.api` | Yes | 3 | 250m | 256Mi | HPA 3–20 |
| `components.relay` | Yes | 1 | 50m | 160Mi | Off |
| `components.consumer` | Yes | 1 | 100m | 192Mi | KEDA 1–4 |
| `components.ingest` | Yes | 2 | 100m | 192Mi | KEDA 2–8 |
| `components.analytics` | No | — | 100m | 256Mi | Off |

At the chart minimum, 10 application pods request 1.55 CPU cores and 2,080 MiB of RAM. [Compare replica counts](docs/explore.html?lang=en#kubernetes) in the downloaded guide and export the estimate as JSON.

The table shows requests per replica and the chart’s autoscaling range. A dash means the value is unspecified. KEDA workloads require its operator and event sources.

> [!WARNING]
> Allow capacity for data services, system pods and overlapping replicas during a rollout. Keep cluster credentials and production values out of the checkout.

Inspect ingestion timestamps and the analytics worker if a benchmark is stale. Check the market sample and required coverage before increasing worker replicas. A suppressed small sample should remain suppressed.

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

Compare a local render of the shafaf chart with the Helm provider. Install Python 3.10+, Helm 3 and one of the two supported engines. Pick one command and set the preview Kubernetes version to match your target.

```bash
python3 deploy/cloud/run.py preview tofu --kube-version 1.35.0
python3 deploy/cloud/run.py preview terraform --kube-version 1.35.0
```

The sample chart renders **54 Kubernetes objects** without test hooks. Open the [OpenTofu guide](docs/explore.html?lang=en&engine=tofu#infrastructure) or [Terraform guide](docs/explore.html?lang=en&engine=terraform#infrastructure) in the checkout to compare the JSON counts, then review the plan with the release owner.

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

[Download the release package](https://github.com/resana-ai/shafaf/releases) · [Browse GitHub Packages](https://github.com/orgs/resana-ai/packages)

Before rolling out Shafaf, match the signed container images to the Helm chart and Git commit. The [release guide](docs/releases.md) lists the image paths, checksums and verification commands.

[Follow the release, VM and GitOps instructions](docs/guide/en/deployment.md) · [Explore the interactive guide](docs/explore.html#infrastructure)

## Explore the guides

[![Shafaf interactive manual in dark mode](docs/images/manual-dark.png)](docs/explore.html)

Open `docs/explore.html` from the checkout in your browser. Select a numbered part of the illustration, search for a feature with **Ctrl+K** and follow its links to the relevant API and agent tools. The Markdown editions work directly in the repository.

[English guides](docs/guide/en/index.md) · [Workflow steps](docs/guide/en/agents.md) · [API inventory](docs/guide/en/interfaces.md)

[Docker Compose](docs/guide/en/deployment.md#deploy-docker) · [Helm](docs/guide/en/deployment.md#deploy-kubernetes) · [Ansible](docs/guide/en/deployment.md#deploy-ansible) · [OpenTofu and Terraform](docs/guide/en/deployment.md#deploy-infrastructure) · [Vagrant](docs/guide/en/deployment.md#deploy-vagrant) · [Flux](docs/guide/en/deployment.md#deploy-flux)
