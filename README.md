<div align="center">
<img width="1200" height="475" alt="GHBanner" src="https://github.com/user-attachments/assets/0aa67016-6eaf-458a-adb2-6e31a0763ed6" />
</div>

# Run and deploy your AI Studio app

This contains everything you need to run your app locally.

View your app in AI Studio: https://ai.studio/apps/drive/1-lPWgptcvX9gJMSu51xzxl8csVY39ZKY

## Run Locally

**Prerequisites:**  Node.js


1. Install dependencies:
   `npm install`
2. Set the `GEMINI_API_KEY` in [.env.local](.env.local) to your Gemini API key
3. Run the app:
   `npm run dev`

## Running outside Replit

The live app is the Flask server in `main.py` (the React/Vite files are the earlier prototype).

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql://user:pass@localhost:5432/autoledger   # optional; SQLite file used if unset
export GEMINI_API_KEY=...        # needed for statement extraction
export HF_TOKEN=...              # optional: zero-shot review classification
export FLASK_SECRET_KEY=...      # recommended
gunicorn --bind=0.0.0.0:5000 main:app    # or: python main.py
```

Tables are created automatically on startup. Gmail sending uses Replit's connector and only works on Replit.
