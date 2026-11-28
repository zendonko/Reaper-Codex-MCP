"""Local REAPER retrospective capture. Python 3.10+, no pip packages."""
import argparse
from array import array
import base64
import ctypes
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
import wave

ROOT = Path(__file__).resolve().parent
PROTOCOL = "2025-06-18"
TOOL = {
    "name": "capture_recent_audio",
    "description": "Capture the most recent live audio from REAPER's Codex Guitar History effect. Returns a local stereo WAV path, actual duration, sample rate and peak level. Request promptly after playing.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "seconds": {"type": "integer", "minimum": 1, "maximum": 70},
            "analyze_phrase": {"type": "boolean", "description": "For tune guessing, estimate attack times and simultaneous candidate pitches (requires NumPy)."},
            "include_audio": {"type": "boolean", "description": "Also transfer the WAV as MCP audio content. Limited to 10 seconds."},
        },
        "additionalProperties": False,
    },
}


def configuration():
    path = ROOT / "config.json"
    if not path.exists():
        path = ROOT / "config.example.json"
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lua_string(value):
    # Decimal byte escapes work with Unicode Windows paths and Lua syntax characters.
    return '"' + "".join("\\%03d" % byte for byte in str(value).encode()) + '"'


def capture(args):
    settings = configuration()
    seconds = args.get("seconds", settings["default_seconds"])
    include = args.get("include_audio", settings["return_audio"])
    analyze_phrase = args.get("analyze_phrase", False)
    if set(args) - {"seconds", "include_audio", "analyze_phrase"} or type(analyze_phrase) is not bool or type(seconds) is not int or not 1 <= seconds <= 70 or type(include) is not bool:
        raise ValueError("Expected seconds 1..70 and boolean include_audio.")
    if include and seconds > 10:
        raise ValueError("Inline audio supports up to 10 seconds. Use include_audio=false for longer clips.")
    exe = Path(settings["reaper_exe"] or Path(os.environ["ProgramFiles"]) / "REAPER (x64)" / "reaper.exe")
    if not exe.is_file():
        raise ValueError("Set reaper_exe in config.json to the installed REAPER executable.")
    if not ctypes.windll.user32.FindWindowW("REAPERwnd", None):
        raise ValueError("Open the guitar project in REAPER first.")
    folder = Path(settings["clips_dir"] or Path(tempfile.gettempdir()) / "reaper-codex-mcp" / "clips").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / (uuid.uuid4().hex + ".wav")
    with tempfile.TemporaryDirectory(prefix="reaper-codex-") as tmp:
        script = Path(tmp) / "request.lua"
        error_file = Path(tmp) / "error.txt"
        source = (ROOT / "request.lua").read_text(encoding="utf-8")
        prefix = "\n".join([
            "local module_path = " + lua_string(ROOT / "capture.lua"),
            "local output_path = " + lua_string(output),
            "local error_path = " + lua_string(error_file),
            "local seconds = " + str(seconds),
        ])
        script.write_text(prefix + "\n" + source, encoding="utf-8")
        subprocess.Popen([str(exe), "-nonewinst", str(script)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while not output.exists():
            if error_file.exists():
                raise ValueError(error_file.read_text(encoding="utf-8", errors="replace"))
            if time.monotonic() > deadline:
                raise TimeoutError("REAPER did not answer. Check the active project and close modal dialogs.")
            time.sleep(0.05)
    with wave.open(str(output), "rb") as wav:
        rate, frames = wav.getframerate(), wav.getnframes()
        samples = array("h", wav.readframes(frames))
    peak = max(abs(max(samples)), abs(min(samples))) / 32768
    metadata = {"path": str(output), "duration_seconds": round(frames/rate, 3), "sample_rate": rate,
                "channels": 2, "peak_dbfs": round(20*math.log10(peak), 1) if peak else None}
    if analyze_phrase:
        from phrases import analyze
        metadata["attacks"] = analyze(output)
    result = [{"type": "text", "text": json.dumps(metadata, ensure_ascii=False)}]
    if include:
        result.append({"type": "audio", "mimeType": "audio/wav",
                       "data": base64.b64encode(output.read_bytes()).decode("ascii")})
    return result


def dispatch(msg):
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in msg:
        return None
    reply = {"jsonrpc": "2.0", "id": msg["id"]}
    method, params = msg.get("method"), msg.get("params", {})
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "reaper-codex-mcp", "version": "1.1.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [TOOL]}
    elif method == "tools/call":
        if not isinstance(params, dict) or params.get("name") != TOOL["name"] or not isinstance(params.get("arguments", {}), dict):
            return {**reply, "error": {"code": -32602, "message": "Invalid tool name or arguments"}}
        try:
            result = {"content": capture(params.get("arguments", {}))}
        except Exception as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return {**reply, "error": {"code": -32601, "message": "Unknown method"}}
    return {**reply, "result": result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", type=int, metavar="SECONDS", help="save a WAV without an MCP client")
    args = parser.parse_args()
    if args.capture is not None:
        print(capture({"seconds": args.capture, "include_audio": False})[0]["text"])
        return
    for line in sys.stdin.buffer:
        try:
            response = dispatch(json.loads(line))
        except (ValueError, UnicodeError):
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Invalid JSON"}}
        if response is not None:
            print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
