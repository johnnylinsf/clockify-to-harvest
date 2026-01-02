# Clockify to Harvest Migration Tool

A Python tool to migrate your time tracking data from [Clockify](https://clockify.me) to [Harvest](https://getharvest.com).

## Features

- Migrate clients, projects, and time entries
- Preserve billable/non-billable status
- Transfer project hourly rates
- Correct timezone conversion (Clockify stores in UTC)
- Auto-categorize time entries into tasks based on description patterns
- Dry-run mode to preview changes before migration
- Export Clockify data to JSON for backup

## Installation

1. Clone this repository:
   ```bash
   git clone https://github.com/johnnylinsf/clockify-to-harvest.git
   cd clockify-to-harvest
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Copy the environment template and add your credentials:
   ```bash
   cp .env.example .env
   ```

4. Edit `.env` with your API credentials (see [Configuration](#configuration))

## Configuration

### Clockify Credentials

1. Get your API key from [Clockify Settings](https://app.clockify.me/user/settings)
2. Get your Workspace ID from the URL when viewing your workspace (e.g., `https://app.clockify.me/workspaces/YOUR_WORKSPACE_ID/settings`)

### Harvest Credentials

1. Create a personal access token at [Harvest Developers](https://id.getharvest.com/developers)
2. Note your Account ID (shown when creating the token)

### Timezone

The tool converts Clockify's UTC timestamps to your local timezone. Set `TARGET_TIMEZONE` in `.env`:

```bash
TARGET_TIMEZONE=America/Los_Angeles  # Pacific Time
TARGET_TIMEZONE=America/New_York     # Eastern Time
TARGET_TIMEZONE=Europe/London        # UK Time
```

## Usage

### Basic Migration

Run a dry-run first to preview changes:
```bash
python migrate.py --dry-run
```

Run the actual migration:
```bash
python migrate.py
```

### With Default Task

If your Clockify entries don't have tasks assigned, specify a default:
```bash
python migrate.py --default-task "Work"
```

### Export Only

Export Clockify data to JSON without migrating:
```bash
python migrate.py --export-only
```

### Import from Export

Import from a previously exported JSON file:
```bash
python migrate.py --import-from clockify_export_20250101_120000.json
```

## Task Categorization

After migration, you can auto-categorize time entries based on their descriptions:

Preview categorization:
```bash
python categorize_tasks.py --dry-run
```

Apply categorization:
```bash
python categorize_tasks.py
```

Analyze descriptions only:
```bash
python categorize_tasks.py --analyze-only
```

### Default Task Categories

The tool creates and assigns these tasks based on description patterns:

| Task | Patterns |
|------|----------|
| Support | "support", "intercom" |
| Development | "working", "build", "implement", "feature" |
| Bug Fixes | "bug", "debug", "fix", "urgent" |
| Tickets | "ticket", "trello", "asana" |
| QA/Testing | "qa", "testing" |
| Integrations | "stripe", "api", "webhook", "zapier" |
| Meetings | "call", "meeting", "sync", "1:1" |
| UI/Design | "ui", "design", "homepage", "responsive" |
| Deployment | "deploy", "release", "production" |
| Planning | "scoping", "planning", "phase" |
| Documentation | "doc", "guide", "help docs" |

## Project Structure

```
clockify-to-harvest/
├── migrate.py           # Main migration script
├── categorize_tasks.py  # Task categorization tool
├── clockify_client.py   # Clockify API client
├── harvest_client.py    # Harvest API client
├── requirements.txt     # Python dependencies
├── .env.example         # Environment template
└── README.md           # This file
```

## API Rate Limits

- **Clockify**: 10 requests per second
- **Harvest**: 100 requests per 15 seconds

The tool handles pagination automatically but doesn't implement rate limiting. For large migrations, you may need to add delays.

## Troubleshooting

### "Project has no client mapping"

Clockify allows projects without clients, but Harvest requires a client. Use `--default-client`:
```bash
python migrate.py --default-client "My Company"
```

### Timezone Issues

If times appear wrong in Harvest, check your `TARGET_TIMEZONE` setting matches your Harvest account timezone.

### Duplicate Entries

The migration script skips existing clients and projects but creates new time entries. If you need to re-run, delete entries in Harvest first.

## License

MIT License - feel free to use and modify.

## Contributing

Pull requests welcome! Please open an issue first to discuss major changes.
