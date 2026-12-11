# Local development

## Backend

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
alembic upgrade head
python scripts/dev_api.py
```

## Frontend

```powershell
cd apps/frontend
npm ci
npm run dev
```

Frontend default URL: http://localhost:3000
Backend default URL: http://localhost:8000
Set `NEXT_PUBLIC_API_URL=http://localhost:8000` in `apps/frontend/.env.local`.
```
