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

    // Load dashboard data
    loadDashboardData();

    // Load past analyses
    loadPastAnalyses();
});

function loadDashboardData() {
    // Make API request to get historical data
    fetch('/api/historical-data')
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                updateStatCards(data.chart_data);
                createDetectionsChart(data.chart_data);
            }
        })
        .catch(error => {
            console.error('Error loading dashboard data:', error);
        });
}

function loadPastAnalyses() {
    // Make API request to get past analyses
    fetch('/api/past-analyses')
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                populateAnalysesTable(data.analyses);
            }
        })
        .catch(error => {
            console.error('Error loading past analyses:', error);
        });
}

function updateStatCards(chartData) {
    // Calculate statistics from chart data
    let totalAnalyses = 0;
    let totalDetections = 0;
    let highConfidenceCount = 0;

    // Sum up all metrics
    chartData.forEach(item => {
        totalAnalyses += item.analyses || 0;
        totalDetections += item.detections || 0;
        highConfidenceCount += item.high_confidence || 0;
    });

    // Update stat cards
    document.getElementById('total-analyses').textContent = totalAnalyses;
    document.getElementById('total-detections').textContent = totalDetections;
    document.getElementById('high-confidence').textContent = highConfidenceCount;
}

function createDetectionsChart(chartData) {
    const ctx = document.getElementById('detections-chart').getContext('2d');

    // Extract dates and detection counts
    const dates = chartData.map(item => item.date);
    const detections = chartData.map(item => item.detections);
    const highConfidence = chartData.map(item => item.high_confidence);

    // Create gradients for chart
    const gradientAll = ctx.createLinearGradient(0, 0, 0, 400);
    gradientAll.addColorStop(0, 'rgba(46, 125, 50, 0.7)');
    gradientAll.addColorStop(1, 'rgba(46, 125, 50, 0.1)');

    const gradientHigh = ctx.createLinearGradient(0, 0, 0, 400);
    gradientHigh.addColorStop(0, 'rgba(211, 47, 47, 0.7)');
    gradientHigh.addColorStop(1, 'rgba(211, 47, 47, 0.1)');

    // Create chart
    new Chart(ctx, {
        type: 'line',
        data: {
            labels: dates,
            datasets: [
                {
                    label: 'All Detections',
                    data: detections,
                    borderColor: '#2e7d32',
                    backgroundColor: gradientAll,
                    borderWidth: 2,
                    pointBackgroundColor: '#2e7d32',
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    tension: 0.3,
                    fill: true
                },
                {
                    label: 'High Confidence',
                    data: highConfidence,
                    borderColor: '#d32f2f',
                    backgroundColor: gradientHigh,
                    borderWidth: 2,
                    pointBackgroundColor: '#d32f2f',
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    tension: 0.3,
                    fill: true
                }
            ]
        },
        options: {
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    display: true,
                    position: 'top'
                },
                tooltip: {
                    mode: 'index',
                    intersect: false,
                    backgroundColor: 'rgba(0, 0, 0, 0.7)'
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    grid: {
                        color: 'rgba(0, 0, 0, 0.05)'
                    }
                },
                x: {
                    grid: {
                        display: false
                    }
                }
            }
        }
    });
}

function populateAnalysesTable(analyses) {
    const tableBody = document.getElementById('analyses-table-body');
    tableBody.innerHTML = '';

    if (analyses.length === 0) {
        const tr = document.createElement('tr');
        tr.innerHTML = '<td colspan="4">No analyses found.</td>';
        tableBody.appendChild(tr);
        return;
    }

    // Limit to the 10 most recent analyses
    const recentAnalyses = analyses.slice(0, 10);

    recentAnalyses.forEach(analysis => {
        const tr = document.createElement('tr');

        // Format the timestamp
        const date = new Date(analysis.timestamp);
        const formattedDate = date.toLocaleDateString() + ' ' + date.toLocaleTimeString();

        // Format the location
        const location = `${analysis.latitude.toFixed(4)}, ${analysis.longitude.toFixed(4)}`;

        // Add detection count with color coding
        let detectionClass = '';
        if (analysis.detections_count > 10) {
            detectionClass = 'high';
        } else if (analysis.detections_count > 5) {
            detectionClass = 'medium';
        } else if (analysis.detections_count > 0) {
            detectionClass = 'low';
        }

        tr.innerHTML = `
            <td>${formattedDate}</td>
            <td>${location}</td>
            <td class="${detectionClass}">${analysis.detections_count}</td>
            <td>
                <button class="secondary-btn" onclick="viewAnalysis('${analysis.task_id}')">
                    <i class="fas fa-eye"></i> View
                </button>
            </td>
        `;

        tableBody.appendChild(tr);
    });
}

function viewAnalysis(taskId) {
    // Redirect to the home page with the task ID as a parameter
    window.location.href = `/?task=${taskId}`;
}