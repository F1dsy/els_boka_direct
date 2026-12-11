# ELS Boka Direkt API

A Python backend scaffold for turning ELS Boka Direkt into a stable API that a
frontend or Home Assistant integration can use.

## Project layout

```text
.
├── src/
│   └── els_boka_direct/
│       ├── api/          # HTTP routes and API response schemas
│       ├── client/       # Communication and shared Web Forms request handling
│       ├── core/         # Shared configuration and application setup
│       ├── models/       # Internal data models
│       ├── scraper/      # Convert source HTML into structured data
│       ├── services/     # Coordinate client, scraper, and models
│       └── main.py       # ASGI application entry point
├── tests/
├── pyproject.toml
└── .env.example
```

## Responsibilities

- **Client** handles HTTP, cookies, and (when implemented) authentication with
  the ELS site. Keep network details out of the API routes.
- **Scraper** parses site responses and should be independently testable using
  saved HTML fixtures.
- **Models** describe the normalized data returned by the backend, rather than
  exposing raw HTML or upstream page details.
- **Services** combine client and scraper work into operations used by routes.
- **API** provides stable JSON endpoints for frontend and Home Assistant
  consumers.

The status-page parser is implemented in
`src/els_boka_direct/scraper/status_page.py`; it returns individual `Machine`
records for the three washers and one dryer in the sample. The balance-page
parser in `src/els_boka_direct/scraper/balance_page.py` returns a `Balance` and
its visible `BalanceTransaction` records. The balance page does not label a
currency, so the model leaves it unspecified. The booking and My Page parsers
are still placeholders, and account and settings data need page samples before
their response shapes can be implemented.
The Web Forms helper in `src/els_boka_direct/client/webforms.py` extracts form
fields, action, and method, then prepares postback data from an event target or
a `__doPostBack` link. Login is implemented using the form in
`samples/login.html`: the client submits credentials and checks the returned
HTML before creating a session.

`POST /api/v1/auth/login` returns an API bearer token after successful login;
the upstream ELS cookie stays on the server. `DELETE /api/v1/auth/session`
logs out. Sessions are held in memory and expire after 30 minutes of inactivity.
They are lost on restart and are not shared across multiple worker processes.

Captured request files can contain session cookies or other temporary
credentials. Keep them out of source control and redact/expire those values
before sharing the files.

## Run locally

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn els_boka_direct.main:app --reload --app-dir src
```

Open `http://127.0.0.1:8000/docs` for the interactive API docs, or
`http://127.0.0.1:8000/health` to check the service.

Create a `.env` file in the project root to configure the upstream ELS account:

```dotenv
ELS_BOKA_BASE_URL=https://web.vasketur.dk
ELS_BOKA_USERNAME=your-username
ELS_BOKA_PASSWORD=your-password
```

The app loads `.env` when it reads settings. Variables already set in the process
environment take precedence. `.env` is ignored by Git; do not commit credentials.

For local development, set `ELS_BOKA_ENVIRONMENT=development` in `.env` to
disable API bearer-token checks. The API will log in to ELS using the configured
`ELS_BOKA_USERNAME` and `ELS_BOKA_PASSWORD`; this bypass is off by default and
should not be enabled in a deployed environment.

## API endpoints

The versioned API contract is available under `/api/v1`:

- `GET /machines` and `GET /machines/{machine_name}` for machine status
- `GET /machines/{machine_name}/availability?start=...&end=...` for open slots
- `GET /balance` for balance and transaction history
- `GET /bookings`, `GET /bookings/{booking_id}`, `POST /bookings`, and
  `DELETE /bookings/{booking_id}` for booking workflows
- `GET /account` for account details
- `GET /settings` and `PATCH /settings` for user settings
- `POST /auth/login` and `DELETE /auth/session` for authentication

Machine status, availability, balance, and booking GETs use the authenticated
ELS service and client. Creating/canceling bookings, account details, and
settings still return HTTP `501 Not Implemented`; completing those paths
requires page samples and their Web Forms postback actions.
