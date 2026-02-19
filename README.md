# Deforestation Detection System

This system uses Sentinel Hub satellite imagery and YOLO object detection to identify deforestation areas.

## Prerequisites

- Python 3.8+
- Node.js 14+
- npm or yarn
- A trained YOLO model (best.pt) for deforestation detection

## Setup

1. Clone the repository
2. Create a `models` directory in the project root and place your `best.pt` model file there
3. Create required directories:
   ```bash
   mkdir -p satellite_images results
   ```

### Backend Setup

1. Navigate to the backend directory:
   ```bash
   cd backend
   ```

2. Create a virtual environment and activate it:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Start the backend server:
   ```bash
   uvicorn api_service:app --reload
   ```

### Frontend Setup

1. Navigate to the frontend directory:
   ```bash
   cd frontend
   ```

2. Install dependencies:
   ```bash
   npm install
   ```

3. Start the development server:
   ```bash
   npm start
   ```

## Usage

1. Open your browser and navigate to `http://localhost:3000`
2. Click on the map to select a location for deforestation detection
3. Click the "Detect Deforestation" button to analyze the selected area
4. View the detection results and processed satellite image

## Configuration

Edit `config/config.py` to modify:
- Sentinel Hub credentials
- Detection thresholds
- Image sizes
- Alert settings 