# Power Query (M Language) Scripts

This folder contains **M Language** scripts for connecting directly from **Power BI Desktop** to the **Genesys Cloud API** without any intermediate Python layer.

---

## Available Scripts

| File | Description |
|------|-------------|
| `analytics_conversations.m` | Extracts conversation detail records (call/chat/email history) |
| `queue_observations.m` | Retrieves real-time queue observation metrics |
| `agent_performance.m` | Fetches aggregated agent performance metrics |

---

## How to Use a Script in Power BI Desktop

1. Open **Power BI Desktop**.
2. Click **Transform Data** → **Advanced Editor**.
3. Select all existing text in the editor and replace it with the contents of the `.m` file.
4. Update the parameter values at the top of the script (Client ID, Client Secret, Region, dates).
5. Click **Done**.
6. If prompted about **privacy levels**, select **Organizational** for both the login URL and the API URL.
7. Click **Close & Apply**.

---

## Authentication Setup

All scripts use the **OAuth 2.0 Client Credentials** flow.  
You will need:

- A **Client ID** and **Client Secret** from **Genesys Cloud Admin → Integrations → OAuth**.
- The grant type must be set to **Client Credentials**.

> ⚠️ **Security note:** Do not hard-code credentials in `.m` files that are stored in version control.  
> In production, use **Power BI Parameters** or **Azure Key Vault** references instead.

### Using Power BI Parameters for credentials

1. In Power BI Desktop, go to **Home → Manage Parameters → New Parameter**.
2. Create parameters: `GenesysClientId`, `GenesysClientSecret`, `GenesysRegion`.
3. In the script, replace the hard-coded strings with `GenesysClientId`, `GenesysClientSecret`, and `GenesysRegion`.

---

## Scheduled Refresh on Power BI Service

To enable scheduled refresh in the Power BI Service:

1. Publish the report to the Power BI Service.
2. Go to **Datasets → Settings → Data Source Credentials**.
3. Edit the credentials for the Web data sources (login URL and API URL).
4. Choose **Basic** authentication and enter any non-empty placeholder (the actual auth is handled by the M script via the `Authorization` header).
5. Set up a **Scheduled Refresh** in the dataset settings.

---

## Supported Regions

| Region | Value to use |
|--------|--------------|
| US East | `mypurecloud.com` |
| US West | `usw2.pure.cloud` |
| Canada | `cac1.pure.cloud` |
| EU (Ireland) | `mypurecloud.ie` |
| EU (Frankfurt) | `mypurecloud.de` |
| Asia Pacific (Sydney) | `mypurecloud.com.au` |
| Asia Pacific (Tokyo) | `apne1.pure.cloud` |
| Latin America (São Paulo) | `sae1.pure.cloud` |
