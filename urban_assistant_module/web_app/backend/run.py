import uvicorn
import os
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=env_path)

import sys
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")   # this computer only: see web_app/README.md
    port = int(os.getenv("PORT", "8000"))
    print("\n=======================================================")
    print(">> Starting Smart City Digital Twin Backend API")
    print(f"   URL: http://localhost:{port}")
    print(f"   Docs: http://localhost:{port}/docs")
    print("   Database: PostgreSQL (DataGrip ready)")
    print("=======================================================\n")
    uvicorn.run("app.main:app", host=host, port=port, reload=True)

