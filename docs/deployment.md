# Production Deployment Guide

This document provides technical instructions for the deployment of the Multi-Source Chatbot to the provided assessment server.
## 1. Deployment Walkthrough (Step-by-Step)

To deploy or update the application on the production server, follow these steps from your local machine:

### Step A: Sync Files to Server
Use `scp` to upload the entire project structure. Ensure you include the critical `passenger_wsgi.py` file:

```powershell
# Upload full project structure
scp -P 19983 -r apps templates static config manage.py passenger_wsgi.py requirements.txt sarfras1usr@sarfras.testme.es:~/public_html/

# Upload environment config
scp -P 19983 .env.production sarfras1usr@sarfras.testme.es:~/public_html/.env
```

### Step B: The Passenger Gateway
The most critical file for this deployment is **`passenger_wsgi.py`**. It tells the server how to find the Django application. If the site shows a 500 error, ensure this file is in the root and that the `sys.path` matches the server's path:
```python
sys.path.insert(0, '/home/sarfras1usr/public_html')
```

### Step C: Install Dependencies (Server-side)
Ensure you use the python executable from your virtual environment:
```bash
cd ~/public_html
python -m pip install -r requirements.txt
```

### Step D: Initialize Database and Assets
Run migrations and collect static files for the Admin UI:
```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

### Step E: Run Automated Data Pipeline
Trigger the full reset, seeding, and ingestion process:
```bash
python manage.py run_pipeline
```

### Step F: Restart Application
Force Phusion Passenger to reload the app:
```bash
touch tmp/restart.txt
```

## 2. Environment Configuration
The production environment uses a `.env` file located in `~/public_html/`. For this assignment, the following critical settings are enforced:

```ini
DEBUG=False
ALLOWED_HOSTS=sarfras.testme.es,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://sarfras.testme.es,http://sarfras.testme.es

# MySQL Production Database
USE_MYSQL=True
DB_NAME=sarfras_dbs
DB_USER=sarfras_usr
DB_HOST=localhost
```

## 3. Static File Handling (WhiteNoise)
To ensure the Django Admin and Chat UI are properly styled in production without complex server-side Apache configuration, the project uses **WhiteNoise**.

- **Middleware Config**: `whitenoise.middleware.WhiteNoiseMiddleware` is placed immediately after `SecurityMiddleware` in `config/settings.py`.
- **Manifest Storage**: Uses `CompressedManifestStaticFilesStorage` to handle versioning and compression.
- **Fail-safe Strategy**: A symbolic link `static -> staticfiles` is maintained in `public_html` as a fallback, ensuring that even if the web server bypasses Django for certain static paths, the files remain accessible.
- **Command**: `python manage.py collectstatic --noinput`

## 4. RAG Pipeline Initialization
The ingestion pipeline for the **Makita Catalogue (Source 1)** and **YouTube Knowledge Base (Source 2)** must be initialized on the server using:
```bash
# 1. Apply schema
python manage.py migrate

# 2. Run automated pipeline (Reset → Seed → Ingest → Embed)
python manage.py run_pipeline

### 5. Test Credentials (RBAC Verification)
The following credentials have been pre-configured on the live deployment server to verify the 3x3 RBAC matrix:
- **User 1**: `user1` / `inavan123` (Access: Makita + YouTube)
- **User 2**: `user2` / `inavan123` (Access: Makita + Video Search*)
- **User 3**: `user3` / `inavan123` (Access: YouTube + Video Search*)

*\*Note: Video Search is configured as a Source object to demonstrate RBAC filtering logic; however, frame-level ingestion for Source 3 is currently out of scope for this prototype.*
```

## 5. Observability & Logging
As per the core functional requirements, all chatbot results and security events are logged to the filesystem on the server:
- **RAG Audit Log**: `~/public_html/logs/rag_audit.log` (Tracks queries, retrieved chunks, and LLM responses).
- **Security Audit Log**: `~/public_html/logs/security_audit.log` (Tracks RBAC enforcement and access denials).

## 6. Shared Hosting Notes (Phusion Passenger)
The application is hosted via Phusion Passenger on Ubuntu 22.04 (A2Hosting/InAppsrv). 

- **Debugging Maturity Note**: During deployment, alternative routing via `.htaccess` was tested but ultimately removed due to server-level directory restrictions. The current **WhiteNoise + Passenger** configuration was chosen for its robustness and independence from server-side Apache overrides.
- **Restart Procedure**: Any changes to code or environment variables require a restart:
  `touch ~/public_html/tmp/restart.txt`
- **WSGI Entry Point**: Managed via `passenger_wsgi.py`, which manually injects the `public_html` path into the system path to ensure the `config` module is discoverable.

## 7. Assumptions & Trade-offs
- **LLM Provider**: The production deployment is configured to use **OpenRouter (Llama 3.1 8B)** as the inference engine.
- **Vector Store**: ChromaDB is running in persistent local mode within the `data/vectorstore` directory.
