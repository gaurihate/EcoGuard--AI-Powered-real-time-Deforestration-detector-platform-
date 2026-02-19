
from ultralytics import YOLO
model = YOLO("best.pt")
model.predict(source="output\images\satellite_20250423_123438.jpg", save=False)
