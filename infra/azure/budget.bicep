// Monthly cost budget for the demo resource group, with email alerts.
// Deployed separately because some subscription offers don't support
// budgets; the deploy script treats a failure here as a warning.

targetScope = 'resourceGroup'

@description('Monthly budget in the billing currency.')
@minValue(1)
param amount int = 5

@description('Who gets the alerts. Passed at deploy time; never committed.')
param contactEmail string

@description('First day of the current month (budgets must start on the 1st).')
param startDate string = utcNow('yyyy-MM-01')

resource budget 'Microsoft.Consumption/budgets@2023-05-01' = {
  name: 'fraud-api-demo-monthly'
  properties: {
    category: 'Cost'
    amount: amount
    timeGrain: 'Monthly'
    timePeriod: { startDate: startDate }
    notifications: {
      actualHalf: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        threshold: 50
        thresholdType: 'Actual'
        contactEmails: [ contactEmail ]
      }
      forecastFull: {
        enabled: true
        operator: 'GreaterThanOrEqualTo'
        threshold: 100
        thresholdType: 'Forecasted'
        contactEmails: [ contactEmail ]
      }
    }
  }
}
