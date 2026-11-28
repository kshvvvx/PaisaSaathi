# PaisaSaathi — Phase 1 voice demo

PaisaSaathi is a voice-first banking assistance prototype. Phase 1 proves the basic voice loop: speak in a browser, send the transcript to a small Python API, and hear a clearly labeled sample reply.

## Safety and scope

- This is a mock demo. It does not connect to a bank, payment network, pension system, or government service.
- Do not enter or speak account numbers, PINs, passwords, or OTPs.
- The browser handles speech recognition and speech playback. Browser support and recognition availability vary; Chrome or Edge on localhost is a good starting point.
- The sample replies are fixed demo responses, not financial advice.
- No API key is required. `.env.example` contains only a local URL placeholder.

## Project map

- `frontend/` — React, Vite, Tailwind, microphone UI, browser speech recognition and spoken playback.
- `backend/app/main.py` — FastAPI health check and mock voice response endpoint.
- `compose.yaml` — starts the same frontend and backend in Docker Compose when Docker is installed.
- `.env.example` — safe example configuration; copy it to `.env` only if you need to change the local API URL.

## Run locally in VS Code

Install Node.js 20 or newer and Python 3.11 or newer. Open this folder in VS Code, then open **Terminal → New Terminal**.

### 1. Start the backend

In the VS Code terminal:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

`py -m venv .venv` makes a private Python environment for this project. If PowerShell blocks activation, use `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal, then activate again. Keep this terminal open.

### 2. Start the web screen

Open a second VS Code terminal with **Terminal → New Terminal**, then run:

```powershell
cd frontend
npm install
npm run dev
```

Open the local address Vite prints, usually `http://localhost:5173`. Allow microphone access when the browser asks. Choose Hindi or English, tap **Tap to speak**, and try: “Mere paise kat gaye lekin saamne wale ko nahi mile.” The page should show what it heard and speak a demo safety response.

### 3. Check the backend is running

Open `http://localhost:8000/api/health` in another browser tab. It should show `{"status":"ok","mode":"mock-demo"}`.

## Git and GitHub workflow

Git tracks project changes locally. GitHub hosts a copy so the hackathon team can review the public repository.

1. On GitHub.com, create a **new empty public repository** named `paisasaathi` (do not add a README, license, or `.gitignore`; this folder already has those basics).
2. In the project root terminal, run the commands below. Replace `YOUR-USERNAME` with your GitHub username:

```powershell
git init -b main
git add .
git commit -m "Build PaisaSaathi voice demo"
git remote add origin https://github.com/YOUR-USERNAME/paisasaathi.git
git push -u origin main
```

GitHub will guide you through sign-in if needed. Never put passwords, tokens, or API keys into source files or commits. `.env` is ignored by Git; `.env.example` is safe to publish.

For later updates, use `git add .`, `git commit -m "Describe the change"`, and `git push`.

## Run with Docker Compose

Install and start Docker Desktop, then from the project root run:

```powershell
docker compose up --build
```

Open `http://localhost:8080`. Press `Ctrl+C` in the terminal to stop. This mode also needs no API key. The microphone uses browser speech recognition, whose support depends on the browser.
