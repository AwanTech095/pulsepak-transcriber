# PulsePak Transcriber

Doctor-patient consultation transcription prototype for Urdu, Punjabi, and English speech.

## Current stage

Development setup only. Application code and transcription integration will be added component by component.

## Project layout

- `backend/`: Python transcription experiment and, later, the backend API.
- `frontend/`: Browser interface, to be added after the transcription experiment works.
- `docs/`: Project setup and development notes.

## Local Python environment

From this directory, create the environment if it does not exist:

```powershell
python -m venv backend/.venv
```

Run its Python directly; activating the environment is optional:

```powershell
.\backend\.venv\Scripts\python.exe --version
.\backend\.venv\Scripts\python.exe -m pip --version
```

No application dependencies have been selected or installed yet.

## Repository hygiene

Keep API keys in ignored local environment files. Keep consultation recordings and transcripts outside Git, using ignored directories such as `data/`, `recordings/`, or `transcripts/`. Do not place real consultation content in source code, documentation, issues, or fixtures.
