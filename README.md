# PaisaSaathi

PaisaSaathi is a **demo** of a voice-first banking help assistant, built as a learning and hackathon prototype. It is not a real banking product.

> **Important:** This app never connects to a bank, a government portal, or any payment system. It cannot see your real accounts, payments, pensions, or messages. Everything it shows is sample or rule-based demo output.

## How it works

There is one voice conversation and no language selector. Tap the microphone and speak in Hindi, Hinglish, or English.

- The browser always listens as English (India), because that setting gave readable Roman-letter text for all three ways of speaking.
- The backend detects the language from the text. Hindi and Hinglish both get a Hindi reply, written in Devanagari. English gets an English reply.
- The backend then chooses one of three flows by simple keyword rules. If it is unsure, it asks a short follow-up question instead of guessing.
- Replies are shown on screen and spoken aloud in the detected language.

No API keys are needed. The main screen starts without any online service.

## The three demo features

### 1. Failed-payment complaint (mock)

Describe a failed or missing payment. The app asks what happened, asks for an approximate day, then asks you to confirm or cancel. If you confirm, it shows a reference number starting with `DEMO-`, clearly labeled as a **sample**.

- No complaint is filed and nothing is sent to any bank.
- You can say "cancel" at any step.

Try saying:

- "My payment failed"
- "Money was deducted but the recipient didn't get it"
- "Mere paise kat gaye lekin saamne wale ko nahi mile"
- "Paisa debit ho gaya but payment nahi pahuncha"
- "मेरा पेमेंट फेल हो गया"

Then answer the questions, for example "money was deducted", "yesterday", "confirm" (or "पुष्टि"). To stop, say "cancel" (or "रद्द").

### 2. Pension / DBT / subsidy status (fictional example)

Ask about a pension, DBT, or subsidy payment. The app says clearly that it **cannot access real payment records** and asks whether you want a fictional example. The example is shown **only if you agree**, and it is labeled as fictional and not your actual payment. If you decline, the conversation ends politely.

Try saying:

- "What is my pension status?"
- "DBT payment kab aaya?"
- "PM-Kisan payment status"
- "Meri pension kab aayegi"

Then say "yes" (or "haan") for the fictional example, or "no" to stop.

### 3. SMS explainer (pasted text or a photo)

Say that you want help with a message, for example "I got a message about my pension" or "Mujhe ek message samajhna hai". An SMS card then appears inside the conversation. You can:

- paste the message text, or
- press **Take photo** (opens the camera on a phone, a file picker on a computer), or
- press **Upload image**.

The text in a picture is read by OCR (Tesseract.js, English and Hindi) **inside your browser**. The picture is not uploaded or saved. The recognised text appears in the box so you can fix mistakes, then press **Explain this message**. The explanation is shown and spoken in the conversation's language.

The explainer uses simple keyword rules and recognises:

- requests to share an OTP, PIN, password, or card details (high risk)
- messages with links, especially urgent or pressuring ones
- OTP messages
- DBT, pension, or subsidy messages
- debit and credit alerts
- messages it cannot identify

Try pasting:

- `Your OTP is XXXXXX. Do not share it with anyone.`
- `Dear customer, share your OTP to avoid account block`
- `Your account is blocked. Update KYC now at http://sbi-kyc-update.xyz`
- `Rs 2,500 debited from A/c XX1234 on 12-Nov`
- `PM-Kisan installment of Rs 2000 credited to your account`
- `Hi, see you at lunch tomorrow`

## Safety and limits

- **No real records.** No bank, payment, pension, or government data is accessed.
- **Fictional output.** Complaint references (`DEMO-...`) and the benefit example are made up. No complaint is filed anywhere.
- **The SMS checker cannot verify a message.** It uses simple rules, so it can be wrong both ways. A scam that avoids the keywords may be marked "cannot identify", and a genuine message with a link may be marked "be careful". Every result tells you to check through your bank's official app, helpline, or branch.
- **Do not enter secrets.** Never speak or type OTPs, PINs, passwords, card details, Aadhaar numbers, or account numbers. The voice flows refuse and discard text that looks like these. Long digit runs read from a photo are replaced with `XXXXXX`, and the SMS box warns about long numbers. This is a basic safety net, not a guarantee.
- **Nothing is saved.** Pasted and photographed messages are not stored. Voice conversations are kept only in the backend's memory and disappear when it restarts.
- **Keyword understanding.** The app matches words, not full meaning. Unusual phrasing or spelling may not be understood. When unsure it asks a follow-up question.
- **Inside a flow, topics cannot be switched.** While a complaint or pension conversation is in progress, a new sentence is taken as the answer to the current question. Say "cancel" to leave.
- **Hinglish gets Hindi replies.** The speech recogniser cannot tell Hinglish from Hindi, so both are answered in Devanagari Hindi.
- **Speech depends on the browser.** Speech recognition and spoken replies come from your browser (use Chrome or Edge). Depending on the browser, audio may be processed by its speech service. Recognition may mishear Hindi spoken in English mode. Spoken Hindi needs a Hindi voice installed on your computer. The reply text is always shown on screen.
- **OCR is imperfect.** Blurry photos and Hindi text can be misread, which is why the text is shown for you to correct before it is explained.

## Run it with Docker (the normal way)

You need Docker Desktop installed and running. From the project root in PowerShell:

```powershell
docker compose up --build
```

- Web app: http://localhost:8080
- Backend API test page: http://127.0.0.1:8000/docs

The compose file has no live reload, so after changing any code, stop the containers (`Ctrl+C`) and run the same command again.

To stop and remove the containers:

```powershell
docker compose down
```

If the `docker` command is not found in your terminal, start and stop the containers from the Docker Desktop window instead.

Notes:

- The frontend Dockerfile deliberately copies only `package.json`, not `package-lock.json`. A lock file made on Windows lacks Rollup's Linux package, so the Linux build would fail.
- If an old container is using port 8000, a locally started backend will show old behavior. Stop the old container first.

## Run without Docker (optional, for development)

Use two terminals.

Backend:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173/. Create the `.venv` only the first time. If PowerShell blocks scripts, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

## Run the tests

In the backend terminal, with `(.venv)` active and inside the `backend` folder:

```powershell
python -m pytest -v
```

The tests do not need the server to be running. They cover:

- `test_flows.py`: the health check, the complaint flow, the pension/DBT flow, cancel, and refusing secrets
- `test_router.py`: choosing a flow, and the follow-up questions
- `test_sms.py`: the SMS rules, including a "never share your OTP" warning that must not hide a real request
- `test_sms_hindi.py`: the Hindi SMS explanations and the text prepared for speaking

**Not covered by automated tests:** language detection (`language.py`), the OCR code, and the React page. Check those by hand.

## Project structure

```
.
├── backend/
│   ├── app/
│   │   ├── main.py        # FastAPI app: voice flows, SMS explainer, Hindi SMS text
│   │   ├── language.py    # Detects Hindi/Hinglish vs English from text
│   │   └── router.py      # Chooses a flow, or asks a follow-up question
│   ├── tests/
│   │   ├── test_flows.py
│   │   ├── test_router.py
│   │   ├── test_sms.py
│   │   └── test_sms_hindi.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx        # The voice page and the SMS card
│   │   └── ocr.js         # Reads text from an image in the browser
│   ├── public/
│   │   └── tesseract/     # OCR engine and English/Hindi data, bundled so no CDN is used
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── docker-compose.yml
└── README.md
```

Backend endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Simple status check |
| POST | `/api/voice/respond` | The voice conversation: detects language, routes to a flow, replies |
| POST | `/api/sms/explain` | Explains a pasted or photographed SMS, in Hindi or English |

## Troubleshooting

### Microphone

- **"Microphone permission was blocked."** Click the lock icon in the address bar, set Microphone to **Allow**, and reload.
- **"Speech recognition is unavailable."** Use Chrome or Edge.
- **Errors such as `no-speech` or `network`.** Speak soon after tapping the button, and check your internet connection, since the browser's speech service may need it.
- **A word is misheard or a phrase starts the wrong flow.** Check the "You said" box and note the exact text shown.
- **No spoken Hindi.** Your computer may have no Hindi voice. The text still appears on screen.

### Backend connection

- **"Could not reach the demo service" or "Could not get an explanation."** The backend is not running. Start it with Docker, and check http://127.0.0.1:8000/api/health, which should show `"status":"ok"`.
- **The docs page shows old behavior.** Another server may be using port 8000. Check with `netstat -ano | findstr :8000` and stop the old container in Docker Desktop.
- **`ModuleNotFoundError: No module named 'app'` when testing.** Run `python -m pytest -v` from inside the `backend` folder.

### Photo reading (OCR)

- **Stuck on "Reading the image…".** Open http://localhost:8080/tesseract/lang/hin.traineddata.gz. It should download a file. If it shows the app page instead, the folder `frontend/public/tesseract` is missing or was not rebuilt. Copy the files again and run `docker compose up --build`.
- **"I could not find any text."** Use a sharper, closer, well-lit photo, or paste the text.
- **Wrong words.** Edit the text in the box before pressing **Explain this message**.

## Not included

- Real bank, payment, or government integrations
- Any AI or cloud speech, language, or OCR service (no API keys are used)
- Permanent storage of any kind
- Automated tests for language detection, OCR, and the React page