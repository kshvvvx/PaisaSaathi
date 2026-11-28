# PaisaSaathi

PaisaSaathi is a **demo** of a voice-first banking help assistant. It is a learning prototype, not a real banking product.

> **Important:** This app never connects to a bank, a government portal, or any payment system. It cannot see your real accounts, payments, pensions, or messages. Everything it shows is sample or rule-based demo output.

## What it can do

The app has three demo features. All of them run locally, with no API keys and no AI service.

### 1. Voice-led failed-payment complaint (mock)

Tap the microphone and describe a failed or missing payment. The app asks what happened, asks for an approximate day, then asks you to confirm or cancel. If you confirm, it shows a reference number that starts with `DEMO-` and is clearly labeled as a **sample**.

- No complaint is filed. Nothing is sent to any bank.
- You can say "cancel" at any step.
- It works in Hindi, Hinglish, and English.

Try saying:

| Language | Phrase |
|---|---|
| English | "My payment failed" |
| English | "Money was deducted but the recipient didn't get it" |
| Hinglish | "Mere paise kat gaye lekin saamne wale ko nahi mile" |
| Hinglish | "Paisa debit ho gaya but payment nahi pahuncha" |
| Hindi | "मेरा पेमेंट फेल हो गया" |

Then answer the questions, for example "money was deducted", then "yesterday", then "confirm" (or "पुष्टि"). To stop, say "cancel" (or "रद्द").

### 2. DBT / pension / subsidy status (fictional example)

Ask about a pension, DBT, or subsidy payment. The app says clearly that it **cannot access real payment records**, then asks whether you would like to hear a fictional example. The example is shown **only if you agree**, and it is labeled as fictional and not your actual payment. If you say no, the conversation ends politely.

Try saying:

- "What is my pension status?"
- "DBT payment kab aaya?"
- "PM-Kisan payment status"
- "मेरी पेंशन कब आएगी"

Then say "yes" (or "हाँ") to hear the fictional example, or "no" (or "नहीं") to stop.

### 3. SMS explainer (pasted text)

Paste a bank or government SMS into the box on the page and press **Explain this message**. The app gives a plain-language explanation using simple keyword rules. It recognizes:

- Messages that ask you to share an OTP, PIN, password, or card details (high risk)
- Messages with links, especially urgent or pressuring ones
- OTP messages
- DBT, pension, or subsidy messages
- Debit alerts and credit alerts
- Messages it cannot identify

Messages you paste are **not saved** by the app. They are read, classified, and forgotten.

Try pasting:

- `Your OTP is XXXXXX. Do not share it with anyone.`
- `Dear customer, share your OTP to avoid account block`
- `Your account is blocked. Update KYC now at http://sbi-kyc-update.xyz`
- `Rs 2,500 debited from A/c XX1234 on 12-Nov`
- `PM-Kisan installment of Rs 2000 credited to your account`
- `Hi, see you at lunch tomorrow`

**Not included yet:** uploading a screenshot or photo of an SMS (image upload / OCR). You can only paste text.

## Safety and limits

- **No real records.** No bank, payment, pension, or government data is accessed.
- **Fictional output.** Complaint reference numbers (`DEMO-...`) and the benefit example are made up. No complaint is filed anywhere.
- **The SMS checker cannot verify a message.** It uses simple keyword rules, so it can be wrong in both directions. A scam that avoids the keywords may be marked "cannot identify", and a genuine message with a link may be marked "be careful". To be sure, check through your bank's official app, helpline, or branch.
- **Do not enter secrets.** Never speak or type OTPs, PINs, passwords, card details, Aadhaar numbers, or account numbers. The voice flows refuse and discard text that looks like these, and the SMS box warns about long numbers. This is a basic safety net, not a guarantee. Replace digits with X before pasting an SMS.
- **Temporary data only.** Voice conversations are kept in the backend's memory and disappear when the backend restarts.
- **Browser speech.** Speech recognition and spoken replies are provided by your browser. Depending on the browser, audio may be processed by its speech service. Use Chrome or Edge. Spoken Hindi needs a Hindi voice installed on your computer; the reply text is always shown on screen.

## Project structure

```
.
├── backend/
│   ├── app/
│   │   └── main.py            # FastAPI app: voice flows and SMS explainer
│   ├── tests/
│   │   └── test_flows.py      # Automated tests for the voice flows
│   └── requirements.txt       # Python packages (includes pytest and httpx for tests)
├── frontend/
│   ├── src/
│   │   └── App.jsx            # React page: voice demo and SMS box
│   └── package.json           # Frontend packages and scripts
├── docker-compose.yml         # Docker packaging (see the Docker section)
└── README.md
```

Backend endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Simple status check |
| POST | `/api/voice/respond` | Voice conversation (complaint flow, pension/DBT flow, basic replies) |
| POST | `/api/sms/explain` | Explains a pasted SMS |

## Requirements

- [Python 3](https://www.python.org/downloads/) (a recent version)
- [Node.js](https://nodejs.org/) (LTS version)
- [VS Code](https://code.visualstudio.com/)
- Chrome or Edge (for speech recognition)

## Run it locally in VS Code (Windows PowerShell)

You need **two terminals**: one for the backend and one for the frontend. In VS Code, open a terminal with `` Ctrl+` `` and click the **+** icon for a second one.

### Terminal 1: backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

- You only need `python -m venv .venv` the first time. Next time, skip it and just activate.
- You should see `(.venv)` at the start of the line after activating.
- Wait for `Application startup complete.`
- Check it works: open http://127.0.0.1:8000/docs. You should see the API test page.

If PowerShell says running scripts is disabled, run this once and try again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### Terminal 2: frontend

```powershell
cd frontend
npm install
npm run dev
```

Open the address shown in the terminal, normally http://localhost:5173/. The frontend sends `/api` requests to the backend on port 8000 through Vite's local proxy.

## Run the tests

In the backend terminal (with `(.venv)` active, inside the `backend` folder):

```powershell
python -m pytest -v
```

The tests cover the health check, the failed-payment complaint flow (including cancel and refusing secrets), and the DBT/pension flow. They do not need the server to be running.

**Not covered yet:** the SMS explainer rules have no automated tests. Check them by hand at http://127.0.0.1:8000/docs or in the SMS box.

## Docker (later packaging step)

Docker is **not needed** for everyday development. Use the two-terminal method above first. Use Docker later, to check that the packaged version works.

Prerequisite: Docker Desktop installed and running. Then, from the project root:

```powershell
docker compose up --build
```

- Backend port: 8000 (for example http://127.0.0.1:8000/docs).
- Web app address:- http://localhost:8080

Important: if a Docker container is already using port 8000, your local backend will show old code or fail to start. Stop the container (in Docker Desktop, or with `docker compose down`) before running the backend locally. After changing code, rebuild with `docker compose up --build`.

## Troubleshooting

### Microphone problems

- **"Microphone permission was blocked."** Click the lock or tune icon in the browser address bar, set Microphone to **Allow**, and reload the page.
- **"Speech recognition is unavailable."** Use Chrome or Edge. Some browsers do not support speech recognition.
- **Speech stops with an error such as `no-speech` or `network`.** Speak soon after tapping the button, check your internet connection (the browser's speech service may need it), and try again.
- **A word is misheard.** Check the "You said" box on the page. If a phrase does not start a flow, note the exact text shown.
- **No spoken Hindi.** Your computer may not have a Hindi voice. The reply text is still shown on screen.

### Backend connection problems

- **"Could not reach the demo service" or "Could not get an explanation."** The backend is not running, or the frontend cannot reach it. Start the backend (Terminal 1) and check http://127.0.0.1:8000/api/health. It should show `"status":"ok"`.
- **`uvicorn is not recognized`.** The virtual environment is not active. Run `.\.venv\Scripts\Activate.ps1` and use `python -m uvicorn ...`.
- **The docs page shows old behavior or version.** Another server may be using port 8000, such as an old Docker container. Check with `netstat -ano | findstr :8000` and stop the old one using Docker Desktop.
- **`No module named ...`.** Activate the virtual environment and run `python -m pip install -r requirements.txt` again.
- **`ModuleNotFoundError: No module named 'app'` when running tests.** Run `python -m pytest -v` from inside the `backend` folder, not plain `pytest`.
- **Red error box in the frontend.** Read the file name and line number it shows. It is usually a copy-paste problem, such as a missing closing tag.

## Not included yet

- SMS screenshot upload or OCR
- Real bank, payment, or government integrations
- AI-based message understanding
- Automated tests for the SMS explainer
- Permanent storage of any kind