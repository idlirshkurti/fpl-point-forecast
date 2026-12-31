# FPL web app

React + TypeScript + Vite frontend for the FPL assistant. This is a separate Node application inside the Python monorepo and is intended to deploy to Vercel.

## Local development

```bash
npm install
cp .env.example .env.local
# Set VITE_AGENT_API_BASE_URL to the FastAPI backend origin
npm run dev
```

Build and type-check:

```bash
npm run typecheck
npm run build
```

## Vercel deployment

1. Import `idlirshkurti/fpl-point-forecast` into Vercel.
2. Set Root Directory to `apps/web` and enable the Vite framework preset.
3. Set Build Command to `npm run build` and Output Directory to `dist`.
4. Set `VITE_AGENT_API_BASE_URL` in Preview/Production to the HTTPS origin of the FastAPI backend.
5. Add the exact Vercel production origin to the backend CORS allowlist. Do not allow arbitrary origins with credentials.

The `VITE_` prefix means the value is embedded in the browser bundle. It is suitable for a public API base URL only, never an API key, database token or other secret.

## Backend HTTP contract (to be implemented)

The UI expects the following endpoint. The current agent app is a CLI/graph package; this PR establishes the frontend contract but does not yet add the FastAPI server or authentication.

`POST /api/chat`

Request JSON:

```json
{
  "thread_id": "stable-client-generated-uuid",
  "message": "Who has the best fixtures next gameweek?"
}
```

Response:

- Status `200` on success.
- `Content-Type: text/plain; charset=utf-8`.
- Response body streamed as UTF-8 text chunks; the frontend appends each chunk to the assistant message.
- Non-2xx responses should return a safe, user-readable error body. Never include secrets or internal stack traces.

The backend must use the supplied thread ID with the existing SQLite LangGraph checkpointer so subsequent requests resume the same conversation. It must enforce authentication and authorization before executing tools, apply a strict CORS allowlist, and keep the checkpoint database on persistent Oracle VM storage. Do not move SQLite to Vercel's function filesystem.

Conversation listing/renaming/deletion and server-issued auth/session handling are intentionally not part of this first frontend scaffold.
