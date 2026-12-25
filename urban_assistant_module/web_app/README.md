# Website and optional sign-in service

`frontend/` is the React site. `npm run build` writes `frontend/dist`, which the assistant's server shows at `/platform/`. For development, `npm run dev` runs it on port 5174 and forwards the assistant from port 8715.

`backend/` is the sign-in service on port 8000. Nothing else on the site needs it. To try it:

```
.venv\Scripts\python -m pip install -r web_app/backend/requirements.txt
cd web_app/backend
copy .env.example .env
..\..\.venv\Scripts\python run.py
```

Without PostgreSQL it uses a local SQLite file.

**Do not put this service on the internet as it is.** When Google's check fails, `app/services/google_auth.py` accepts an unsigned demo token, so anyone could sign in under any e-mail address. This is from the original project and was left unchanged. Remove that part before any public use, and set `SECRET_KEY` in `.env`. The example settings keep the service on this computer only (`HOST=127.0.0.1`).
