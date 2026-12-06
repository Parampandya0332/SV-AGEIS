from ultralytics import YOLO

if __name__ == "__main__":
    print("Downloading YOLOv8n model...")
    model = YOLO("yolov8n.pt")
    print(f"Model loaded successfully: {model.ckpt_path}")
    print("Model weights are cached and ready for use.")
