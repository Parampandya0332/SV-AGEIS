"""WebSocket hub for real-time dashboard updates."""

import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List
import json
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


class WebSocketHub:
    """Manages WebSocket connections and broadcasts messages to all clients."""

    def __init__(self) -> None:
        self.connections: List[WebSocket] = []
        self._pending_frames: dict[WebSocket, dict[str, bytes]] = {}
        self._preview_senders: dict[WebSocket, asyncio.Task] = {}

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.connections.append(websocket)
        logger.info("WebSocket client connected. Total: %d", len(self.connections))

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.connections:
            self.connections.remove(websocket)
        self._pending_frames.pop(websocket, None)
        sender = self._preview_senders.pop(websocket, None)
        if sender is not None and sender is not asyncio.current_task():
            sender.cancel()
        logger.info(
            "WebSocket client disconnected. Total: %d", len(self.connections)
        )

    async def broadcast(self, data: dict) -> None:
        """Broadcast a JSON message to all connected clients."""
        if not self.connections:
            return
        message = json.dumps(data, default=str)
        disconnected: List[WebSocket] = []
        for ws in self.connections:
            try:
                await ws.send_text(message)
            except Exception:
                disconnected.append(ws)
        for ws in disconnected:
            self.disconnect(ws)

    async def send_frame(self, camera_id: str, frame_bytes: bytes, overlay: dict) -> None:
        """Send a JPEG and overlay coordinates without queuing frames for slow clients."""
        if not self.connections:
            return
        header = json.dumps(
            {"type": "camera_frame", "camera_id": camera_id, "overlay": overlay}
        ).encode()
        packet = len(header).to_bytes(4, "big") + header + frame_bytes

        for websocket in self.connections:
            pending = self._pending_frames.setdefault(websocket, {})
            pending[camera_id] = packet
            if websocket not in self._preview_senders:
                self._preview_senders[websocket] = asyncio.create_task(
                    self._send_previews(websocket, pending)
                )

    async def _send_previews(self, websocket: WebSocket, pending: dict[str, bytes]) -> None:
        try:
            while pending:
                camera_id = next(iter(pending))
                packet = pending.pop(camera_id)
                try:
                    await asyncio.wait_for(websocket.send_bytes(packet), timeout=0.2)
                except asyncio.TimeoutError:
                    logger.debug("Preview send timed out for camera %s", camera_id)
        except Exception:
            self.disconnect(websocket)
        finally:
            if self._preview_senders.get(websocket) is asyncio.current_task():
                self._preview_senders.pop(websocket)


hub = WebSocketHub()


@router.websocket("/ws/dashboard")
async def websocket_dashboard(websocket: WebSocket) -> None:
    """WebSocket endpoint for the live dashboard."""
    await hub.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            
            if msg.get("type") == "set_quality":
                camera_id = msg.get("camera_id")
                quality = msg.get("quality")
                manager = getattr(websocket.app.state, "camera_manager", None)
                if manager and camera_id and quality:
                    manager.update_stream_quality(camera_id, quality)
            
            logger.debug("Received WebSocket message: %s", msg)
    except WebSocketDisconnect:
        hub.disconnect(websocket)
