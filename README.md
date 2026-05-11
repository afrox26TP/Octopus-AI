# Octopus - AI Cold Caller + Chatbot

Starter projekt pro:
- Frontend: React (Vite)
- Backend: Python (FastAPI)
- Chat: open-source LLM pres Ollama
- AI cold caller: low-budget Asterisk AMI + SIP trunk (Twilio je volitelny)

## 1) Backend start

```bash
cd backend
python -m venv .venv
# Windows PowerShell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Spolehlive spusteni na Windows (bez problemu s cwd):

```powershell
cd backend
.\scripts\start_backend.ps1
```

## 2) Frontend start

```bash
cd frontend
npm install
npm run dev
```

Frontend pobezi na `http://localhost:5173`, backend na `http://localhost:8000`.

## Simple Mode (doporučeno na start)

Nejjednodussi varianta bez Twilio/Asterisk:
1. Nech `backend/.env` v `TELEPHONY_PROVIDER=mock` a `ENABLE_VOCODE_MOCK=true`.
2. V UI pouzij panel `AI Mluvi Za Tebe (Simple Mode)`.
3. Napis co rekl klient, klikni `Navrhni co mam rict`.
4. AI odpoved se automaticky precte hlasem (SpeechSynthesis v prohlizeci).

Tahle varianta nepotrebuje zadny telefonni server a je idealni pro levny start.

## 3) Open-source model (Ollama)

Nainstaluj Ollama a stahni model:

```bash
ollama pull llama3.1:8b
ollama serve
```

Pokud Ollama nebezi, chat endpoint vrati fallback hlasku.

## 4) Low-budget varianta (doporucena): Asterisk + SIP trunk

### Varianta 1: Minimalni funkcni test (bez Twilia)

1. Na Asterisk serveru priprav konfiguraci podle sablon:
	- `asterisk/extensions.conf.example`
	- `asterisk/manager.conf.example`
	- `asterisk/pjsip.conf.example`
2. V `extensions.conf` musi existovat context `octopus-ai` (v sablone je).
3. V backend `.env` nastav `asterisk_ami` provider (viz nize).
4. Reload Asterisku:

```bash
asterisk -rx "module reload"
asterisk -rx "dialplan reload"
asterisk -rx "manager reload"
```

5. Otestuj start hovoru pres appku (`POST /api/cold-call/start`).

Pred tim si muzes otestovat AMI login z backendu:

```powershell
cd backend
.\.venv\Scripts\python.exe .\scripts\check_asterisk_ami.py
```

Pokud je vse OK, backend vrati detail podobny:
`Asterisk originate queued for +420... on PJSIP/+420...@mytrunk`.

V `.env` nastav:

```bash
ENABLE_VOCODE_MOCK=false
TELEPHONY_PROVIDER=asterisk_ami

ASTERISK_AMI_HOST=<IP_ASTERISK_SERVERU>
ASTERISK_AMI_PORT=5038
ASTERISK_AMI_USERNAME=<ami-user>
ASTERISK_AMI_SECRET=<ami-secret>

# Jak se vola ven (priklad trunku mytrunk):
ASTERISK_CHANNEL_TEMPLATE=PJSIP/{phone}@mytrunk

# Kam po spojeni hovoru vstoupi dialplan:
ASTERISK_CONTEXT=octopus-ai
ASTERISK_EXTEN=s
ASTERISK_PRIORITY=1
ASTERISK_CALLER_ID=Octopus AI <1000>
```

Tip: Muzes pouzit pripravenou sablonu `backend/.env.lowbudget.example`.

Poznamka:
- Asterisk je open-source a neplatis platforme jako Twilio.
- Minuty ale stejne platis SIP providerovi (obvykle levneji).
- Tento backend v rezimu `asterisk_ami` resi `originate` hovoru. Samotny hlasovy dialog (IVR/ASR/TTS) ridis v Asterisk dialplanu nebo vlastnim ARI app.

## 5) Twilio varianta (volitelna)

V `.env` nastav:

```bash
ENABLE_VOCODE_MOCK=false
TELEPHONY_PROVIDER=twilio
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_PHONE_NUMBER=+1xxxxxxxxxx
PUBLIC_BASE_URL=https://<verejna-url>
```

`PUBLIC_BASE_URL` musi byt verejne dostupna URL na backend (Twilio webhook). Lokalni `localhost` nestaci.

Priklad s ngrok:

```bash
ngrok http 8000
```

Pak z ngroku vezmi HTTPS URL a vloz ji do `PUBLIC_BASE_URL`.

Cold-caller flow:
1. Frontend zavola `POST /api/cold-call/start`.
2. Backend vytvori outbound hovor u zvoleneho providera (`asterisk_ami` nebo `twilio`).
3. AI replika se generuje pres LLaMA (Ollama).

## API

- `GET /health`
- `POST /api/chat`
- `POST /api/cold-call/start`
- `POST /api/cold-call/twiml/{session_id}`
- `POST /api/cold-call/respond/{session_id}`
- `POST /api/cold-call/status/{session_id}`
