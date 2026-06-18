# Labyrinth API Scripts

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![Status](https://img.shields.io/badge/status-unofficial-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)

Small Python utilities for automating selected tasks through the Labyrinth REST API.

> These scripts are unofficial and are not affiliated with or supported by Labyrinth Technology.

---

## Scripts

| Script                          | Purpose                                                        |
| ------------------------------- | -------------------------------------------------------------- |
| `lab-ack-all-alerts.py`         | Close open Labyrinth alerts, optionally filtered by source IP. |
| `lab-extract-darkweb-alerts.py` | Export sensitive data leak alerts to CSV.                      |

---

## Requirements

* Python 3.8+
* `requests`

Install dependencies:

```bash
pip install requests
```

---

## API Documentation

Labyrinth API documentation is available on the Admin Console:

```text
https://<ADMIN_CONSOLE_IP>/api/v1/documentation
```

---

## Authentication

The scripts use Bearer Token authentication.

Generate an API token according to the official Labyrinth documentation:

https://kb.labyrinth.tech/mod/page/view.php?id=192&forceview=1

Use the token as a command-line argument:

```bash
--token <API_TOKEN>
```

Or, where supported, as an environment variable:

```bash
export API_TOKEN=<API_TOKEN>
```

---

## Security Notes

* Do not commit API tokens to Git.
* Prefer environment variables for sensitive values.
* Use `--insecure` or `--no-verify-tls` only in trusted lab environments.
* Review actions with dry-run mode before modifying alerts.

---

## 1. Close Open Alerts

### Script

```text
lab-ack-all-alerts.py
```

### Description

Closes open Labyrinth alerts by setting their status to `closed` and adding the comment:

```text
autoclose
```

### Basic Usage

```bash
python3 lab-ack-all-alerts.py \
  --url https://labyrinth-admin.example.local \
  --token <API_TOKEN>
```

### Dry Run

```bash
python3 lab-ack-all-alerts.py \
  --url https://labyrinth-admin.example.local \
  --token <API_TOKEN> \
  --dry-run
```

### Filter by Source IP

```bash
python3 lab-ack-all-alerts.py \
  --url https://labyrinth-admin.example.local \
  --token <API_TOKEN> \
  --source-ip 192.168.1.10
```

### Options

| Option        | Description                                     |
| ------------- | ----------------------------------------------- |
| `--url`       | Labyrinth Admin Console URL.                    |
| `--token`     | API Bearer token.                               |
| `--page-size` | Number of alerts fetched per page.              |
| `--source-ip` | Close alerts only from the specified source IP. |
| `--dry-run`   | Print actions without modifying alerts.         |
| `--insecure`  | Disable TLS certificate validation.             |
| `--sleep`     | Delay between PATCH requests.                   |

---

## 2. Export Dark Web Alerts

### Script

```text
lab-extract-darkweb-alerts.py
```

### Description

Exports alerts with the following reason:

```text
Sensitive data leak detected
```

The output is written to a CSV file with these columns:

```csv
user,password,type
```

### Basic Usage

```bash
python3 lab-extract-darkweb-alerts.py \
  --base-url https://labyrinth-admin.example.local \
  --token <API_TOKEN>
```

### Using Environment Variables

```bash
export API_TOKEN=<API_TOKEN>

python3 lab-extract-darkweb-alerts.py \
  --base-url https://labyrinth-admin.example.local
```

### Custom Output File

```bash
python3 lab-extract-darkweb-alerts.py \
  --base-url https://labyrinth-admin.example.local \
  --token <API_TOKEN> \
  --out sensitive_leaks.csv
```

### Options

| Option            | Description                                                                       |
| ----------------- | --------------------------------------------------------------------------------- |
| `--base-url`      | Labyrinth Admin Console URL.                                                      |
| `--token`         | API Bearer token. Can also be set using `API_TOKEN`.                              |
| `--tenant-id`     | Tenant ID. Optional if only one tenant exists. Can also be set using `TENANT_ID`. |
| `--size`          | Alerts per page.                                                                  |
| `--page-start`    | Starting page number. Use `0` if the API is zero-based.                           |
| `--out`           | Output CSV filename.                                                              |
| `--timeout`       | HTTP timeout in seconds.                                                          |
| `--no-verify-tls` | Disable TLS certificate verification.                                             |

### Output Example

```csv
user,password,type
john@example.com,password123,email
admin,secret123,credential
```

---

## Recommended Repository Structure

```text
.
├── lab-ack-all-alerts.py
├── lab-extract-darkweb-alerts.py
├── requirements.txt
├── README.md
└── LICENSE
```

### `requirements.txt`

```text
requests
```

---

## License

MIT License
