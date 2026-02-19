document.addEventListener('DOMContentLoaded', function() {
    // Dark mode toggle
    const darkModeToggle = document.getElementById('dark-mode-toggle');
    const body = document.body;
    
    // Check for saved preference
    if (localStorage.getItem('darkMode') === 'enabled') {
        body.classList.add('dark-mode');
        darkModeToggle.innerHTML = '<i class="fas fa-sun"></i>';
    }
    
    darkModeToggle.addEventListener('click', function() {
        body.classList.toggle('dark-mode');
        
        if (body.classList.contains('dark-mode')) {
            localStorage.setItem('darkMode', 'enabled');
            darkModeToggle.innerHTML = '<i class="fas fa-sun"></i>';
        } else {
            localStorage.setItem('darkMode', 'disabled');
            darkModeToggle.innerHTML = '<i class="fas fa-moon"></i>';
        }
    });
    
    // Handle detection form submission (only if we're on the home page)
    const detectBtn = document.getElementById('detect-btn');
    if (detectBtn) {
        detectBtn.addEventListener('click', function() {
            startDetection();
        });
    }
    
    // Handle new detection button
    const newDetectionBtn = document.getElementById('new-detection-btn');
    if (newDetectionBtn) {
        newDetectionBtn.addEventListener('click', function() {
            document.getElementById('detection-results').classList.add('hidden');
            document.getElementById('results-content').classList.add('hidden');
            window.scrollTo({
                top: 0,
                behavior: 'smooth'
            });
        });
    }
});

function startDetection() {
    // Get form values
    const latitude = parseFloat(document.getElementById('latitude').value);
    const longitude = parseFloat(document.getElementById('longitude').value);
    const areaSize = parseFloat(document.getElementById('area-size').value);
    const daysBack = parseInt(document.getElementById('days-back').value);
    const cloudCoverage = parseInt(document.getElementById('cloud-coverage').value);
    const email = document.getElementById('email').value;
    const trendsAnalysis = document.getElementById('trends-analysis').checked;
    
    // Validate inputs
    if (isNaN(latitude) || isNaN(longitude)) {
        alert('Please enter valid latitude and longitude coordinates.');
        return;
    }
    
    if (latitude < -90 || latitude > 90) {
        alert('Latitude must be between -90 and 90 degrees.');
        return;
    }
    
    if (longitude < -180 || longitude > 180) {
        alert('Longitude must be between -180 and 180 degrees.');
        return;
    }
    
    // Show detection results section and loading indicator
    const detectionResults = document.getElementById('detection-results');
    detectionResults.classList.remove('hidden');
    
    const resultsContent = document.getElementById('results-content');
    resultsContent.classList.add('hidden');
    
    const progressStatus = document.getElementById('progress-status');
    progressStatus.textContent = 'Fetching satellite imagery...';
    progressStatus.style.color = '';  // Reset color
    
    // Show loading indicator
    const loadingIndicator = document.querySelector('.loading-indicator');
    if (loadingIndicator) {
        loadingIndicator.classList.remove('hidden');
    }
    
    // Scroll to results
    detectionResults.scrollIntoView({ behavior: 'smooth' });
    
    // Prepare data for API request
    const requestData = {
        latitude: latitude,
        longitude: longitude,
        area_size: areaSize,
        days_back: daysBack,
        cloud_coverage: cloudCoverage,
        email: email,
        trends: trendsAnalysis
    };
    
    console.log("Sending detection request with data:", requestData);
    
    // Send detection request
    fetch('/api/detect', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(requestData)
    })
    .then(response => response.json())
    .then(data => {
        if (data.success) {
            const taskId = data.task_id;
            console.log("Detection process started with task ID:", taskId);
            checkTaskStatus(taskId);
        } else {
            showError(data.message || 'Failed to start detection process.');
        }
    })
    .catch(error => {
        console.error("Network error:", error);
        showError('Network error: ' + error.message);
    });
}

function checkTaskStatus(taskId) {
    const progressStatus = document.getElementById('progress-status');
    
    // Poll for task status
    const checkStatus = setInterval(() => {
        console.log("Checking status for task:", taskId);
        fetch(`/api/status/${taskId}`)
            .then(response => {
                // Handle non-200 responses
                if (!response.ok) {
                    throw new Error(`Server returned ${response.status}`);
                }
                return response.json();
            })
            .then(data => {
                console.log("Status response:", data);
                if (!data.success) {
                    clearInterval(checkStatus);
                    showError(data.message || 'Failed to check task status.');
                    return;
                }
                
                // Update status message
                switch (data.status) {
                    case 'fetching_image':
                        progressStatus.textContent = 'Fetching satellite imagery...';
                        break;
                    case 'detecting':
                        progressStatus.textContent = 'Running deforestation detection...';
                        break;
                    case 'visualizing':
                        progressStatus.textContent = 'Creating visualization...';
                        break;
                    case 'reporting':
                        progressStatus.textContent = 'Generating report...';
                        break;
                    case 'sending_alert':
                        progressStatus.textContent = 'Sending alert email...';
                        break;
                    case 'analyzing_trends':
                        progressStatus.textContent = 'Analyzing historical trends...';
                        break;
                    case 'completed':
                        clearInterval(checkStatus);
                        progressStatus.textContent = 'Analysis completed successfully!';
                        progressStatus.style.color = 'green';
                        showResults(data.results || {});
                        break;
                    case 'failed':
                        clearInterval(checkStatus);
                        showError(data.error || 'Detection process failed.');
                        break;
                    default:
                        progressStatus.textContent = `Status: ${data.status}`;
                }
            })
            .catch(error => {
                console.error("Error checking task status:", error);
                // Don't clear interval on network errors, keep trying
                progressStatus.textContent = `Error checking status: ${error.message}. Retrying...`;
            });
    }, 2000); // Check every 2 seconds
}

function showResults(results) {
    console.log("Showing results:", results);
    const resultsContent = document.getElementById('results-content');
    resultsContent.classList.remove('hidden');
    
    // Hide loading indicator
    const loadingIndicator = document.querySelector('.loading-indicator');
    if (loadingIndicator) {
        loadingIndicator.classList.add('hidden');
    }
    
    // Set satellite image
    const satelliteImage = document.getElementById('satellite-image');
    const satelliteContainer = satelliteImage.parentNode;
    
    // Clear any previous error messages
    const existingErrors = satelliteContainer.querySelectorAll('p');
    existingErrors.forEach(el => el.remove());
    
    if (results.image_url) {
        console.log("Setting satellite image URL:", results.image_url);
        satelliteImage.style.display = '';
        satelliteImage.src = results.image_url;
        satelliteImage.onerror = function() {
            console.error("Failed to load satellite image:", results.image_url);
            this.style.display = "none";
            const errorMsg = document.createElement('p');
            errorMsg.textContent = "Satellite image could not be loaded. Please try again.";
            errorMsg.style.color = "red";
            satelliteContainer.appendChild(errorMsg);
        };
    } else {
        console.log("No satellite image URL provided");
        satelliteImage.style.display = "none";
        const errorMsg = document.createElement('p');
        errorMsg.textContent = "No satellite image was generated.";
        errorMsg.style.color = "red";
        satelliteContainer.appendChild(errorMsg);
    }
    
    // Set map iframe
    const mapFrame = document.getElementById('map-frame');
    const mapContainer = mapFrame.parentNode;
    
    // Clear any previous error messages
    const existingMapErrors = mapContainer.querySelectorAll('p');
    existingMapErrors.forEach(el => el.remove());
    
    if (results.map_url) {
        console.log("Setting map URL:", results.map_url);
        mapFrame.style.display = '';
        mapFrame.src = results.map_url;
        mapFrame.onerror = function() {
            console.error("Failed to load map:", results.map_url);
            this.style.display = "none";
            const errorMsg = document.createElement('p');
            errorMsg.textContent = "Map visualization failed to load. Please try again.";
            errorMsg.style.color = "red";
            mapContainer.appendChild(errorMsg);
        };
    } else {
        console.log("No map URL provided");
        mapFrame.style.display = "none";
        const errorMsg = document.createElement('p');
        errorMsg.textContent = "Map visualization not available. Please try again.";
        errorMsg.style.color = "red";
        mapContainer.appendChild(errorMsg);
    }
    
    // Set report link
    const reportLink = document.getElementById('report-link');
    if (results.report_url) {
        console.log("Setting report URL:", results.report_url);
        reportLink.href = results.report_url;
        reportLink.classList.remove('hidden');
        
        // Verify the report URL is valid
        fetch(results.report_url, { method: 'HEAD' })
            .then(response => {
                if (!response.ok) {
                    console.error("Report URL is not valid:", results.report_url);
                    reportLink.classList.add('hidden');
                }
            })
            .catch(error => {
                console.error("Error checking report URL:", error);
                // Keep the link visible but log the error
            });
    } else {
        console.log("No report URL provided");
        reportLink.classList.add('hidden');
    }
    
    // Populate detections table
    const detectionsTableBody = document.getElementById('detections-table-body');
    detectionsTableBody.innerHTML = '';
    
    if (results.detections && results.detections.length > 0) {
        console.log("Populating detections table with", results.detections.length, "detections");
        results.detections.forEach((detection, index) => {
            const tr = document.createElement('tr');
            
            // Determine severity based on confidence
            let severity;
            if (detection.confidence > 0.7) {
                severity = 'High';
            } else if (detection.confidence > 0.4) {
                severity = 'Medium';
            } else {
                severity = 'Low';
            }
            
            tr.innerHTML = `
                <td>#${index + 1}</td>
                <td>${detection.class}</td>
                <td>${(detection.confidence * 100).toFixed(1)}%</td>
                <td class="${severity.toLowerCase()}">${severity}</td>
            `;
            
            detectionsTableBody.appendChild(tr);
        });
    } else {
        console.log("No detections provided");
        const tr = document.createElement('tr');
        tr.innerHTML = '<td colspan="4">No deforestation detected.</td>';
        detectionsTableBody.appendChild(tr);
    }
    
    // Show trend analysis if available
    const trendAnalysis = document.getElementById('trend-analysis');
    const trendImage = document.getElementById('trend-image');
    const trendContainer = trendImage.parentNode;
    
    // Clear any previous error messages
    const existingTrendErrors = trendContainer.querySelectorAll('p');
    existingTrendErrors.forEach(el => el.remove());
    
    if (results.trend_plot_url) {
        console.log("Setting trend plot URL:", results.trend_plot_url);
        trendImage.style.display = '';
        trendImage.src = results.trend_plot_url;
        trendImage.onerror = function() {
            console.error("Failed to load trend analysis image:", results.trend_plot_url);
            this.style.display = "none";
            const errorMsg = document.createElement('p');
            errorMsg.textContent = "Trend analysis image could not be loaded.";
            errorMsg.style.color = "red";
            trendContainer.appendChild(errorMsg);
        };
        trendAnalysis.classList.remove('hidden');
    } else {
        console.log("No trend plot URL provided");
        trendAnalysis.classList.add('hidden');
    }
}

function showError(message) {
    console.error("Error:", message);
    const progressStatus = document.getElementById('progress-status');
    progressStatus.textContent = 'Error: ' + message;
    progressStatus.style.color = 'red';
    
    // Hide loading indicator
    const loadingIndicator = document.querySelector('.loading-indicator');
    if (loadingIndicator) {
        loadingIndicator.classList.add('hidden');
    }
    
    // Show a simplified results view with the error
    const resultsContent = document.getElementById('results-content');
    resultsContent.classList.remove('hidden');
    
    // Create a fallback detection
    const detectionsTableBody = document.getElementById('detections-table-body');
    if (detectionsTableBody) {
        detectionsTableBody.innerHTML = '';
        const tr = document.createElement('tr');
        tr.innerHTML = '<td colspan="4">Error occurred during detection process.</td>';
        detectionsTableBody.appendChild(tr);
    }
}
