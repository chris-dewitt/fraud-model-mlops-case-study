# Running on Microsoft Azure

An optional add-on that deploys the scoring API to **Azure Container Apps** on the consumption plan. It's built for a student or free-credit subscription: idle cost is zero, every resource is defined in Bicep, there are no stored cloud secrets, and one command tears it all down.

```mermaid
flowchart LR
    dev[GitHub Actions ci<br/>publish job, after tests] -->|push + provenance| ghcr[(GHCR<br/>public image)]
    gh[GitHub Actions<br/>azure workflow] -->|OIDC token, no secret| entra[Entra ID<br/>federated credential]
    entra -->|Contributor on one resource group| rg
    subgraph rg[Resource group rg-fraud-api-demo]
      env[Container Apps environment] --> app[Container App fraud-api<br/>0-3 replicas, 0.25 vCPU]
      budget[Budget alert<br/>$5 / month]
      law[(Log Analytics<br/>optional, 0.1 GB/day cap)]
    end
    ghcr -->|pull by digest| app
    user[Caller] -->|HTTPS only, optional IP allow-list| app
```

## What it costs

| Resource | Pricing | Expected cost for a demo |
|---|---|---|
| Container App (consumption) | Each subscription gets a free monthly grant of 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests | **\$0.** With `minReplicas: 0` an idle app uses nothing. One replica (0.25 vCPU, 0.5 GiB) running nonstop would need 648,000 vCPU-s and 1,296,000 GiB-s a month, so scale-to-zero is what keeps it free. |
| Container Apps environment | No charge on the consumption plan | \$0 |
| Container registry | GHCR public images are free | \$0. Azure Container Registry Basic would cost about \$5 a month, which is why it isn't used. |
| Log Analytics (off by default) | First 5 GB a month free per billing account | \$0. The 0.1 GB daily cap limits ingestion to ~3 GB a month. |
| Budget | Free | \$0 |
| Redis | Not deployed | \$0. Azure Cache for Redis has no free tier. The API is built to score with a default profile when the feature store is absent (technical spec, 3.6), so the Azure demo shows that path. |

**FinOps controls built in**

- `minReplicas: 0`: no traffic, no compute.
- `maxReplicas: 3`: a cap on worst-case spend, enforced by the platform.
- The smallest container size (0.25 vCPU / 0.5 GiB).
- A daily Log Analytics cap when logging is on.
- A budget that emails you at 50% of actual and 100% of forecast spend.
- Tags (`project`, `environment`, `managedBy`) for filtering cost reports.
- One-command teardown, which you should run when the demo is over.

## Security

| Control | How |
|---|---|
| No cloud secrets in GitHub | OIDC federation. GitHub issues a short-lived token per job; Azure trusts only tokens for this repository's `azure` environment. Nothing to leak or rotate. |
| Least privilege | The deployer identity has **Contributor on one resource group**. It can't touch the rest of the subscription, register providers or create role assignments. |
| Human gate | The `azure` GitHub environment can require your approval before any deploy or teardown runs. |
| HTTPS only | The platform terminates TLS; `allowInsecure: false` redirects plain HTTP. |
| Optional caller allow-list | `allowedCidr` limits ingress to one IP range (for example, your own address while presenting). |
| No CORS | No CORS policy is configured, so browsers on other sites can't call the API. |
| Immutable images | Deploys require `image@sha256:…`. Tags are refused by the script and the workflow, so Azure runs exactly the bytes CI built. |
| Supply-chain provenance | CI's publish job runs only after the quality and e2e jobs pass on the same commit, then attaches a signed SLSA provenance attestation. Verify with `gh attestation verify`. |
| No registry credentials | The image is public, so the app stores no pull secret. |
| Injection-safe workflow | Workflow inputs reach the shell as environment variables and are checked against strict patterns before use. |
| No keys in templates | Log Analytics is wired up through diagnostic settings, so no workspace shared key appears in the template or deployment history. |
| App-level controls carry over | Non-root image, strict input validation, no `/docs` or `/openapi.json`, request bodies never logged. The smoke test checks the last two over the internet. |

**Not covered here** (things to add for real traffic): authentication for callers (Container Apps built-in auth or API Management), rate limiting (API Management or Front Door with WAF), a private environment on a virtual network, and Key Vault for any real secrets. Each of these has a cost, which is why they're left out of a free demo.

## Option A: deploy from your machine

Prerequisites: the [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) and `az login`.

1. **Get an image digest.** Every push to `main` that passes CI publishes an image. Open the latest green **ci** run on `main` (or start one with Actions → ci → Run workflow on `main`) and copy the `ghcr.io/…@sha256:…` reference from the publish job's summary. If the package page shows it as private, set it to public under the package's settings.

2. **Deploy.** Setting `BUDGET_EMAIL` is strongly recommended. It stays on your machine and is never committed.

   ```bash
   IMAGE='ghcr.io/<owner>/<repo>/fraud-api@sha256:<digest>' \
   BUDGET_EMAIL='you@example.com' \
   ./infra/azure/deploy.sh
   ```

   To restrict access to your own IP while you present:

   ```bash
   ALLOWED_CIDR="$(curl -s https://api.ipify.org)/32" IMAGE='…' ./infra/azure/deploy.sh
   ```

3. **Test it.**

   ```bash
   ./scripts/azure_smoke.sh https://fraud-api.<id>.<region>.azurecontainerapps.io
   ```

   The first request after an idle period takes a few seconds: that's scale-from-zero, the trade-off for paying nothing while idle.

4. **Tear down.**

   ```bash
   ./infra/azure/teardown.sh
   ```

## Option B: deploy from GitHub Actions (no secrets)

1. **One-time trust setup** (needs Owner or User Access Administrator on the subscription, which a student subscription's owner has):

   ```bash
   REPO=<owner>/<repo> ./infra/azure/setup_github_oidc.sh
   ```

2. In GitHub: **Settings → Environments → New environment** named `azure`. Optionally add yourself as a required reviewer. Then add the four **variables** the script printed (`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`). They're identifiers, not secrets.

3. **Deploy:** Actions → azure → Run workflow → `deploy`, and paste the image digest. The job deploys the Bicep template and runs the HTTPS smoke test.

4. **Tear down:** run the same workflow with `teardown`. It deploys an empty template in *Complete* mode, which deletes every resource in the group but keeps the group and the deployer's role assignment for next time.

To remove the trust entirely: `az ad app delete --id <AZURE_CLIENT_ID>`, then `./infra/azure/teardown.sh`.

## Canary and blue-green with revisions

The app runs in `Multiple` revision mode, so two model versions can serve side by side. This is the Azure version of the 10% canary in the promotion decision:

```bash
# Deploy the challenger as a new revision (it takes 100% by default; pin traffic first)
az containerapp ingress traffic set -g rg-fraud-api-demo -n fraud-api \
  --revision-weight <champion-revision>=100
az containerapp update -g rg-fraud-api-demo -n fraud-api \
  --image ghcr.io/<owner>/<repo>/fraud-api@sha256:<challenger> \
  --set-env-vars MODEL_VERSION=v2

# Canary: 10% to the challenger
az containerapp ingress traffic set -g rg-fraud-api-demo -n fraud-api \
  --revision-weight <champion-revision>=90 <challenger-revision>=10

# Promote, or roll back instantly by moving the weight back
az containerapp ingress traffic set -g rg-fraud-api-demo -n fraud-api \
  --revision-weight <challenger-revision>=100

az containerapp revision list -g rg-fraud-api-demo -n fraud-api -o table
```

Idle revisions scale to zero, so keeping the old version around for instant rollback costs nothing.

## Checking cost afterwards

Charges show up in Cost Management with a delay of up to about a day.

```bash
az consumption usage list --start-date "$(date +%Y-%m-01)" --end-date "$(date +%F)" \
  --query "[?contains(instanceId, 'rg-fraud-api-demo')].{resource:instanceName, cost:pretaxCost}" -o table
```

Or check the portal: **Cost Management → Cost analysis**, filtered by tag `project = fraud-model-mlops-case-study`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `RequestDisallowedByAzure` or a region policy error | Student subscriptions allow only some regions. Retry with `LOCATION=eastus2`, `westus2` or `centralus`. |
| `MissingSubscriptionRegistration` | Run `az provider register --namespace Microsoft.App --wait` (the scripts do this). |
| Image pull fails | Make the GHCR package public, and check that the reference includes `@sha256:`. |
| Budget step prints a warning | Some subscription offers don't support budgets through the API. Create one in Cost Management → Budgets. |
| First request is slow | Cold start from zero replicas: expected, and the reason the demo is free. |
| GitHub login fails with `AADSTS70021` | The federated credential's subject must match `repo:<owner>/<repo>:environment:azure` exactly, and the job must use the `azure` environment. |
