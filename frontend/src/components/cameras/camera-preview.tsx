import { useCameraStore } from "@/stores/camera-store";

export function CameraPreview({ cameraId, name }: { cameraId: string; name: string }) {
  const frame = useCameraStore((state) => state.frames[cameraId]);
  if (!frame) return null;

  const ratio = frame.overlay?.aspectRatio ?? 16 / 9;
  const labelClass = "absolute whitespace-nowrap rounded bg-neutral-950/80 px-1.5 py-0.5 text-[11px] leading-tight font-normal text-white";

  return (
    <div className="pointer-events-none absolute inset-0 flex items-center justify-center" style={{ fontFamily: "Arial, sans-serif" }}>
      <div className="relative" style={{ width: `${Math.min(100, ratio * 56.25)}%`, aspectRatio: ratio }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={frame.url} alt={name} className="absolute inset-0 h-full w-full object-contain" />
        {frame.overlay?.events.map(({ bbox: [x1, y1, x2, y2], label, color, class_name: detectionClass }, index) => (
          <div
            key={`${label}-${index}`}
            className={`absolute border ${detectionClass === "person" ? "border-red-500" : ""}`}
            style={{
              left: `${x1 * 100}%`, top: `${y1 * 100}%`,
              width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%`,
              borderColor: detectionClass === "person" ? undefined : color,
            }}
          >
            <span className={labelClass}>{label}</span>
          </div>
        ))}
        {frame.overlay?.faces.map(({ name, recognized, confidence, bbox: [x1, y1, x2, y2] }, index) => {
          const center = Math.max(0, Math.min(1, (x1 + x2) / 2));
          const labelPosition = center < 0.22 ? "left-0" : center > 0.78 ? "right-0" : "-translate-x-1/2";
          const above = y1 >= 0.08;
          return (
            <div key={`${name}-${index}`}>
              <div
                className={`absolute border ${recognized ? "border-green-500" : "border-red-500"}`}
                style={{
                  left: `${x1 * 100}%`, top: `${y1 * 100}%`,
                  width: `${(x2 - x1) * 100}%`, height: `${(y2 - y1) * 100}%`,
                }}
              />
              <span
                className={`${labelClass} ${labelPosition} ${above ? "-translate-y-full" : ""}`}
                style={{
                  left: center >= 0.22 && center <= 0.78 ? `${center * 100}%` : undefined,
                  top: `${(above ? y1 - 0.01 : Math.min(0.93, y2 + 0.01)) * 100}%`,
                }}
              >
                {recognized ? `${name} detected` : "Unknown"}
                {typeof confidence === "number" && ` (${confidence.toFixed(2)})`}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
