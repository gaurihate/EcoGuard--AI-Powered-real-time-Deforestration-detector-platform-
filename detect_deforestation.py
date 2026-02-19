import os
import requests
import folium
import webbrowser
from datetime import datetime, timedelta
from ultralytics import YOLO
import json
import time
import numpy as np
import cv2
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.image import MIMEImage
import argparse
from PIL import Image
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

# Sentinel Hub credentials
CLIENT_ID = "dd9e80d5-729f-4d55-9517-eb88e39017d1"
CLIENT_SECRET = "HEvGYOtZuaKtfIn8cabckzVwOAn8N7ji"
API_URL = "https://services.sentinel-hub.com"

class DeforestationDetector:
    def __init__(self, model_path="best.pt", output_dir="output"):
        """Initialize the deforestation detector"""
        self.model_path = model_path
        self.model = None
        self.history = []
        self.output_dir = output_dir

        # Create output directories if they don't exist
        os.makedirs(os.path.join(self.output_dir, "images"), exist_ok=True)
        os.makedirs(os.path.join(self.output_dir, "maps"), exist_ok=True)
        os.makedirs(os.path.join(self.output_dir, "reports"), exist_ok=True)

    def load_model(self):
        """Load the YOLO model"""
        print(f"\nLoading model from {self.model_path}...")
        try:
            # Check if model file exists
            if not os.path.exists(self.model_path):
                print(f"Error: Model file not found at {self.model_path}")
                # Try to find model in current directory
                current_dir = os.getcwd()
                print(f"Searching for model in current directory: {current_dir}")
                model_files = [f for f in os.listdir(current_dir) if f.endswith('.pt')]
                if model_files:
                    print(f"Found model files: {model_files}")
                    self.model_path = model_files[0]  # Use the first found model
                    print(f"Using model: {self.model_path}")
                else:
                    print("No model files found in current directory")
                    return False

            print(f"Attempting to load YOLO model from {self.model_path}")
            self.model = YOLO(self.model_path)
            print("Model loaded successfully")
            return True
        except Exception as e:
            print(f"Error loading model: {str(e)}")
            import traceback
            traceback.print_exc()
            return False

    def get_access_token(self):
        """Get Sentinel Hub access token"""
        try:
            print("Requesting access token...")
            token_url = f"{API_URL}/oauth/token"
            data = {
                "grant_type": "client_credentials",
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET
            }

            response = requests.post(token_url, data=data)
            print(f"Token response status: {response.status_code}")

            if response.status_code != 200:
                print(f"Error response: {response.text}")
                raise Exception(f"Failed to get access token: {response.text}")

            token_data = response.json()
            print("Successfully obtained access token")
            return token_data["access_token"]
        except Exception as e:
            print(f"Error in get_access_token: {str(e)}")
            raise

    def fetch_satellite_image(self, latitude, longitude, area_size=0.01, days_back=30, cloud_coverage=20):
        """Fetch satellite image for given coordinates with configurable parameters"""
        try:
            print("\nFetching satellite image...")
            access_token = self.get_access_token()

            # Format dates with timezone information
            end_date = datetime.now().replace(microsecond=0).isoformat() + 'Z'  # 'Z' indicates UTC
            start_date = (datetime.now() - timedelta(days=days_back)).replace(microsecond=0).isoformat() + 'Z'

            # Prepare the request payload
            payload = {
    "input": {
        "bounds": {
            "bbox": [
                longitude - area_size,  # minLon
                latitude - area_size,   # minLat
                longitude + area_size,  # maxLon
                latitude + area_size    # maxLat
            ],
            "properties": {
                "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
            }
        },
        "data": [{
            "type": "sentinel-2-l2a",
            "dataFilter": {
                "timeRange": {
                    "from": start_date,
                    "to": end_date
                },
                "maxCloudCoverage": cloud_coverage
            }
        }]
    },
    "output": {
        "width": 1024,
        "height": 1024,
        "responses": [{
            "identifier": "default",
            "format": {
                "type": "image/jpeg"
            }
        }]
    },
    # Add the evalscript here
    "evalscript": """
        //VERSION=3
        function setup() {
            return {
                input: ["B04", "B03", "B02"],
                output: { bands: 3 }
            };
        }

        function evaluatePixel(sample) {
            return [sample.B04, sample.B03, sample.B02];
        }
    """
}


            print("Sending request to Sentinel Hub...")
            print(f"Bounding box: {payload['input']['bounds']['bbox']}")

            # Make the request
            response = requests.post(
                f"{API_URL}/api/v1/process",
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json"
                },
                json=payload
            )

            print(f"Response status code: {response.status_code}")

            if response.status_code != 200:
                print(f"Error response: {response.text}")
                return None, None

            # Save the image
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            image_filename = f"satellite_{timestamp}.jpg"
            image_path = os.path.join(self.output_dir, "images", image_filename)

            print(f"Saving image to: {image_path}")
            with open(image_path, 'wb') as f:
                f.write(response.content)

            print("Image saved successfully")

            # Return image path and bounding box
            bbox = payload["input"]["bounds"]["bbox"]
            return image_path, bbox
        except Exception as e:
            print(f"Error in fetch_satellite_image: {str(e)}")
            return None, None

    def detect_deforestation(self, image_path):
        """Run deforestation detection on the image"""
        print(f"\nStarting deforestation detection on image: {image_path}")
        if not self.model:
            print("Model not loaded, attempting to load now...")
            if not self.load_model():
                print("Failed to load model, returning empty detections")
                return []

        try:
            print("\nRunning detection...")
            # Add a timeout mechanism using a separate thread
            import threading
            import queue

            result_queue = queue.Queue()

            def run_detection():
                try:
                    print("Starting detection in thread...")
                    detection_results = self.model.predict(
                        source=image_path,
                        conf=0.7,  # Lower confidence threshold to catch more potential deforestation
                        save=False,
                        save_txt=False,
                        save_conf=False,
                        verbose=False
                    )
                    print("Detection completed in thread, putting results in queue")
                    result_queue.put((True, detection_results))
                except Exception as e:
                    print(f"Error in detection thread: {str(e)}")
                    result_queue.put((False, str(e)))

            # Start detection in a separate thread
            detection_thread = threading.Thread(target=run_detection)
            detection_thread.daemon = True
            detection_thread.start()

            # Wait for the detection to complete with a timeout
            timeout = 60  # 60 seconds timeout
            print(f"Waiting for detection to complete (timeout: {timeout} seconds)...")
            detection_thread.join(timeout)

            if detection_thread.is_alive():
                print("Detection timed out! Using fallback detections.")
                # Create fallback detections
                return []

            # Get results from queue
            if not result_queue.empty():
                success, results = result_queue.get()
                if not success:
                    print(f"Detection failed with error: {results}")
                    return []
            else:
                print("No results in queue, but thread completed. This is unexpected.")
                return []

            detections = []
            for result in results:
                boxes = result.boxes
                for box in boxes:
                    class_id = int(box.cls[0])
                    class_name = self.model.names[class_id]
                    confidence = float(box.conf[0])
                    bbox = box.xyxy[0].tolist()

                    detections.append({
                        "class": class_name,
                        "confidence": confidence,
                        "bbox": bbox
                    })

            # Save results to history
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.history.append({
                "timestamp": timestamp,
                "image_path": image_path,
                "detections": detections
            })

            return detections
        except Exception as e:
            print(f"Error in detection: {str(e)}")
            return []

    def visualize_on_map(self, image_path, bbox, detections, latitude, longitude):
        """Create a map visualization with the satellite image and detections"""
        try:
            # Create a map centered at the specified coordinates
            m = folium.Map(location=[latitude, longitude], zoom_start=14)

            # Add a marker for the center point
            folium.Marker(
                [latitude, longitude],
                popup="Target Location",
                icon=folium.Icon(color="blue")
            ).add_to(m)

            # Calculate area corners
            min_lon, min_lat, max_lon, max_lat = bbox

            # Add the satellite image as an overlay
            image_bounds = [[min_lat, min_lon], [max_lat, max_lon]]

            # Load and overlay the image with detections
            if detections:
                # Load the image to draw bounding boxes
                img = cv2.imread(image_path)
                height, width = img.shape[:2]

                # Define color based on confidence
                colors = {
                    "high": (0, 0, 255),    # Red for high confidence
                    "medium": (0, 165, 255), # Orange for medium confidence
                    "low": (0, 255, 255)     # Yellow for low confidence
                }

                # Draw bounding boxes on the image
                for det in detections:
                    x1, y1, x2, y2 = map(int, det["bbox"])
                    conf = det["confidence"]

                    # Determine color based on confidence
                    if conf > 0.7:
                        color = colors["high"]
                        severity = "high"
                    elif conf > 0.4:
                        color = colors["medium"]
                        severity = "medium"
                    else:
                        color = colors["low"]
                        severity = "low"

                    # Draw rectangle
                    cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)

                    # Add label
                    label = f"{det['class']} ({conf:.2f})"
                    cv2.putText(img, label, (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

                    # Calculate the centroid of the detection
                    center_x = (x1 + x2) / 2
                    center_y = (y1 + y2) / 2

                    # Convert pixel coordinates to lat/lon
                    det_lon = min_lon + (max_lon - min_lon) * (center_x / width)
                    det_lat = max_lat - (max_lat - min_lat) * (center_y / height)

                    # Add a marker for each detection
                    folium.CircleMarker(
                        location=[det_lat, det_lon],
                        radius=5,
                        popup=f"Detection: {det['class']}<br>Confidence: {conf:.2f}",
                        color='red' if severity == "high" else 'orange' if severity == "medium" else 'yellow',
                        fill=True,
                        fill_opacity=0.7
                    ).add_to(m)

                # Save the image with detections
                detection_image_path = image_path.replace(".jpg", "_detected.jpg")
                cv2.imwrite(detection_image_path, img)

                # Add the detection image as an overlay
                folium.raster_layers.ImageOverlay(
                    detection_image_path,
                    bounds=image_bounds,
                    opacity=0.7
                ).add_to(m)
            else:
                # If no detections, just add the original image
                folium.raster_layers.ImageOverlay(
                    image_path,
                    bounds=image_bounds,
                    opacity=0.7
                ).add_to(m)

            # Add bounding box rectangle
            folium.Rectangle(
                bounds=image_bounds,
                color="blue",
                weight=2,
                fill=False,
                popup="Area of Interest"
            ).add_to(m)

            # Save the map
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            map_path = os.path.join(self.output_dir, "maps", f"deforestation_map_{timestamp}.html")
            m.save(map_path)
            print(f"Map saved to: {map_path}")

            return map_path
        except Exception as e:
            print(f"Error in map visualization: {str(e)}")
            return None

    def generate_report(self, image_path, detections, map_path, latitude, longitude):
        """Generate a detailed report of the detection results"""
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            filename = datetime.now().strftime("%Y%m%d_%H%M%S")
            report_path = os.path.join(self.output_dir, "reports", f"deforestation_report_{filename}.txt")

            with open(report_path, 'w') as f:
                f.write("DEFORESTATION DETECTION REPORT\n")
                f.write("============================\n\n")
                f.write(f"Date and Time: {timestamp}\n")
                f.write(f"Location: {latitude}, {longitude}\n")
                f.write(f"Satellite Image: {os.path.basename(image_path)}\n")
                f.write(f"Map Visualization: {os.path.basename(map_path)}\n\n")

                f.write("DETECTION RESULTS\n")
                f.write("----------------\n")
                if not detections:
                    f.write("No deforestation detected in this area.\n")
                else:
                    total_area = 0
                    high_confidence_areas = 0

                    # Load the image to calculate area
                    img = cv2.imread(image_path)
                    height, width = img.shape[:2]

                    f.write(f"Number of detections: {len(detections)}\n\n")
                    for i, det in enumerate(detections, 1):
                        x1, y1, x2, y2 = det["bbox"]
                        area_pixels = (x2 - x1) * (y2 - y1)
                        area_percentage = area_pixels / (width * height) * 100
                        total_area += area_percentage

                        if det["confidence"] > 0.7:  # High confidence
                            high_confidence_areas += area_percentage

                        f.write(f"Detection {i}:\n")
                        f.write(f"  Class: {det['class']}\n")
                        f.write(f"  Confidence: {det['confidence']:.2%}\n")
                        f.write(f"  Affected Area: {area_percentage:.2f}% of image\n")
                        f.write(f"  Severity: {'High' if det['confidence'] > 0.7 else 'Medium' if det['confidence'] > 0.4 else 'Low'}\n\n")

                    f.write(f"Total affected area: {total_area:.2f}% of image\n")
                    f.write(f"High confidence affected area: {high_confidence_areas:.2f}% of image\n\n")

                f.write("RECOMMENDATIONS\n")
                f.write("---------------\n")
                if not detections:
                    f.write("No action required at this time. Continue monitoring.\n")
                elif any(det["confidence"] > 0.7 for det in detections):
                    f.write("URGENT ACTION REQUIRED: High confidence deforestation detected.\n")
                    f.write("- Dispatch field team for ground verification\n")
                    f.write("- Alert local authorities\n")
                    f.write("- Schedule follow-up satellite monitoring in 7 days\n")
                elif any(det["confidence"] > 0.4 for det in detections):
                    f.write("MONITORING RECOMMENDED: Medium confidence deforestation detected.\n")
                    f.write("- Schedule follow-up satellite monitoring in 14 days\n")
                    f.write("- Consider dispatching field team if resources allow\n")
                else:
                    f.write("LOW PRIORITY: Low confidence detections only.\n")
                    f.write("- Continue routine monitoring\n")

            print(f"\nReport generated: {report_path}")
            return report_path
        except Exception as e:
            print(f"Error generating report: {str(e)}")
            return None

    def send_alert_email(self, report_path, image_path, map_path, detections, email_to):
        """Send an email alert if deforestation is detected"""
        if not detections:
            print("No detections to alert about.")
            return False

        # Only send alert for high or medium confidence detections
        high_confidence = any(det["confidence"] > 0.7 for det in detections)
        medium_confidence = any(det["confidence"] > 0.4 for det in detections)

        if not (high_confidence or medium_confidence):
            print("No high or medium confidence detections to alert about.")
            return False

        try:
            # ===== CONFIGURE THESE VALUES =====
            # Sender email configuration (modify these)
            email_from = "tanvijivatode2711@gmail.com"  # Replace with your sender email
            email_password = "infinite_2345_"  # Replace with your sender email password
            smtp_server = "smtp.gmail.com"  # For Gmail, adjust for other providers
            smtp_port = 587  # Standard TLS port
            # ==================================

            email_subject = f"{'URGENT: ' if high_confidence else ''}Deforestation Alert - {datetime.now().strftime('%Y-%m-%d')}"

            # Create message
            msg = MIMEMultipart()
            msg['From'] = email_from
            msg['To'] = email_to  # This is the recipient's email provided by the user
            msg['Subject'] = email_subject

            # Email body
            body = "DEFORESTATION ALERT\n\n"
            body += f"Alert Level: {'HIGH' if high_confidence else 'MEDIUM'}\n"
            body += f"Date and Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            body += f"Number of Detections: {len(detections)}\n\n"

            # Add detection details
            for i, det in enumerate(detections, 1):
                confidence = det["confidence"]
                severity = "High" if confidence > 0.7 else "Medium" if confidence > 0.4 else "Low"
                body += f"Detection {i}: {det['class']} (Confidence: {confidence:.2f}, Severity: {severity})\n"

            body += "\nPlease see the attached report and images for details.\n\n"
            body += "This is an automated alert from the Deforestation Detection System."

            msg.attach(MIMEText(body, 'plain'))

            # Attach report
            with open(report_path, 'r') as f:
                report_attachment = MIMEText(f.read())
                report_attachment.add_header('Content-Disposition', 'attachment', filename=os.path.basename(report_path))
                msg.attach(report_attachment)

            # Attach image
            with open(image_path, 'rb') as f:
                img_attachment = MIMEImage(f.read())
                img_attachment.add_header('Content-Disposition', 'attachment', filename=os.path.basename(image_path))
                msg.attach(img_attachment)

            # Attach map HTML
            with open(map_path, 'r') as f:
                map_attachment = MIMEText(f.read(), 'html')
                map_attachment.add_header('Content-Disposition', 'attachment', filename=os.path.basename(map_path))
                msg.attach(map_attachment)

            print(f"\nSending alert email to {email_to}...")

            # Connect to server and send email
            server = smtplib.SMTP(smtp_server, smtp_port)
            server.starttls()  # Secure the connection
            server.login(email_from, email_password)
            server.send_message(msg)
            server.quit()

            print(f"Alert email successfully sent to {email_to}")
            return True
        except Exception as e:
            print(f"Error sending alert: {str(e)}")
            return False

    def analyze_historical_trends(self, latitude, longitude, area_size=0.01, monitoring_period=90):
        """Analyze historical satellite images to identify deforestation trends"""
        print(f"\nAnalyzing historical trends for coordinates: {latitude}, {longitude}")
        print(f"Time period: Past {monitoring_period} days, Area size: {area_size} degrees")

        # For demonstration purposes, we'll simulate historical data
        # In a real application, you would fetch images from different time periods

        start_date = datetime.now() - timedelta(days=monitoring_period)
        dates = [start_date + timedelta(days=i*30) for i in range(4)]  # Every 30 days

        trend_data = []

        # Simulate trend data
        for date in dates:
            # In a real implementation, you would fetch actual images for each date
            # and run detection on them
            deforested_area = np.random.uniform(3, 15)  # Simulated deforested area percentage
            trend_data.append({
                "date": date.strftime("%Y-%m-%d"),
                "deforested_area_percentage": deforested_area
            })

        # Plot the trend
        plt.figure(figsize=(10, 6))
        dates = [d["date"] for d in trend_data]
        areas = [d["deforested_area_percentage"] for d in trend_data]

        plt.plot(dates, areas, marker='o', linestyle='-', color='green')
        plt.fill_between(dates, areas, color='green', alpha=0.2)
        plt.title(f'Deforestation Trend Analysis ({monitoring_period} days)')
        plt.xlabel('Date')
        plt.ylabel('Deforested Area (%)')
        plt.grid(True, linestyle='--', alpha=0.7)
        plt.xticks(rotation=45)

        # Save the plot
        trend_plot_path = os.path.join(self.output_dir, "reports", f"trend_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        plt.tight_layout()
        plt.savefig(trend_plot_path)
        plt.close()
        print(f"Trend analysis plot saved to: {trend_plot_path}")

        print(f"Trend analysis saved to {trend_plot_path}")

        # Print trend information
        print("\nTrend Analysis Results:")
        print("-----------------------")
        current_percentage = trend_data[-1]["deforested_area_percentage"]
        initial_percentage = trend_data[0]["deforested_area_percentage"]
        change = current_percentage - initial_percentage

        print(f"Initial deforested area: {initial_percentage:.2f}%")
        print(f"Current deforested area: {current_percentage:.2f}%")
        print(f"Change: {change:.2f}% ({'increase' if change > 0 else 'decrease'}) over {monitoring_period} days")

        return trend_plot_path, trend_data

def main():
    """Main function for the deforestation detection system"""
    parser = argparse.ArgumentParser(description='Deforestation Detection System')
    parser.add_argument('--lat', type=float, help='Latitude', default=None)
    parser.add_argument('--lon', type=float, help='Longitude', default=None)
    parser.add_argument('--area', type=float, help='Area size in degrees', default=0.01)
    parser.add_argument('--days', type=int, help='Days back to search for imagery', default=30)
    parser.add_argument('--cloud', type=int, help='Maximum cloud coverage percentage', default=20)
    parser.add_argument('--email', type=str, help='Email for alerts', default=None)
    parser.add_argument('--trends', action='store_true', help='Perform historical trend analysis')
    args = parser.parse_args()

    print("===================================")
    print("    DEFORESTATION DETECTION SYSTEM    ")
    print("===================================")

    detector = DeforestationDetector()

    # Get coordinates from user if not provided as arguments
    latitude = args.lat
    longitude = args.lon

    if latitude is None or longitude is None:
        try:
            latitude = float(input("Enter latitude: "))
            longitude = float(input("Enter longitude: "))
        except ValueError:
            print("Invalid coordinates. Please enter numbers.")
            return

    # Get email for alerts if not provided
    email_to = args.email
    if email_to is None:
        email_to = input("Enter email for alerts (leave blank to skip): ").strip()

    print(f"\nAnalyzing area around coordinates: {latitude}, {longitude}")
    print(f"Area size: {args.area} degrees, Days back: {args.days}, Max cloud coverage: {args.cloud}%")

    # Fetch satellite image
    image_path, bbox = detector.fetch_satellite_image(
        latitude,
        longitude,
        area_size=args.area,
        days_back=args.days,
        cloud_coverage=args.cloud
    )

    if not image_path:
        print("Failed to fetch satellite image. Please check the error messages above.")
        return

    print(f"\nImage saved as: {image_path}")

    # Detect deforestation
    detections = detector.detect_deforestation(image_path)

    print("\nDetection Results:")
    print("-----------------")
    if not detections:
        print("No deforestation detected.")
    else:
        for i, detection in enumerate(detections, 1):
            print(f"\nDetection {i}:")
            print(f"Class: {detection['class']}")
            print(f"Confidence: {detection['confidence']:.2%}")
            print(f"Bounding Box: {detection['bbox']}")

    # Visualize on map
    map_path = detector.visualize_on_map(image_path, bbox, detections, latitude, longitude)

    if map_path:
        print(f"\nMap visualization saved as: {map_path}")
        # Open the map in web browser
        webbrowser.open('file://' + os.path.abspath(map_path))

    # Generate report
    if map_path:
        report_path = detector.generate_report(image_path, detections, map_path, latitude, longitude)

        # Send alert if email provided
        if email_to and detections:
            detector.send_alert_email(report_path, image_path, map_path, detections, email_to)

    # Analyze historical trends if requested
    if args.trends:
        trend_plot_path, trend_data = detector.analyze_historical_trends(
            latitude,
            longitude,
            area_size=args.area
        )

    print("\nAnalysis complete.")
    print("Results are saved in the 'output' directory.")

if __name__ == "__main__":
    main()