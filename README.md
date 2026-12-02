# Infrix

[中文 README](README.zh-CN.md) · [Rocky Linux Installation](docs/INSTALL_VM.md) · [Manual Deployment](docs/MANUAL_DEPLOYMENT.md)

Infrix is a self-hosted Enterprise IT Asset Management (ITAM) and data center rack visualization platform built with Django and Vue 3. It brings hardware lifecycles, visual rack planning, warranty & repair operations, software licenses, spare parts, inventory audits, and access governance into one bilingual (`en-US` / `zh-CN`) workbench.

![Infrix Dashboard](docs/images/dashboard.jpg)

## Key Capabilities

- **Operations Workbench & Notifications**: Unified dashboard KPI strip with device-type drilldown, actionable attention views (open faults, warranty & license expirations, low spare stock, overdue inventory), and a real-time notification drawer.
- **Asset Ledger & Custom Reporting**: Full asset lifecycle management, batch operations, 4-tab asset detail drawer (with rack jump and quick fault reporting), QR code label printing, custom field sets & tags, and an interactive Custom Report Builder supporting field selection, CSV/Excel export, and saved templates.
- **Locations & Visual Rack View**: Multi-level Data Center / Room / Rack hierarchy, interactive U-slot elevation with mini capacity bars, contiguous free-slot matcher, installed device filter, Room Overview Matrix mode, and poster export (A4 print, PNG/SVG with live preview).
- **Repairs, Warranties & Cost Analytics**: Fault ticket workflow, warranty expiry monitoring, batch warranty renewal, and repair cost breakdown.
- **Software Licenses & Spare Parts**: Seat allocation and expiration alerts, spare part stock ledger, inbound/outbound records, and low-stock thresholds.
- **Inventory Audit Center**: Scoped inventory task creation (by location, department, or category), live verification progress, discrepancy reconciliation, and completion reports.
- **Organization, People & Access Control**: Users, departments, people directory with per-person asset views and one-click offboarding handoff, preset RBAC roles, fine-grained data scopes, and LDAP / Active Directory integration with live connection diagnostics.
- **System Administration & Maintenance**: System parameters, custom branding (display name, logos, favicon), SMTP configuration with daily email digest and delivery logs, searchable/exportable audit logs, system readiness checks, web-driven backup & restore, and controlled system reset.

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.11+, Django 5.2, Django REST Framework, `drf-spectacular`, `ldap3`, `openpyxl`, Gunicorn |
| **Frontend** | Node.js 22 / 24+, Vue 3, TypeScript, Vite 6, Element Plus, Vue Router, `vue-i18n`, `qrcode` |
| **Database** | MariaDB (production) · SQLite (local development) |
| **Deployment** | Rocky Linux 9.x automated installer, Nginx, systemd, release verification & backup tooling |

## Project Structure

```text
.
├── backend/              # Django REST API, management commands, and migrations
├── frontend/             # Vue 3 + TypeScript + Element Plus web application
├── deploy/               # Rocky Linux 9 installer, env template, doctor & release verifier
├── docs/                 # English and Chinese installation, workflow, and manual deployment guides
├── scripts/              # Production config checker and release packaging utilities
└── deploy-to-remote.sh   # Remote SSH synchronization and installation helper
```

## Local Development

### Prerequisites

- Python 3.11+
- Node.js 22+ (or 24+) and npm

### 1. Start the backend (SQLite by default)

```bash
cd backend
./setup.sh                  # Creates .venv, installs dependencies, migrates DB, seeds preset data
./run.sh createsuperuser    # Create a local administrator account (first run only)
./run.sh runserver          # Starts API server at http://127.0.0.1:8000
```

> See [backend/.env.example](backend/.env.example) for optional development environment variables.

### 2. Start the frontend

```bash
cd frontend
npm install
npm run dev                 # Starts Vite dev server at http://localhost:5173 (proxies /api -> :8000)
```

To typecheck and build production assets:

```bash
npm --prefix frontend run build
```

## Production Deployment

The supported automatic installation target is **Rocky Linux 9.x**. From the project root or an extracted release package, run:

```bash
sudo bash deploy/install.sh
```

On a new host, the installer prompts for the access address, database mode, and HTTPS mode, saves the production configuration, and guides you through creating the first administrator. On an existing host, re-running the same command reuses the configuration and performs an in-place upgrade.

### Using a prebuilt release package

```bash
mkdir /tmp/infrix-release
tar -xzf infrix-release.tar.gz -C /tmp/infrix-release
cd /tmp/infrix-release
sudo bash deploy/install.sh
```

### Remote deployment helper

To synchronize source to a remote sudo-capable host:

```bash
./deploy-to-remote.sh <ssh-target>
```

The remote helper supports `--config /absolute/server/path` and `--non-interactive`. Review the installation guide before running it against a production host.

## Post-Deployment Verification

After installing with the supplied installer, run the read-only acceptance check:

```bash
sudo env BASE_URL=https://<hostname> bash deploy/verify-release.sh
```

It validates production security settings, Django checks and migrations, core tables, rack U-position integrity, static assets, API responses, frontend routes, and the Nginx entry point. You can also run the entry-point diagnosis separately:

```bash
bash deploy/doctor.sh https://<hostname>
```

## Documentation

| Topic | English | 中文 |
| --- | --- | --- |
| Rocky Linux 9 automatic installation & upgrade | [INSTALL_VM.md](docs/INSTALL_VM.md) | [DEPLOYMENT.zh-CN.md](docs/DEPLOYMENT.zh-CN.md) |
| Local MariaDB backup & restore | [Local Backup & Restore](docs/INSTALL_VM.md#local-backup--restore) | [本机备份与恢复](docs/DEPLOYMENT.zh-CN.md#本机备份与恢复) |
| Installer workflow, recovery, release packages & HTTPS | [INSTALLER_WORKFLOW.md](docs/INSTALLER_WORKFLOW.md) | [INSTALLER_WORKFLOW.zh-CN.md](docs/INSTALLER_WORKFLOW.zh-CN.md) |
| Manual deployment for other Linux distributions | [MANUAL_DEPLOYMENT.md](docs/MANUAL_DEPLOYMENT.md) | [MANUAL_DEPLOYMENT.zh-CN.md](docs/MANUAL_DEPLOYMENT.zh-CN.md) |
| Production environment template | [deploy/infrix.env.example](deploy/infrix.env.example) | [deploy/infrix.env.example](deploy/infrix.env.example) |
