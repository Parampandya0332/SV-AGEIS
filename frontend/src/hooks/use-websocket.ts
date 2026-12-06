"use client";

import { useEffect, useRef, useCallback } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { WS_URL } from "@/lib/utils";
import { useAlertStore, type AlertStore } from "@/stores/alert-store";
import { useCameraStore, type CameraStore, type PreviewOverlay } from "@/stores/camera-store";
import { useUIStore, type UIStore } from "@/stores/ui-store";

/**
 * Decode a binary WebSocket frame sent by the backend.
 *
 * Protocol: 4-byte big-endian header length + JSON header + JPEG bytes
 * Header JSON: { "type": "camera_frame", "camera_id": "CAM-XXXX" }
 */
function decodeBinaryFrame(data: ArrayBuffer): { cameraId: string; jpeg: Blob; overlay?: PreviewOverlay } | null {
  try {
    const view = new DataView(data);
    if (data.byteLength < 4) return null;

    // First 4 bytes: header length (big-endian)
    const headerLen = view.getUint32(0, false);
    if (data.byteLength < 4 + headerLen) return null;

    // Next 'headerLen' bytes: JSON header
    const headerBytes = new Uint8Array(data, 4, headerLen);
    const headerStr = new TextDecoder().decode(headerBytes);
    const header = JSON.parse(headerStr);

    if (header.type !== "camera_frame" || !header.camera_id) return null;

    // Remaining bytes: JPEG payload
    const jpeg = new Blob([new Uint8Array(data, 4 + headerLen)], { type: "image/jpeg" });
    return { cameraId: header.camera_id, jpeg, overlay: header.overlay };
  } catch {
    return null;
  }
}

export function useWebSocket() {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeout = useRef<ReturnType<typeof setTimeout> | null>(null);
  const reconnectDelay = useRef(1000);
  const connectRef = useRef<() => void>(() => {});

  const addAlert = useAlertStore((s: AlertStore) => s.addAlert);
  const updateAlert = useAlertStore((s: AlertStore) => s.updateAlert);
  const updateMetrics = useCameraStore((s: CameraStore) => s.updateMetrics);
  const setFrame = useCameraStore((s: CameraStore) => s.setFrame);
  const qc = useQueryClient();
  const setWsStatus = useUIStore((s: UIStore) => s.setWsStatus);

  const connect = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN || wsRef.current?.readyState === WebSocket.CONNECTING) return;

    setWsStatus("connecting");
    const ws = new WebSocket(WS_URL);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    ws.onopen = () => {
      setWsStatus("connected");
      reconnectDelay.current = 1000;
      console.log("Dashboard WebSocket: Connected");

      // Sync quality settings immediately on connect
      const currentQuality = useCameraStore.getState().streamQuality;
      Object.entries(currentQuality).forEach(([cid, q]) => {
        ws.send(JSON.stringify({
          type: "set_quality",
          camera_id: cid,
          quality: q
        }));
      });
    };

    ws.onmessage = (event) => {
      try {
        // 1. Handle JSON messages
        if (typeof event.data === "string") {
          const msg = JSON.parse(event.data);
          
          if (msg.type === "metrics_update") {
            updateMetrics(msg.camera_id, msg.metrics);
          } else if (msg.type === "new_alert") {
            addAlert(msg.alert);
            qc.invalidateQueries({ queryKey: ["stats"] });
            qc.invalidateQueries({ queryKey: ["alerts"] });
          } else if (msg.type === "alert_validated") {
            updateAlert(msg.alert_id, { status: "validated", dispatched_service: msg.service });
            qc.invalidateQueries({ queryKey: ["stats"] });
          } else if (msg.type === "alert_dismissed") {
            updateAlert(msg.alert_id, { status: "dismissed" });
            qc.invalidateQueries({ queryKey: ["stats"] });
          } else if (msg.type === "camera_status_update") {
            qc.invalidateQueries({ queryKey: ["cameras"] });
            qc.invalidateQueries({ queryKey: ["stats"] });
            qc.invalidateQueries({ queryKey: ["thresholds"] });
            if (msg.camera_id) {
              qc.invalidateQueries({ queryKey: ["camera", msg.camera_id] });
              if (msg.deleted || msg.is_active === false) {
                useCameraStore.getState().clearFrame(msg.camera_id);
                useCameraStore.getState().clearMetrics(msg.camera_id);
              }
            }
          }
          return;
        }

        // 2. Handle Binary (Frame) messages
        if (event.data instanceof ArrayBuffer) {
          const result = decodeBinaryFrame(event.data);
          if (result) {
            setFrame(result.cameraId, result.jpeg, result.overlay);
          }
        }
      } catch (err) {
        console.warn("WebSocket parse error:", err);
      }
    };

    ws.onclose = () => {
      if (wsRef.current !== ws) return;
      wsRef.current = null;
      const cameraStore = useCameraStore.getState();
      for (const id of Object.keys(cameraStore.frames)) cameraStore.clearFrame(id);
      for (const id of Object.keys(cameraStore.liveMetrics)) cameraStore.clearMetrics(id);
      setWsStatus("disconnected");
      reconnectTimeout.current = setTimeout(() => {
        reconnectDelay.current = Math.min(reconnectDelay.current * 2, 30000);
        connectRef.current(); // Safe recursion via ref
      }, reconnectDelay.current);
    };

    ws.onerror = () => {
      ws.close();
    };
  }, [addAlert, updateAlert, updateMetrics, setFrame, setWsStatus, qc]);

  // Sync ref with latest callback
  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimeout.current) clearTimeout(reconnectTimeout.current);
      const ws = wsRef.current;
      wsRef.current = null;
      ws?.close();
    };
  }, [connect]);

  // Synchronize stream quality preferences with backend
  const streamQuality = useCameraStore((s: CameraStore) => s.streamQuality);
  const lastSentQuality = useRef<Record<string, string>>({});

  useEffect(() => {
    Object.entries(streamQuality).forEach(([cameraId, quality]) => {
      // Only send if it changed or hasn't been sent yet
      if (wsRef.current?.readyState === WebSocket.OPEN && lastSentQuality.current[cameraId] !== quality) {
        console.log(`📡 WS: Setting quality for ${cameraId} to ${quality}`);
        wsRef.current.send(JSON.stringify({
          type: "set_quality",
          camera_id: cameraId,
          quality: quality
        }));
        lastSentQuality.current[cameraId] = quality;
      }
    });
  }, [streamQuality]);

  return wsRef;
}
