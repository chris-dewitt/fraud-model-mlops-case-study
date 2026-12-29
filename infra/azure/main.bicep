// Fraud API on Azure Container Apps (consumption plan).
//
// Cost: scales to zero, so an idle demo uses none of the plan's monthly free
// grant (180,000 vCPU-s, 360,000 GiB-s, 2M requests per subscription). Light
// demo traffic stays inside it. Log Analytics is off by default; when on, a
// daily cap bounds ingestion.
//
// Security: HTTPS-only ingress (TLS terminated by the platform), optional IP
// allow-list, no CORS, no registry credentials (public image pinned by digest),
// no secrets in the template, non-root image.

targetScope = 'resourceGroup'

@description('Region. Defaults to the resource group location.')
param location string = resourceGroup().location

@description('Base name for all resources.')
@minLength(3)
@maxLength(20)
param appName string = 'fraud-api'

@description('Container image. Pin by digest: ghcr.io/<owner>/<repo>/fraud-api@sha256:<digest>')
param image string

@description('Reported in /health and metrics.')
param modelVersion string = 'v1'

@description('Decline threshold on the fraud probability (see docs/technical-spec.md, 6.7).')
param declineThreshold string = '0.5'

@description('Optional CIDR allowed to call the API, e.g. your public IP as 203.0.113.7/32. Empty = open to the internet.')
param allowedCidr string = ''

@description('Upper bound on replicas: also an upper bound on cost.')
@minValue(1)
@maxValue(10)
param maxReplicas int = 3

@description('Send console and system logs to Log Analytics (5 GB/month free per billing account; capped daily below).')
param enableLogAnalytics bool = false

var tags = {
  project: 'fraud-model-mlops-case-study'
  environment: 'demo'
  managedBy: 'bicep'
}

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = if (enableLogAnalytics) {
  name: '${appName}-logs'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.1') } // hard stop: at most ~3 GB/month
  }
}

// API 2026-07-01 is the first that can set environmentMode. Without it, Azure
// now creates an Express environment, which rejects Multiple revision mode.
// Bicep may warn that types for this version are unavailable; that is expected.
#disable-next-line BCP081
resource env 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: '${appName}-env'
  location: location
  tags: tags
  properties: {
    // Consumption profile only: serverless billing, scales to zero, no dedicated compute.
    environmentMode: 'WorkloadProfiles'
    workloadProfiles: [
      { name: 'Consumption', workloadProfileType: 'Consumption' }
    ]
    // 'azure-monitor' routes logs through diagnostic settings (below), so no
    // workspace shared key ever appears in the template or deployment history.
    // When logging is off, no log configuration at all: nothing is collected or billed.
    appLogsConfiguration: enableLogAnalytics ? { destination: 'azure-monitor' } : null
  }
}

resource envDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (enableLogAnalytics) {
  name: 'to-log-analytics'
  scope: env
  properties: {
    workspaceId: logs.id
    logs: [
      { category: 'ContainerAppConsoleLogs', enabled: true }
      { category: 'ContainerAppSystemLogs', enabled: true }
    ]
  }
}

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: appName
  location: location
  tags: tags
  properties: {
    managedEnvironmentId: env.id
    configuration: {
      // Multiple revisions can be active at once, which enables canary and
      // blue-green traffic splits between model versions (docs/azure.md).
      activeRevisionsMode: 'Multiple'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'http'
        allowInsecure: false // plain HTTP is redirected to HTTPS
        traffic: [
          { latestRevision: true, weight: 100 }
        ]
        ipSecurityRestrictions: empty(allowedCidr) ? [] : [
          {
            name: 'allow-listed-caller'
            ipAddressRange: allowedCidr
            action: 'Allow'
          }
        ]
      }
    }
    template: {
      containers: [
        {
          name: 'api'
          image: image
          resources: {
            cpu: json('0.25') // smallest consumption size
            memory: '0.5Gi'
          }
          env: [
            { name: 'MODEL_VERSION', value: modelVersion }
            { name: 'DECLINE_THRESHOLD', value: declineThreshold }
          ]
          probes: [
            {
              type: 'Startup'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 5
              failureThreshold: 30
            }
            {
              type: 'Readiness'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 10
              timeoutSeconds: 2
              failureThreshold: 3
            }
            {
              type: 'Liveness'
              httpGet: { path: '/health', port: 8000 }
              periodSeconds: 15
              timeoutSeconds: 2
              failureThreshold: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0 // scale to zero: no traffic, no charge
        maxReplicas: maxReplicas
        rules: [
          {
            name: 'http-concurrency'
            http: { metadata: { concurrentRequests: '50' } }
          }
        ]
      }
    }
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'
output appName string = app.name
