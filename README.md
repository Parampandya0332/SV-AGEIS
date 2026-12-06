# Intelligent Surveillance System — SV-AGEIS

SV-AGEIS is a Phase-II undergraduate prototype that brings camera previews, computer-vision measurements and operator-reviewed alerts into a local web dashboard. It accepts USB webcams, reachable RTSP streams and uploaded recordings. The backend analyses selected frames while a separate preview path keeps the live view responsive.

| Feature | What the prototype provides |
| --- | --- |
| Camera monitoring | Add, start and stop camera sources. View live previews and recent measurements. |
| People and lighting | Count detected people and estimate scene brightness to flag crowding or poor visibility. |
| Activity cues | Flag possible violence, falls and close-proximity interactions for human review. Bounding boxes and pose cues cannot establish intent. |
| Known Faces | Compare visible faces with an enrolled, consented gallery using YuNet and SFace. |
| Operator review | Review, validate or dismiss alerts. The application records these actions locally. |
| Historical analytics | View hourly risk points and their calculation over seven days. |

## Architecture

```mermaid
flowchart LR
    A[Webcam / RTSP / Recording] --> B[OpenCV capture]
    B --> C[Preview and face matching]
    B --> D[Frame analysis]
    D --> E[Thresholds and recent-frame checks]
    E --> F[Operator alert review]
    D --> G[(SQLite)]
    F --> G
    C --> H[FastAPI REST and WebSocket]
    G --> H
    H --> I[Next.js dashboard]
```

The backend uses Python, FastAPI, OpenCV, Ultralytics YOLO, MediaPipe, PyTorch and SQLAlchemy. The frontend uses Next.js, TypeScript, Tailwind CSS and Recharts. The optional Gemma integration can add context to selected incident frames when an endpoint and credentials are configured.

## Run locally on Windows

Use Python **3.11** and Node.js **20.9 or newer**. Run the commands from the extracted or cloned project directory. Keep the two terminals open.

### Model files

Obtain the team checkpoint separately and place it at `models/new/best.pt`. If the project already has that checkpoint, keep using that copy. The standard people detector resolves `yolov8n.pt` from the backend directory and Ultralytics can download the standard checkpoint on first use. The optional Known Faces feature uses these two OpenCV Zoo models:

- [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) → `models/face/face_detection_yunet_2023mar.onnx`
- [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) → `models/face/face_recognition_sface_2021dec.onnx`

The action classifier can also download its standard TorchVision R3D-18 weights on the first run.

Keep local face photographs under `known_faces/<person-name>/`, or enrol them through **Known Faces** in the app. Use photographs only with the person's permission.

### Terminal 1 · Backend

```powershell
py -3.11 -m venv .venv
cd backend
& ..\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The API reference is at [localhost:8000/docs](http://localhost:8000/docs). SQLite is created inside the backend directory. Set any optional provider credentials in the local `backend/.env` file.

### Terminal 2 · Frontend

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open [localhost:3000](http://localhost:3000). On **Cameras**, select **Add Camera / Video**, enter `0` for the default webcam or a reachable RTSP URL, then start the camera. For recorded footage, select the upload option. A Hikvision recorder can supply a standard RTSP feed on its configured port and channel. The source requires the recorder's stream credentials and network reachability from the backend.

## How the risk score works

For each recorded hour of day in the rolling seven-day window, the backend combines camera snapshots and calculates:

**Risk points = 0.1 × average people count + 2 × number of violence-flagged snapshots**

Four violence flags and an average people count of five give **8.5 points (High)**. The highest hourly score sets the historical risk level. Fall and close-proximity flags contribute to the displayed detection count. Repeated flags can contribute more than once, and a heavily monitored hour can accumulate more points. The dashboard therefore shows points and observed hours of day.

**Team:** Param Pandya, Ved Patel, and Aagam Jain.

**Project guide:** Dr. Kishor Upla, Department of Electronics Engineering, SVNIT Surat.

The project builds on the original [Rakshak repository](https://github.com/Awesome06/Rakshak). Review the upstream terms before redistributing third-party weights. Keep camera credentials, databases, enrolled face images and recordings out of version control.
