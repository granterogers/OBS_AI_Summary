"""
OBS AI Summary Script - powered by Groq (free)
"""

import obspython as obs
import os
import json
import threading
import urllib.request
import urllib.error
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

# --------------------------------------------------------------------------- #
#  State
# --------------------------------------------------------------------------- #

settings_ref        = None
groq_api_key        = ""
recording_folder    = ""
summary_suffix      = "_summary"
custom_prompt_extra = ""

# Temp file the dock writes the session name into
SESSION_FILE = os.path.join(os.path.expanduser("~"), ".obs_session_name.txt")

_http_server = None

# --------------------------------------------------------------------------- #
#  Local HTTP server  (receives session name from the dock HTML page)
# --------------------------------------------------------------------------- #

INVALID_CHARS = set('\\/: *?"<>|')

class SessionHandler(BaseHTTPRequestHandler):

    def do_OPTIONS(self):
        self._cors(200)

    def do_POST(self):
        if self.path != "/session":
            self._cors(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        body   = self.rfile.read(length)
        try:
            data = json.loads(body.decode("utf-8"))
            raw  = data.get("name", "").strip()
            name = "".join("_" if c in INVALID_CHARS else c for c in raw)
            with open(SESSION_FILE, "w", encoding="utf-8") as fh:
                fh.write(name)
            label = name if name else "(cleared)"
            print("[OBS AI Summary] Session name set to: " + label)
            self._cors(200)
        except Exception as e:
            print("[OBS AI Summary] Session handler error: " + str(e))
            self._cors(500)

    def _cors(self, code):
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, fmt, *args):
        pass  # suppress console noise


def start_session_server():
    global _http_server
    try:
        _http_server = HTTPServer(("127.0.0.1", 42424), SessionHandler)
        _http_server.serve_forever()
    except Exception as e:
        print("[OBS AI Summary] Session server error: " + str(e))

# --------------------------------------------------------------------------- #
#  OBS Script Lifecycle
# --------------------------------------------------------------------------- #

def script_description():
    return (
        "<h2>OBS AI Summary</h2>"
        "<p>Generates an AI summary next to every recording automatically.</p>"
        "<p>Powered by <b>Groq</b> (free). Get a key at console.groq.com</p>"
        "<hr/>"
        "<p>Use the <b>Session Name dock</b> on the main OBS window to prefix "
        "all output files with a customer or project name.</p>"
    )


def script_properties():
    props = obs.obs_properties_create()

    obs.obs_properties_add_text(
        props, "groq_api_key",
        "Groq API Key  (from console.groq.com)",
        obs.OBS_TEXT_PASSWORD
    )

    obs.obs_properties_add_text(
        props, "recording_folder",
        "OBS Recording Folder  (e.g. C:\\Users\\grant.rogers\\Videos)",
        obs.OBS_TEXT_DEFAULT
    )

    obs.obs_properties_add_text(
        props, "summary_suffix",
        "Summary filename suffix",
        obs.OBS_TEXT_DEFAULT
    )

    obs.obs_properties_add_text(
        props, "custom_prompt_extra",
        "Extra prompt instructions (optional)",
        obs.OBS_TEXT_MULTILINE
    )

    obs.obs_properties_add_button(
        props, "test_connection",
        "Test Groq Connection",
        on_test_connection_clicked
    )

    obs.obs_properties_add_button(
        props, "manual_trigger",
        "Generate Summary Now",
        on_manual_trigger_clicked
    )

    obs.obs_properties_add_text(
        props, "status_display",
        "Status",
        obs.OBS_TEXT_DEFAULT
    )

    return props


def script_defaults(settings):
    obs.obs_data_set_default_string(settings, "summary_suffix", "_summary")
    obs.obs_data_set_default_string(settings, "status_display", "Ready - waiting for recording to stop.")


def script_update(settings):
    global groq_api_key, recording_folder, summary_suffix, custom_prompt_extra, settings_ref
    settings_ref        = settings
    groq_api_key        = obs.obs_data_get_string(settings, "groq_api_key").strip()
    recording_folder    = obs.obs_data_get_string(settings, "recording_folder").strip()
    summary_suffix      = obs.obs_data_get_string(settings, "summary_suffix").strip() or "_summary"
    custom_prompt_extra = obs.obs_data_get_string(settings, "custom_prompt_extra").strip()


def script_load(settings):
    obs.obs_frontend_add_event_callback(on_frontend_event)
    set_status("Ready - waiting for recording to stop.")
    threading.Thread(target=start_session_server, daemon=True).start()
    print("[OBS AI Summary] Session server started on port 42424")


def script_unload():
    global _http_server
    if _http_server:
        _http_server.shutdown()
        _http_server = None

# --------------------------------------------------------------------------- #
#  OBS Event Hook
# --------------------------------------------------------------------------- #

def on_frontend_event(event):
    if event == obs.OBS_FRONTEND_EVENT_RECORDING_STOPPED:
        obs.timer_add(on_recording_stopped_delayed, 3000)


def on_recording_stopped_delayed():
    obs.timer_remove(on_recording_stopped_delayed)
    recording_path = get_last_recording_path()
    if recording_path:
        recording_path = apply_session_prefix(recording_path)
    set_status("Recording stopped. Generating summary...")
    threading.Thread(
        target=generate_summary_thread,
        args=(recording_path,),
        daemon=True
    ).start()

# --------------------------------------------------------------------------- #
#  Session name helpers
# --------------------------------------------------------------------------- #

def get_session_name():
    try:
        if os.path.isfile(SESSION_FILE):
            with open(SESSION_FILE, "r", encoding="utf-8") as fh:
                return fh.read().strip()
    except Exception:
        pass
    return ""


def apply_session_prefix(video_path):
    name = get_session_name()
    if not name:
        return video_path
    folder  = os.path.dirname(video_path)
    oldname = os.path.basename(video_path)
    if oldname.startswith(name + "_"):
        return video_path
    newname = name + "_" + oldname
    newpath = os.path.join(folder, newname)
    try:
        os.rename(video_path, newpath)
        print("[OBS AI Summary] Video renamed to: " + newname)
        return newpath
    except Exception as e:
        print("[OBS AI Summary] Could not rename video: " + str(e))
        return video_path

# --------------------------------------------------------------------------- #
#  Core logic
# --------------------------------------------------------------------------- #

def generate_summary_thread(recording_path):
    transcript = read_transcript(recording_path)
    if not transcript:
        set_status("ERROR: Transcript not found. Check recording folder in settings.")
        return

    set_status("Sending transcript to Groq...")
    summary = call_groq(transcript)
    if not summary:
        set_status("ERROR: Groq API call failed. Check your API key.")
        return

    out = build_summary_path(recording_path)
    try:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(summary)
        set_status("Done! Saved: " + os.path.basename(out))
    except Exception as e:
        set_status("ERROR writing file: " + str(e))


def get_last_recording_path():
    folder = recording_folder
    if not folder:
        try:
            folder = obs.obs_frontend_get_current_record_output_path()
        except Exception:
            pass

    if not folder or not os.path.isdir(folder):
        print("[OBS AI Summary] Recording folder not found: " + str(folder))
        return None

    exts = (".mp4", ".mkv", ".mov", ".flv", ".ts", ".avi")
    files = []
    for f in os.listdir(folder):
        if f.lower().endswith(exts):
            full = os.path.join(folder, f)
            files.append((os.path.getmtime(full), full))

    if not files:
        return None

    files.sort(reverse=True)
    latest = files[0][1]
    print("[OBS AI Summary] Latest recording: " + latest)
    return latest


def read_transcript(recording_path):
    candidates = []

    # Primary: match transcript to video filename
    if recording_path:
        candidates.append(os.path.splitext(recording_path)[0] + ".txt")

    print("[OBS AI Summary] Looking for transcript:")
    for p in candidates:
        print("[OBS AI Summary]   -> " + p + " exists=" + str(os.path.isfile(p)))

    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    txt = fh.read().strip()
                if txt:
                    return txt
            except Exception:
                continue

    # Fallback: any .txt in the same folder modified in the last 10 minutes
    if recording_path:
        folder = os.path.dirname(recording_path)
        now    = datetime.now().timestamp()
        for f in os.listdir(folder):
            if f.endswith(".txt") and "summary" not in f.lower():
                full = os.path.join(folder, f)
                if now - os.path.getmtime(full) < 600:
                    try:
                        with open(full, "r", encoding="utf-8") as fh:
                            txt = fh.read().strip()
                        if txt:
                            print("[OBS AI Summary] Using fallback transcript: " + f)
                            return txt
                    except Exception:
                        continue
    return None


def build_summary_path(recording_path):
    if recording_path:
        return os.path.splitext(recording_path)[0] + summary_suffix + ".txt"
    return os.path.join(
        os.path.expanduser("~"), "Desktop",
        "summary_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".txt"
    )


def call_groq(transcript_text):
    if not groq_api_key:
        return None

    name  = get_session_name()
    extra = ("\nSession: " + name) if name else ""
    if custom_prompt_extra:
        extra += "\nContext: " + custom_prompt_extra

    system_prompt = (
        "You are an expert meeting analyst. Given a transcript produce a plain-text summary with these sections:\n\n"
        "OVERVIEW\nA concise paragraph of what was discussed.\n\n"
        "KEY DECISIONS\nBulleted list of decisions made.\n\n"
        "ACTION POINTS\nBulleted list of actions/follow-ups with owner if known.\n\n"
        "PEOPLE MENTIONED\nNames of people mentioned.\n\n"
        "If a section is empty write: None identified."
    )

    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": "Summarise this transcript:" + extra + "\n\n---\n" + transcript_text + "\n---"}
        ],
        "temperature": 0.3,
        "max_tokens": 1500
    }

    try:
        data = json.dumps(payload).encode("utf-8")
        req  = urllib.request.Request(
            "https://api.groq.com/openai/v1/chat/completions",
            data=data,
            headers={
                "Content-Type":  "application/json",
                "Authorization": "Bearer " + groq_api_key,
                "User-Agent":    "Mozilla/5.0"
            },
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print("[OBS AI Summary] Groq error: " + body)
        set_status("ERROR HTTP " + str(e.code) + ": " + body[:150])
        return None
    except Exception as e:
        set_status("ERROR: " + str(e)[:120])
        return None

# --------------------------------------------------------------------------- #
#  Button callbacks
# --------------------------------------------------------------------------- #

def on_test_connection_clicked(props, prop):
    if not groq_api_key:
        set_status("ERROR: No API key entered.")
        return True
    set_status("Testing Groq connection...")

    def run():
        payload = {
            "model": "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": "Reply with only the word: OK"}],
            "max_tokens": 5
        }
        try:
            data = json.dumps(payload).encode("utf-8")
            req  = urllib.request.Request(
                "https://api.groq.com/openai/v1/chat/completions",
                data=data,
                headers={
                    "Content-Type":  "application/json",
                    "Authorization": "Bearer " + groq_api_key,
                    "User-Agent":    "Mozilla/5.0"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                reply  = result["choices"][0]["message"]["content"].strip()
                set_status("Connected! Groq says: " + reply)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            print("[OBS AI Summary] " + body)
            set_status("ERROR HTTP " + str(e.code) + ": " + body[:200])
        except Exception as e:
            set_status("ERROR: " + str(e)[:100])

    threading.Thread(target=run, daemon=True).start()
    return True


def on_manual_trigger_clicked(props, prop):
    set_status("Triggering summary generation...")
    threading.Thread(
        target=generate_summary_thread,
        args=(get_last_recording_path(),),
        daemon=True
    ).start()
    return True

# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def set_status(message):
    if settings_ref:
        try:
            obs.obs_data_set_string(settings_ref, "status_display", message)
        except Exception:
            pass
    print("[OBS AI Summary] " + message)
