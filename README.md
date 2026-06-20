# WhatsApp HIMS Middleware

Standalone WhatsApp integration middleware for Bahmni/OpenMRS-compatible patient communication flows.

## Local Development

### Prerequisites

- Python 3.11+
- Docker and Docker Compose
- Redis 7+
- MySQL 8+
- Git

### Setup Steps

1. Clone repository:

```bash
git clone <your-repo-url> whatsapp-hims
cd whatsapp-hims
```

2. Create environment file:

```bash
cp .env.example .env
```

3. Fill all values in .env.

4. Start local stack:

```bash
docker compose up --build
```

5. Run migrations:

```bash
alembic upgrade head
```

6. Seed departments, doctors, and slots:

```bash
python scripts/seed_data.py
```

7. Run API server directly (optional non-docker local run):

```bash
uvicorn app.main:app --reload
```

8. Run tests:

```bash
pytest tests/
```

## WATI Setup

1. In WATI dashboard, configure webhook URL as:

```text
https://yourdomain.com/webhook/wati
```

2. Set verify token in WATI dashboard to match WEBHOOK_VERIFY_TOKEN in your .env.

3. Generate or copy your API token from WATI dashboard and set WATI_ACCESS_TOKEN.

4. Set WATI API endpoint in .env as WATI_API_ENDPOINT.

## GCP VM Deployment

1. Connect VS Code to GCP VM over SSH.

2. Install Docker and Docker Compose on Ubuntu VM:

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-plugin
sudo usermod -aG docker $USER
```

3. Clone repository on VM:

```bash
git clone <your-repo-url> whatsapp-hims
cd whatsapp-hims
```

4. Create and configure .env on VM:

```bash
cp .env.example .env
nano .env
```

5. Run production stack:

```bash
docker-compose -f docker-compose.prod.yml up -d
```

6. Configure Nginx reverse proxy and SSL certificates.

7. Point WATI webhook URL to your public domain:

```text
https://yourdomain.com/webhook/wati
```

## Environment Variables Reference

| Variable | Description | Example |
|---|---|---|
| WATI_API_ENDPOINT | Base WATI API URL | https://live-mt-server.wati.io |
| WATI_ACCESS_TOKEN | WATI bearer token | your_wati_token |
| WEBHOOK_VERIFY_TOKEN | Token for webhook verification | webhook_secret |
| REDIS_HOST | Redis host | redis |
| REDIS_PORT | Redis port | 6379 |
| REDIS_PASSWORD | Redis password | redis_password |
| MYSQL_HOST | MySQL host | mysql |
| MYSQL_PORT | MySQL port | 3306 |
| MYSQL_USER | MySQL username | hims_user |
| MYSQL_PASSWORD | MySQL password | hims_password |
| MYSQL_DB | MySQL database name | whatsapp_hims |
| APP_ENV | Runtime environment | development |
| LOG_LEVEL | Logging level | INFO |
| HOSPITAL_NAME | Hospital display name | BluAd Hospital |

## API Reference

### Webhook Endpoints

- GET /webhook/wati
  - Query parameters:
    - hub.verify_token
    - hub.challenge
  - Success response:
    - HTTP 200 with challenge text
  - Failure response:
    - HTTP 403

Example request:

```text
GET /webhook/wati?hub.verify_token=webhook_secret&hub.challenge=12345
```

- POST /webhook/wati
  - Handles text message, interactive button reply, and status update payloads
  - Always responds with HTTP 200 to prevent WATI retry storms

Example text payload:

```json
{
  "id": "msg_id_123",
  "waId": "917396459358",
  "timestamp": "1714276800",
  "type": "text",
  "text": {
    "body": "Hello"
  },
  "senderName": "Vikas"
}
```

Example interactive payload:

```json
{
  "id": "msg_id_124",
  "waId": "917396459358",
  "timestamp": "1714276900",
  "type": "interactive",
  "interactive": {
    "type": "button_reply",
    "button_reply": {
      "id": "btn_1",
      "title": "Confirm"
    }
  }
}
```

Example status payload:

```json
{
  "id": "msg_id_123",
  "status": "delivered",
  "timestamp": "1714276850"
}
```

### Internal Endpoints

- GET /internal/health
  - Returns Redis/MySQL dependency health.

- POST /internal/send/appointment-confirmation

Request example:

```json
{
  "phone": "917396459358",
  "name": "Vikas",
  "hospital": "BluAd Hospital",
  "datetime": "2026-04-28 10:00 AM",
  "doctor": "Dr. Arjun Menon",
  "dept": "Orthopaedics",
  "apt_id": "77"
}
```

- POST /internal/send/discharge-summary

Request example:

```json
{
  "phone": "917396459358",
  "name": "Vikas",
  "hospital": "BluAd Hospital",
  "discharge_date": "2026-04-30",
  "doctor": "Dr. Arjun Menon",
  "dept": "Orthopaedics",
  "apt_id": "77"
}
```

- POST /internal/send/lab-report-ready

Request example:

```json
{
  "phone": "917396459358",
  "name": "Vikas",
  "test_name": "CBC",
  "date": "2026-04-29",
  "hospital": "BluAd Hospital",
  "report_id": "REP-1001"
}
```

- POST /internal/send/billing-summary

Request example:

```json
{
  "phone": "917396459358",
  "name": "Vikas",
  "hospital": "BluAd Hospital",
  "bill_id": "BILL-1001",
  "amount": "1500",
  "date": "2026-04-29"
}
```

- POST /internal/send/referral-notification

Request example:

```json
{
  "phone": "917396459358",
  "name": "Vikas",
  "referred_by": "Dr. Arjun",
  "referred_to": "Dr. Neha",
  "dept": "Cardiology",
  "hospital": "BluAd Hospital",
  "visit_by": "2026-05-01"
}
```

- POST /internal/send/waitlist-notification

Request example:

```json
{
  "phone": "917396459358",
  "name": "Vikas",
  "doctor": "Dr. Arjun",
  "slot": "2026-04-30 11:00 AM",
  "hospital": "BluAd Hospital",
  "dept": "Orthopaedics"
}
```

- GET /internal/patients/{phone}
  - Returns patient details for phone.

- GET /internal/appointments/{phone}
  - Returns all appointments for patient phone.

## Template Reference

| Template | Parameters |
|---|---|
| new_chat_v1 | 1=name |
| appointment_confirmation | 1=name, 2=hospital, 3=datetime, 4=doctor, 5=dept, 6=apt_id |
| appointment_reminder | 1=name, 2=hospital, 3=datetime, 4=doctor, 5=dept, 6=apt_id |
| appointment_rescheduled | 1=name, 2=hospital, 3=new_datetime, 4=doctor, 5=dept, 6=apt_id |
| appointment_cancellation | 1=name, 2=hospital, 3=datetime, 4=doctor, 5=dept, 6=apt_id |
| discharge_summary | 1=name, 2=hospital, 3=discharge_date, 4=doctor, 5=dept, 6=apt_id |
| lab_report_ready | 1=name, 2=test_name, 3=date, 4=hospital, 5=report_id |
| billing_summary | 1=name, 2=hospital, 3=bill_id, 4=amount, 5=date |
| feedback_request | 1=name, 2=doctor, 3=hospital |
| missed_appointment | 1=name, 2=doctor, 3=apt_date, 4=hospital, 5=apt_id |
| waitlist_notification | 1=name, 2=doctor, 3=slot, 4=hospital, 5=dept |
| referral_notification | 1=name, 2=referred_by, 3=referred_to, 4=dept, 5=hospital, 6=visit_by |
| pre_appointment_chief_complaint | 1=name, 2=doctor, 3=datetime |
| session_message (plain text) | messageText payload for /api/v1/sendSessionMessage/{phone} |
