# Configuration

This folder contains configuration files for the Genesys Cloud → Power BI integration.

## Files

| File | Description |
|------|-------------|
| `config.example.json` | Template configuration – copy to `config.json` and fill in your values |
| `config.json` | **Your local configuration (gitignored – never commit this file!)** |

## Quick Start

```bash
cp config/config.example.json config/config.json
# Open config/config.json and fill in your credentials
```

## Configuration Reference

### `genesys_cloud`

| Key | Description | Example |
|-----|-------------|---------|
| `client_id` | OAuth 2.0 Client ID | `"abc123"` |
| `client_secret` | OAuth 2.0 Client Secret | `"secret"` |
| `region` | Genesys Cloud region base URL | `"mypurecloud.com"` |
| `timeout_seconds` | HTTP request timeout | `30` |

### `extraction`

| Key | Description | Default |
|-----|-------------|---------|
| `default_lookback_hours` | Hours to look back when no date range is specified | `24` |
| `page_size` | Records per API page (max 100) | `100` |
| `granularity` | ISO 8601 aggregation granularity | `"PT30M"` |
| `media_types` | Media types to include | all types |
| `queue_ids` | Queue IDs to filter (empty = all queues) | `[]` |
| `user_ids` | User IDs to filter (empty = all agents) | `[]` |

### `output`

| Key | Description |
|-----|-------------|
| `format` | Output format (`csv`) |
| `directory` | Output directory path |
| `encoding` | File encoding (`utf-8-sig` for Excel-compatible UTF-8) |
| `files` | File name templates per data type |
