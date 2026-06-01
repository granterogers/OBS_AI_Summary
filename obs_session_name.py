"""
OBS Session Name Script
=======================
Runs a tiny local HTTP server that receives a session/customer name
from the obs_session_dock.html browser dock.

When recording stops, renames the output video file to include the
session name as a prefix, e.g:
  AcmeCorp_2026-05-29_16-46-53.mp4

The obs_ai_summary.py script will automatically pick up the same name
and apply it to the transcript and summary files.

INSTALL:
  1. Save this file somewhere (e.g. C:\OBS Scripts\obs_session_name.py)
  2. Save obs_session_dock.html to the same folder
  3. In OBS: Tools -> Scripts -> click + -> select this file
  4. In OBS: View -> Docks -> Custom Browser Docks
       Name: Session Name
       URL:  file:///C:/OBS Scripts/obs_session_dock.html
  5. Fill in your recording folder path in the settings panel
"""

import obspython as obs
import os
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from datetime import datetime

# --------------------------------------------------------------------------- #
#  State
# --------------------------------------------------------------------------- #

settings_ref     = None
recording_folder = ""
_http_server     = None

SESSION_FILE = os.path.join(os.path.expanduser("~"), ".obs_session_name.txt")
INVALID_CHARS = set('\\/: *?"<>|')

# --------------------------------------------------------------------------- #
#  HTTP server  (receives session name from dock)
# --------------------------------------------------------------------------- #

class SessionHandler(BaseHTTPRequestHandler):

    def do_OPTIONS(self):
        self._respond(200)

    def do_POST(self):
        if self.path != "/session":
            self._respond(404)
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
            print("[Session Name] Set to: " + label)
            set_status("Session name: " + label if name else "No session name set")
            self._respond(200)
        except Exception as e:
            print("[Session Name] Handler error: " + str(e))
            self._respond(500)

    def _respond(self, code):
        self.send_response(code)
        self.send_header("Access-Control-Allow-Origin",  "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"OK")

    def log_message(self, fmt, *args):
        pass


def start_server():
    global _http_server
    try:
        _http_server = HTTPServer(("127.0.0.1", 42424), SessionHandler)
        _http_server.serve_forever()
    except Exception as e:
        print("[Session Name] Server error: " + str(e))

# --------------------------------------------------------------------------- #
#  OBS Script Lifecycle
# --------------------------------------------------------------------------- #

def script_description():
    return (
        "<h2>Session Name</h2>"
        "<p>Sets a customer/project name prefix for all OBS output files.</p>"
        "<p>Use the <b>Session Name dock</b> (View -> Docks -> Custom Browser Docks) "
        "to set the name from the main OBS window.</p>"
        "<hr/>"
        "<p>Works alongside <b>obs_ai_summary.py</b> — both scripts share the same session name.</p>"
    )


def script_properties():
    props = obs.obs_properties_create()

    obs.obs_properties_add_text(
        props, "recording_folder",
        "OBS Recording Folder  (e.g. C:\\Users\\grant.rogers\\Videos)",
        obs.OBS_TEXT_DEFAULT
    )

    obs.obs_properties_add_button(
        props, "clear_session",
        "Clear Session Name Now",
        on_clear_clicked
    )

    obs.obs_properties_add_text(
        props, "status_display",
        "Status",
        obs.OBS_TEXT_DEFAULT
    )

    return props


def script_defaults(settings):
    obs.obs_data_set_default_string(settings, "status_display", "No session name set")


def script_update(settings):
    global recording_folder, settings_ref
    settings_ref     = settings
    recording_folder = obs.obs_data_get_string(settings, "recording_folder").strip()


def script_load(settings):
    obs.obs_frontend_add_event_callback(on_frontend_event)
    threading.Thread(target=start_server, daemon=True).start()
    print("[Session Name] Server started on port 42424")
    # Show current session name on load
    name = get_session_name()
    set_status("Session name: " + name if name else "No session name set")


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
        obs.timer_add(on_recording_stopped_delayed, 2000)


def on_recording_stopped_delayed():
    obs.timer_remove(on_recording_stopped_delayed)
    name = get_session_name()
    if not name:
        print("[Session Name] No session name set — skipping rename.")
        return
    video_path = get_latest_video()
    if not video_path:
        print("[Session Name] No video file found to rename.")
        return
    renamed = apply_prefix(video_path, name)
    if renamed != video_path:
        set_status("Renamed: " + os.path.basename(renamed))

# --------------------------------------------------------------------------- #
#  Helpers
# --------------------------------------------------------------------------- #

def get_session_name():
    try:
        if os.path.isfile(SESSION_FILE):
            with open(SESSION_FILE, "r", encoding="utf-8") as fh:
                return fh.read().strip()
    except Exception:
        pass
    return ""


def get_latest_video():
    folder = recording_folder
    if not folder:
        try:
            folder = obs.obs_frontend_get_current_record_output_path()
        except Exception:
            pass

    if not folder or not os.path.isdir(folder):
        print("[Session Name] Recording folder not found: " + str(folder))
        return None

    exts  = (".mp4", ".mkv", ".mov", ".flv", ".ts", ".avi")
    files = []
    for f in os.listdir(folder):
        if f.lower().endswith(exts):
            full = os.path.join(folder, f)
            files.append((os.path.getmtime(full), full))

    if not files:
        return None

    files.sort(reverse=True)
    return files[0][1]


def apply_prefix(video_path, name):
    folder  = os.path.dirname(video_path)
    oldname = os.path.basename(video_path)

    if oldname.startswith(name + "_"):
        return video_path  # already prefixed

    newname = name + "_" + oldname
    newpath = os.path.join(folder, newname)
    try:
        os.rename(video_path, newpath)
        print("[Session Name] Renamed video to: " + newname)
    except Exception as e:
        print("[Session Name] Video rename failed: " + str(e))
        return video_path

    # Also rename the matching transcript .txt if it exists
    old_txt = os.path.splitext(video_path)[0] + ".txt"
    new_txt = os.path.splitext(newpath)[0] + ".txt"
    if os.path.isfile(old_txt):
        try:
            os.rename(old_txt, new_txt)
            print("[Session Name] Renamed transcript to: " + os.path.basename(new_txt))
        except Exception as e:
            print("[Session Name] Transcript rename failed: " + str(e))
    else:
        print("[Session Name] No transcript found to rename: " + old_txt)

    return newpath


def on_clear_clicked(props, prop):
    try:
        with open(SESSION_FILE, "w", encoding="utf-8") as fh:
            fh.write("")
    except Exception:
        pass
    set_status("No session name set")
    print("[Session Name] Cleared.")
    return True


def set_status(message):
    if settings_ref:
        try:
            obs.obs_data_set_string(settings_ref, "status_display", message)
        except Exception:
            pass
    print("[Session Name] " + message)
