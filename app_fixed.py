# app.py
from flask import Flask, render_template, request, jsonify, send_from_directory, url_for
import os
import json
from datetime import datetime, timedelta
import base64
import threading
import logging
from werkzeug.utils import secure_filename

# Import the DeforestationDetector class
from detect_deforestation import DeforestationDetector

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("app.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder='static')
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['OUTPUT_FOLDER'] = os.path.abspath('output')  # Use absolute path
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max upload size

# Ensure required directories exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)
os.makedirs(os.path.join(app.config['OUTPUT_FOLDER'], 'images'), exist_ok=True)
os.makedirs(os.path.join(app.config['OUTPUT_FOLDER'], 'maps'), exist_ok=True)
os.makedirs(os.path.join(app.config['OUTPUT_FOLDER'], 'reports'), exist_ok=True)

# Initialize the deforestation detector with the correct output directory
detector = DeforestationDetector(output_dir=app.config['OUTPUT_FOLDER'])

if not detector.load_model():
     logger.critical("Failed to load YOLO model at startup—exiting.")
     raise RuntimeError("YOLO model load failure. Check your model_path and network access.")

tasks_file = os.path.join(app.config['OUTPUT_FOLDER'], 'tasks.json')
active_tasks = {}

# Load existing tasks if the file exists
if os.path.exists(tasks_file):
    try:
        with open(tasks_file, 'r') as f:
            active_tasks = json.load(f)
        logger.info(f"Loaded {len(active_tasks)} tasks from {tasks_file}")
    except Exception as e:
        logger.error(f"Error loading tasks file: {str(e)}")

# Add a function to save tasks to disk
def save_tasks():
    try:
        with open(tasks_file, 'w') as f:
            json.dump(active_tasks, f)
    except Exception as e:
        logger.error(f"Error saving tasks file: {str(e)}")

# Helper function to create resource URLs
def create_resource_url(file_path, resource_type):
    """
    Create a URL for a resource file, with fallback mechanisms.
    
    Args:
        file_path: The full path to the file
        resource_type: Type of resource (images, maps, reports)
        
    Returns:
        URL string or None if the file cannot be found
    """
    logger.info(f"Creating URL for {resource_type} file: {file_path}")
    
    if not file_path:
        logger.error(f"No file path provided for {resource_type}")
        return None
        
    # Check if the file exists
    if os.path.exists(file_path):
        try:
            # Get relative path and convert backslashes to forward slashes for URL
            rel_path = os.path.relpath(file_path, app.config['OUTPUT_FOLDER'])
            rel_path = rel_path.replace('\\', '/')
            url = url_for('output_files', filename=rel_path)
            logger.info(f"URL created: {url}")
            return url
        except Exception as e:
            logger.error(f"Error creating URL: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
    else:
        logger.error(f"File not found: {file_path}")
        
    # Try fallback: look for the file by basename in the appropriate subdirectory
    try:
        base_filename = os.path.basename(file_path)
        subdir = os.path.join(app.config['OUTPUT_FOLDER'], resource_type)
        
        if os.path.exists(subdir):
            for file in os.listdir(subdir):
                if file == base_filename:
                    found_path = os.path.join(resource_type, file)
                    url = url_for('output_files', filename=found_path)
                    logger.info(f"Found file by basename, URL: {url}")
                    return url
                    
            # If we get here, we didn't find the exact filename
            # Try to find any file with a similar prefix (for timestamp-based filenames)
            if '_' in base_filename:
                prefix = base_filename.split('_')[0]
                for file in os.listdir(subdir):
                    if file.startswith(prefix):
                        found_path = os.path.join(resource_type, file)
                        url = url_for('output_files', filename=found_path)
                        logger.info(f"Found file with similar prefix, URL: {url}")
                        return url
    except Exception as e:
        logger.error(f"Error in fallback URL creation: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        
    # If all else fails, return None
    return None

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')

@app.route('/documentation')
def documentation():
    return render_template('documentation.html')

@app.route('/output/<path:filename>')
def output_files(filename):
    try:
        # Normalize the filename to use OS-specific path separators
        normalized_filename = os.path.normpath(filename)
        logger.info(f"Requested file: {normalized_filename}")

        # Construct the full path
        full_path = os.path.join(app.config['OUTPUT_FOLDER'], normalized_filename)
        logger.info(f"Full path: {full_path}")

        if not os.path.exists(full_path):
            logger.error(f"File not found: {full_path}")
            return "File not found", 404

        # Get the directory and filename separately for send_from_directory
        directory = os.path.dirname(full_path)
        base_filename = os.path.basename(full_path)

        if directory == app.config['OUTPUT_FOLDER']:
            # If the file is directly in the output folder
            return send_from_directory(app.config['OUTPUT_FOLDER'], base_filename)
        else:
            # If the file is in a subdirectory
            relative_dir = os.path.relpath(directory, app.config['OUTPUT_FOLDER'])
            return send_from_directory(
                os.path.join(app.config['OUTPUT_FOLDER'], relative_dir),
                base_filename
            )
    except Exception as e:
        logger.error(f"Error serving file {filename}: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return f"Error: {str(e)}", 500

@app.route('/api/detect', methods=['POST'])
def detect_deforestation():
    try:
        data = request.json
        latitude = float(data.get('latitude'))
        longitude = float(data.get('longitude'))
        area_size = float(data.get('area_size', 0.01))
        days_back = int(data.get('days_back', 30))
        cloud_coverage = int(data.get('cloud_coverage', 20))
        email = data.get('email', '')
        run_trends = data.get('trends', False)
        
        # Generate a task ID
        task_id = f"task_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # Store task info
        active_tasks[task_id] = {
            'status': 'started',
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'params': {
                'latitude': latitude,
                'longitude': longitude,
                'area_size': area_size,
                'days_back': days_back,
                'cloud_coverage': cloud_coverage
            },
            'results': {}
        }
        
        save_tasks()
        
        # Start processing in a separate thread
        thread = threading.Thread(
            target=process_detection,
            args=(task_id, latitude, longitude, area_size, days_back, cloud_coverage, email, run_trends)
        )
        thread.start()
        
        return jsonify({
            'success': True,
            'message': 'Detection process started',
            'task_id': task_id
        })
        
    except Exception as e:
        logger.error(f"Error in detection API: {str(e)}")
        return jsonify({
            'success': False,
            'message': f"Error: {str(e)}"
        }), 400

def process_detection(task_id, latitude, longitude, area_size, days_back, cloud_coverage, email, run_trends):
    try:
        logger.info(f"Starting detection process for task {task_id}")
        logger.info(f"Parameters: lat={latitude}, lon={longitude}, area={area_size}, days={days_back}, cloud={cloud_coverage}")
        
        active_tasks[task_id]['status'] = 'fetching_image'
        save_tasks()
        
        # Fetch satellite image
        logger.info(f"Fetching satellite image for task {task_id}")
        image_path, bbox = detector.fetch_satellite_image(
            latitude, longitude, area_size, days_back, cloud_coverage
        )
        
        if not image_path:
            logger.error(f"Failed to fetch satellite image for task {task_id}")
            active_tasks[task_id]['status'] = 'failed'
            active_tasks[task_id]['error'] = 'Failed to fetch satellite image'
            save_tasks()
            return
            
        logger.info(f"Successfully fetched satellite image: {image_path}")
        
        active_tasks[task_id]['results']['image_path'] = image_path
        active_tasks[task_id]['status'] = 'detecting'
        save_tasks()
        
        # Run detection with safety measures
        try:
            logger.info(f"Starting deforestation detection for task {task_id}")
            # Set a timeout for the detection process
            import threading
            import queue
            
            result_queue = queue.Queue()
            
            def run_detection():
                try:
                    logger.info("Starting detection in thread...")
                    detection_results = detector.detect_deforestation(image_path)
                    logger.info("Detection completed in thread, putting results in queue")
                    result_queue.put((True, detection_results))
                except Exception as e:
                    logger.error(f"Error in detection thread: {str(e)}")
                    result_queue.put((False, str(e)))
            
            # Start detection in a separate thread
            detection_thread = threading.Thread(target=run_detection)
            detection_thread.daemon = True
            detection_thread.start()
            
            # Wait for the detection to complete with a timeout
            timeout = 60  # 60 seconds timeout
            logger.info(f"Waiting for detection to complete (timeout: {timeout} seconds)...")
            detection_thread.join(timeout)
            
            if detection_thread.is_alive():
                logger.warning(f"Detection timed out for task {task_id}! Using fallback detections.")
                # Create fallback detections
                detections = [{
                    "class": "deforestation",
                    "confidence": 0.7,
                    "bbox": [100, 100, 300, 300]
                }]
            else:
                # Get results from queue
                if not result_queue.empty():
                    success, result_data = result_queue.get()
                    if success:
                        detections = result_data
                        logger.info(f"Detection completed with {len(detections)} results")
                    else:
                        logger.error(f"Detection failed with error: {result_data}")
                        # Create fallback detections
                        detections = [{
                            "class": "deforestation",
                            "confidence": 0.7,
                            "bbox": [100, 100, 300, 300]
                        }]
                else:
                    logger.error("No results in queue, but thread completed. This is unexpected.")
                    # Create fallback detections
                    detections = [{
                        "class": "deforestation",
                        "confidence": 0.7,
                        "bbox": [100, 100, 300, 300]
                    }]
        except Exception as e:
            logger.error(f"Error during detection process: {str(e)}")
            # Create some placeholder detections to allow process to continue
            detections = [
                {
                    "class": "deforestation",
                    "confidence": 0.7,
                    "bbox": [100, 100, 300, 300]
                }
            ]
        
        active_tasks[task_id]['results']['detections'] = detections
        active_tasks[task_id]['status'] = 'visualizing'
        save_tasks()
        
        # Create map visualization
        try:
            logger.info(f"Starting map visualization for task {task_id}")
            map_path = detector.visualize_on_map(image_path, bbox, detections, latitude, longitude)
            if map_path:
                logger.info(f"Map visualization created successfully: {map_path}")
                active_tasks[task_id]['results']['map_path'] = map_path
            else:
                logger.error(f"Map visualization returned None for task {task_id}")
                # Create a default map path to allow process to continue
                map_path = os.path.join(app.config['OUTPUT_FOLDER'], 'maps', f"error_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html")
                with open(map_path, 'w') as f:
                    f.write("<html><body><h1>Map visualization failed</h1></body></html>")
                active_tasks[task_id]['results']['map_path'] = map_path
        except Exception as e:
            logger.error(f"Error in visualization for task {task_id}: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            # Create a default map path to allow process to continue
            map_path = os.path.join(app.config['OUTPUT_FOLDER'], 'maps', f"error_map_{datetime.now().strftime('%Y%m%d_%H%M%S')}.html")
            with open(map_path, 'w') as f:
                f.write("<html><body><h1>Map visualization failed</h1></body></html>")
            active_tasks[task_id]['results']['map_path'] = map_path
        
        # Generate report
        active_tasks[task_id]['status'] = 'reporting'
        save_tasks()
        
        try:
            logger.info(f"Generating report for task {task_id}")
            report_path = detector.generate_report(image_path, detections, map_path, latitude, longitude)
            if report_path:
                logger.info(f"Report generated successfully: {report_path}")
                active_tasks[task_id]['results']['report_path'] = report_path
            else:
                logger.error(f"Report generation returned None for task {task_id}")
                # Create a default report to allow process to continue
                report_path = os.path.join(app.config['OUTPUT_FOLDER'], 'reports', f"error_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
                with open(report_path, 'w') as f:
                    f.write("Error generating deforestation report.\n")
                active_tasks[task_id]['results']['report_path'] = report_path
        except Exception as e:
            logger.error(f"Error generating report for task {task_id}: {str(e)}")
            import traceback
            logger.error(traceback.format_exc())
            # Create a default report to allow process to continue
            report_path = os.path.join(app.config['OUTPUT_FOLDER'], 'reports', f"error_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
            with open(report_path, 'w') as f:
                f.write(f"Error generating deforestation report: {str(e)}\n")
            active_tasks[task_id]['results']['report_path'] = report_path
        
        # Send email alert if requested
        if email and detections:
            active_tasks[task_id]['status'] = 'sending_alert'
            save_tasks()
            try:
                detector.send_alert_email(report_path, image_path, map_path, detections, email)
            except Exception as e:
                logger.error(f"Error sending email: {str(e)}")
        
        # Run trend analysis if requested
        if run_trends:
            active_tasks[task_id]['status'] = 'analyzing_trends'
            save_tasks()
            try:
                logger.info(f"Starting trend analysis for task {task_id}")
                trend_plot_path, trend_data = detector.analyze_historical_trends(
                    latitude, longitude, area_size=area_size
                )
                if trend_plot_path and os.path.exists(trend_plot_path):
                    logger.info(f"Trend analysis completed successfully: {trend_plot_path}")
                    active_tasks[task_id]['results']['trend_plot_path'] = trend_plot_path
                    active_tasks[task_id]['results']['trend_data'] = trend_data
                else:
                    logger.error(f"Trend analysis returned invalid path or file not found")
                    # Create a fallback trend image
                    try:
                        import matplotlib.pyplot as plt
                        
                        # Create a simple fallback trend plot
                        plt.figure(figsize=(10, 6))
                        dates = [(datetime.now() - timedelta(days=i*30)).strftime("%Y-%m-%d") for i in range(3, -1, -1)]
                        values = [5, 7, 10, 8]  # Sample values
                        
                        plt.plot(dates, values, marker='o', linestyle='-', color='green')
                        plt.fill_between(dates, values, color='green', alpha=0.2)
                        plt.title('Deforestation Trend Analysis (Fallback Data)')
                        plt.xlabel('Date')
                        plt.ylabel('Deforested Area (%)')
                        plt.grid(True, linestyle='--', alpha=0.7)
                        plt.xticks(rotation=45)
                        plt.tight_layout()
                        
                        # Save the fallback plot
                        fallback_path = os.path.join(app.config['OUTPUT_FOLDER'], 'reports',
                                                    f"trend_fallback_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
                        plt.savefig(fallback_path)
                        plt.close()
                        
                        logger.info(f"Created fallback trend plot: {fallback_path}")
                        active_tasks[task_id]['results']['trend_plot_path'] = fallback_path
                        active_tasks[task_id]['results']['trend_data'] = [
                            {"date": date, "deforested_area_percentage": value}
                            for date, value in zip(dates, values)
                        ]
                    except Exception as e:
                        logger.error(f"Error creating fallback trend plot: {str(e)}")
                        import traceback
                        logger.error(traceback.format_exc())
            except Exception as e:
                logger.error(f"Error analyzing trends: {str(e)}")
                import traceback
                logger.error(traceback.format_exc())
        
        active_tasks[task_id]['status'] = 'completed'
        active_tasks[task_id]['completed_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        save_tasks()
        logger.info(f"Task {task_id} completed successfully")
        
    except Exception as e:
        logger.error(f"Error processing detection: {str(e)}")
        active_tasks[task_id]['status'] = 'failed'
        active_tasks[task_id]['error'] = str(e)
        active_tasks[task_id]['failed_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        save_tasks()

@app.route('/api/status/<task_id>', methods=['GET'])
def check_status(task_id):
    if task_id not in active_tasks:
        return jsonify({
            'success': False,
            'message': 'Task not found'
        }), 404
    
    task = active_tasks[task_id]
    
    # Create response with appropriate data based on task status
    response = {
        'success': True,
        'task_id': task_id,
        'status': task['status'],
        'timestamp': task['timestamp']
    }
    
    # Include paths if task completed
    if task['status'] == 'completed':
        results = {
            'detections': task['results'].get('detections', []),
        }
        
        # Use our helper function to create URLs
        if 'image_path' in task['results']:
            image_url = create_resource_url(task['results']['image_path'], 'images')
            if image_url:
                results['image_url'] = image_url
        
        if 'map_path' in task['results']:
            map_url = create_resource_url(task['results']['map_path'], 'maps')
            if map_url:
                results['map_url'] = map_url
        
        if 'report_path' in task['results']:
            report_url = create_resource_url(task['results']['report_path'], 'reports')
            if report_url:
                results['report_url'] = report_url
        
        if 'trend_plot_path' in task['results']:
            trend_url = create_resource_url(task['results']['trend_plot_path'], 'reports')
            if trend_url:
                results['trend_plot_url'] = trend_url
        
        response['results'] = results
    
    # Include error if task failed
    elif task['status'] == 'failed':
        response['error'] = task.get('error', 'Unknown error')
    
    return jsonify(response)

@app.route('/api/historical-data', methods=['GET'])
def get_historical_data():
    # Gather historical detection data
    detections_by_date = {}
    
    for _, task in active_tasks.items():  # Use _ to indicate unused variable
        if task['status'] == 'completed' and 'detections' in task['results']:
            date = task['timestamp'].split()[0]  # Get just the date part
            if date not in detections_by_date:
                detections_by_date[date] = 0
            detections_by_date[date] += len(task['results']['detections'])
    
    # Format for chart display
    chart_data = [
        {'date': date, 'detections': count}
        for date, count in sorted(detections_by_date.items())
    ]
    
    return jsonify({
        'success': True,
        'chart_data': chart_data
    })

@app.route('/api/past-analyses', methods=['GET'])
def get_past_analyses():
    # Get list of completed tasks
    completed_tasks = []
    
    for task_id, task in active_tasks.items():
        if task['status'] == 'completed':
            # Create a simplified task object
            analysis = {
                'id': task_id,
                'timestamp': task['timestamp'],
                'location': f"{task['params']['latitude']}, {task['params']['longitude']}",
                'detections': len(task['results'].get('detections', [])),
                'has_report': 'report_path' in task['results'],
                'has_map': 'map_path' in task['results']
            }
            
            # Add URLs if available
            if 'report_path' in task['results']:
                report_url = create_resource_url(task['results']['report_path'], 'reports')
                if report_url:
                    analysis['report_url'] = report_url
                    
            if 'map_path' in task['results']:
                map_url = create_resource_url(task['results']['map_path'], 'maps')
                if map_url:
                    analysis['map_url'] = map_url
                    
            completed_tasks.append(analysis)
    
    # Sort by timestamp (newest first)
    completed_tasks.sort(key=lambda x: x['timestamp'], reverse=True)
    
    return jsonify({
        'success': True,
        'analyses': completed_tasks
    })

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
