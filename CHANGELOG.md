# Changelog

## [1.0.0] - 2026-05-29

### Initial release

- `obs_ai_summary.py` — generates structured AI summary after each recording stops
- `obs_session_name.py` — sets a session/customer name prefix; renames video and transcript on recording stop
- `obs_session_dock.html` — browser dock UI for session name input on the main OBS window
- Powered by Groq API (free tier, llama-3.3-70b-versatile)
- Works alongside LocalVocal plugin for transcription
- Local HTTP server (port 42424) for dock-to-script communication
- Fallback transcript detection for recent `.txt` files in the recording folder
