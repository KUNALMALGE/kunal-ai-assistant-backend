<<<<<<< HEAD
# Backend Setup (do this first)

## 1. Install Python
If you don't have Python 3.10+ yet, download it from https://www.python.org/downloads/
During install on Windows, check "Add Python to PATH".

Verify it worked:
```
python --version
```

## 2. Get a free Gemini API key
Go to https://aistudio.google.com/apikey, sign in with a Google account, click
"Create API key". Copy it somewhere safe.

## 3. Set up the project
Open a terminal in this `backend` folder and run:

```
python -m venv venv
```

Activate it:
- Windows: `venv\Scripts\activate`
- Mac/Linux: `source venv/bin/activate`

Install dependencies:
```
pip install -r requirements.txt
```

Create your `.env` file:
```
cp .env.example .env
```
(On Windows, just copy the file manually and rename it to `.env`.)

Open `.env` and paste your Gemini key after `GEMINI_API_KEY=`.

## 4. Run the server
```
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

You should see something like `Uvicorn running on http://0.0.0.0:8000`.

Test it in a browser: http://localhost:8000/health should show `{"status":"ok"}`.

## Common errors
- **`ModuleNotFoundError`** → your virtual environment isn't activated, or you
  skipped `pip install -r requirements.txt`.
- **`GEMINI_API_KEY is not set`** → you didn't create `.env`, or forgot to
  paste the key in.
- **Port already in use** → another program is using port 8000. Run with
  `--port 8001` instead (and update the Flutter app's URL to match).
- **Flutter app can't reach the server** → see the mobile README; emulators
  use a special address, not `localhost`.
=======
# kunal-ai-assistant-backend
>>>>>>> 1dc5d95a5ff49553bb81658ff2af27b0c32c5335
