# OBS AI Summary

Automatically transcribe and summarise your OBS recordings using free AI — no subscriptions, no cloud fees.

When you stop recording in OBS Studio, this toolset:
1. Picks up the transcript written by [LocalVocal](https://obsproject.com/forum/resources/localvocal-local-live-captions-translation-on-the-go.1769/)
2. Sends it to [Groq](https://console.groq.com) (free, no credit card)
3. Saves a structured `_summary.txt` file next to your video

All three output files — video, transcript, and summary — share the same filename and live in the same folder.

---

## Output example

```
Videos/
  AcmeCorp_2026-05-29_16-46-53.mp4       ← OBS recording
  AcmeCorp_2026-05-29_16-46-53.txt       ← LocalVocal transcript
  AcmeCorp_2026-05-29_16-46-53_summary.txt  ← AI summary (this tool)
```

---

## Summary structure

Each `_summary.txt` contains four sections:

```
OVERVIEW
A concise paragraph of what was discussed.

KEY DECISIONS
- Decision 1
- Decision 2

ACTION POINTS
- Task or follow-up with owner if identifiable

PEOPLE MENTIONED
- Name 1, Name 2
```

---

## Requirements

- [OBS Studio](https://obsproject.com) 28+
- [LocalVocal plugin](https://obsproject.com/forum/resources/localvocal-local-live-captions-translation-on-the-go.1769/) (free transcription)
- Python 3.6–3.11 64-bit (configured in OBS → Tools → Scripts → Python Settings)
- A free [Groq API key](https://console.groq.com) (no credit card required)

> **Python version note:** OBS works best with Python 3.11. Python 3.12+ may have compatibility issues with OBS's scripting engine.

---

## Files

| File | Purpose |
|------|---------|
| `obs_ai_summary.py` | OBS script — generates AI summary after each recording |
| `obs_session_name.py` | OBS script — sets a session/customer name prefix for all output files |
| `obs_session_dock.html` | Browser dock UI — session name input on the main OBS window |

---

## Installation

### Step 1 — Install LocalVocal

1. Download and install the [LocalVocal plugin](https://obsproject.com/forum/resources/localvocal-local-live-captions-translation-on-the-go.1769/)
2. In OBS, open your audio source (e.g. Mic/Aux) → **Filters** → **+** → **LocalVocal Transcription Filter**
3. Select a model (e.g. *Whisper Tiny* for speed, *Whisper Base* for accuracy) and wait for it to download
4. Under **File Output Configuration**, click **Browse** and set an output path (e.g. `C:\Videos\transcript.txt`)
5. Ensure **Write output only while recording** and **Rename file to match recording** are both checked

### Step 2 — Get a free Groq API key

1. Go to [console.groq.com](https://console.groq.com) and sign up (free, no credit card)
2. Click **API Keys** → **Create API Key**
3. Copy the key — it starts with `gsk_`

### Step 3 — Save the files

Save all three files to a folder on your PC, e.g.:
```
C:\OBS Scripts\
  obs_ai_summary.py
  obs_session_name.py
  obs_session_dock.html
```

### Step 4 — Add the scripts to OBS

1. In OBS: **Tools → Scripts → Python Settings** — set the path to your Python installation (e.g. `C:\Users\YourName\AppData\Local\Programs\Python\Python311`)
2. Click **+** and add `obs_ai_summary.py`
   - Paste your Groq API key
   - Set your OBS recording folder (e.g. `C:\Users\YourName\Videos`)
3. Click **+** and add `obs_session_name.py`
   - Set the same OBS recording folder

### Step 5 — Add the Session Name dock

1. In OBS: **View → Docks → Custom Browser Docks**
2. Add a row:
   - **Dock Name:** `Session Name`
   - **URL:** `file:///C:/OBS Scripts/obs_session_dock.html`
3. Click **Apply** — the dock appears on your main OBS window

---

## Usage

1. Type a session or customer name in the **Session Name dock** (e.g. `AcmeCorp`) and click **Set Session Name**
2. Record as normal in OBS
3. Click **Stop Recording**
4. The scripts automatically:
   - Rename the video and transcript to include the session name prefix
   - Generate a `_summary.txt` file in the same folder
5. To clear the prefix for the next session, click **Clear** in the dock

---

## Configuration options

Both scripts have a settings panel in **Tools → Scripts**:

### obs_ai_summary.py

| Setting | Description |
|---------|-------------|
| Groq API Key | Your API key from console.groq.com |
| OBS Recording Folder | Where OBS saves recordings |
| Summary filename suffix | Default: `_summary` |
| Extra prompt instructions | Optional context e.g. "This is a sales call" |

### obs_session_name.py

| Setting | Description |
|---------|-------------|
| OBS Recording Folder | Where OBS saves recordings |
| Clear Session Name Now | Button to clear the active session name |

---

## Troubleshooting

**Summary file not appearing**
- Check the OBS log (Help → Log Files → View Current Log) for `[OBS AI Summary]` messages
- Confirm LocalVocal is writing a `.txt` file to your recordings folder
- Make sure the recording folder path in the script settings matches where OBS saves files
- Try the **Generate Summary Now** button in the script settings panel

**Transcript not found**
- Confirm LocalVocal's **Rename file to match recording** option is checked
- The transcript `.txt` must be in the same folder as the video with the same base filename

**Groq connection error**
- Use the **Test Groq Connection** button to verify your API key
- Keys start with `gsk_` — ensure no extra spaces when pasting

**Python not found in OBS**
- OBS requires 64-bit Python 3.6–3.11
- Go to Tools → Scripts → Python Settings and set the path to your Python folder (not the .exe, just the folder)

---

## How it works

```
OBS stops recording
        │
        ▼
obs_session_name.py
  - Reads session name from ~/.obs_session_name.txt
  - Renames video + transcript: AcmeCorp_2026-05-29_16-46-53.mp4 / .txt
        │
        ▼
obs_ai_summary.py (3 second delay)
  - Finds latest video in recordings folder
  - Reads matching .txt transcript
  - Sends to Groq API (llama-3.3-70b-versatile, free)
  - Writes AcmeCorp_2026-05-29_16-46-53_summary.txt
        │
        ▼
obs_session_dock.html
  - Browser dock running in OBS
  - POSTs session name to local HTTP server (port 42424)
  - Writes to ~/.obs_session_name.txt
```

---

## Licence

MIT — free to use, modify, and distribute.
