# DOG

Care assistant on a Raspberry Pi with a Unitree GO2 Edu.

```
Tauri + React  ->  Python + FastAPI (+ SQLite)  <-  C++ Vision (webcam)
                                                <-  C++ Unitree SDK2 (planned)
```

## Frontend
```
cd frontend && npm install && npm run dev
```

## Backend (Python)
```
cd backend/python
python -m venv .venv && .venv\Scripts\activate    # Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                            # Linux: cp
uvicorn app.main:app --reload                     # docs: /docs
pytest
```
SQLite file: `backend/python/data/dog.db` (created on start, git-ignored; override with `DOG_DATABASE_PATH`). Stored events: `GET /api/events`.

API (see `/docs`): create profile `POST /api/clients {name}`, login `POST /api/auth/login {name}` (name only, unique names, returns bearer token), then `exercises`, `medication-schedules`, `medication-logs` per client.
Medication alarm: at the scheduled time the backend pushes `medication_alarm` on `ws://localhost:8000/api/ws/client?token=...`; the frontend answers `{"type":"medication_response","log_id":1,"status":"taken"|"not_taken"}`; unanswered after 30 min = `missed`. Set `DOG_TIMEZONE=Europe/Amsterdam` in `.env`.

Voice: put `DOG_NOVA_API_KEY=...` in `backend/python/.env`. `POST /api/voice/command` takes a 16 kHz mono WAV (`Content-Type: audio/wav`), transcribes it with Nova, understands "ja, genomen" / "nee, nog niet" (also English) and answers the pending dose. Free-form commands: `POST /api/voice/assistant` (speech, then a Nova chat model, `DOG_NOVA_CHAT_MODEL`) with the system prompt in `backend/python/prompts/voice_assistant.md`, edit it any time (no restart). The assistant remembers only the last few exchanges (RAM, `DOG_VOICE_HISTORY_TURNS=3`, `_CHARS=1200`, `_IDLE_S=180`); `?new_session=true`, `DELETE /api/voice/assistant/history` and logout reset it. Spoken replies: `POST /api/voice/speak {text}` returns WAV (Nova voice Lotte, `DOG_NOVA_TTS_VOICE`); repeated phrases come from a RAM cache (`DOG_TTS_CACHE_MB=32`, 0 = off, header `X-TTS-Cache`). Only the key stays on the server; audio is not stored.

## Vision (C++, Debian / Pi 5)
```
sudo apt install build-essential cmake git libopencv-dev v4l-utils
cd backend/cpp/vision
cmake -B build -S . && cmake --build build -j4
ctest --test-dir build --output-on-failure
```
Needs `models/yolov8n-pose.onnx` (`yolo export model=yolov8n-pose.pt format=onnx imgsz=320`; YOLOv8 is AGPL-3.0).

```
./build/dog_vision --device /dev/video0 --print
./build/dog_vision --video sample.mp4 --print     # no camera
```
Webcam: USB (UVC), MJPG 640x480. Check with `v4l2-ctl --list-formats-ext`. Tuning: `--infer-fps`, `--model-size`, `--help`.


Each C++ service is a **WebSocket client** that connects to the backend on localhost and sends JSON text frames.
**Services never send images or video.** Only events and health data cross this boundary; camera frames stay
inside the vision process.

Endpoint: `ws://127.0.0.1:8000/api/ws/services/<name>` where `<name>` is `vision` (later also `robot`).
Python side: [`app/api/routes/ws_services.py`](../backend/python/app/api/routes/ws_services.py),
schemas in [`app/schemas/events.py`](../backend/python/app/schemas/events.py) (the source of truth).

## Envelope

```json
{ "v": 1, "type": "posture_changed", "ts": 1765274400123, "seq": 12, "source": "vision", "payload": { } }
```

| field | meaning |
|---|---|
| `v` | protocol version, currently `1` |
| `type` | message type, see below |
| `ts` | sender clock, unix **milliseconds**. For state changes: when the new state *started* |
| `seq` | counter per connection, starts at 0 on every (re)connect |
| `source` | service name |
| `payload` | type-specific object. Unknown extra payload fields are ignored by the backend |

## Connection rules

1. The first message must be `hello`. The backend closes the socket (code 1008) on anything else or on an unsupported `protocol`.
2. After `hello`, send a `heartbeat` about **every 1 s**. The backend treats a service as `stale` after 5 s without any message.
3. Invalid messages get `{"type":"error","message":"..."}` back; the connection stays open.
4. The service reconnects by itself (backoff 0.5 s up to 5 s). **On every reconnect it sends `hello` followed by its current state**
   (a snapshot), not the events it missed. Messages produced while disconnected are dropped.

## Messages: vision -> backend

### `hello`
```json
{ "service": "vision", "version": "0.1.0", "protocol": 1,
  "camera": { "device": "/dev/video0", "width": 640, "height": 480 } }
```

### `heartbeat`
```json
{ "state": "ok", "camera_state": "streaming", "camera_fps": 24.8, "inference_fps": 5.0, "message": "" }
```
`state`: `ok` | `degraded` (e.g. no camera frames) | `error` (e.g. model failed to load).
`camera_state`: `streaming` | `disconnected`.

### `person_present`
```json
{ "present": true }
```
Sent when a person has been seen (or absent) for several consecutive analysed frames. While nobody is present, posture is `unknown`.

### `posture_changed`
```json
{ "posture": "lying", "previous": "upright", "confidence": 0.91, "torso_angle": 78.5 }
```
`posture`: `upright` | `sitting` | `lying` | `unknown` (person seen, torso not clearly visible).
`torso_angle`: degrees between the shoulder-hip line and vertical (0 = upright, 90 = horizontal), optional.
Only sent after the new posture was stable for several frames (default 3 at 5 analyses/s, about 0.6 s).

### `fault`
```json
{ "code": "model_load_failed", "message": "cannot load pose model 'models/yolov8n-pose.onnx'" }
```

## Responsibilities

| Concern | Owner |
|---|---|
| Camera capture, pose estimation, posture classification, debouncing | C++ vision |
| **Fall decision** (upright -> lying shortly after, lying for > 3 s, confirmation/cancel window), alarms, SMS | Python |
| Persistence of events | Python (SQLite) |
| Live video in the UI | not part of this protocol; a later, explicit feature if wanted |

Python owns the fall rule so it can change without rebuilding C++ and can be tested from recorded event sequences.
The Reva prototype rule, for reference: lying detected within 2 s after being upright, and still lying 3 s later.