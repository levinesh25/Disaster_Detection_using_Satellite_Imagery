const API_URL = 'http://localhost:5000/api';
let currentImageId = null;

function switchTab(tabName) {
    document.querySelectorAll('.tab-content').forEach(tab => tab.classList.remove('active'));
    document.querySelectorAll('.nav-tab').forEach(tab => tab.classList.remove('active'));
    document.getElementById(tabName + '-tab').classList.add('active');
    event.target.classList.add('active');
    if (tabName === 'dashboard') loadDashboardData();
    else if (tabName === 'historical') loadHistoricalAnalyses();
}

async function loadDashboardData() {
    try {
        const response = await fetch(API_URL + '/dashboard-stats');
        const stats = await response.json();
        document.getElementById('stat-images').textContent = stats.total_images_analyzed || 0;
        document.getElementById('stat-disasters').textContent = stats.total_disasters_detected || 0;
        document.getElementById('stat-analyses').textContent = stats.recent_analyses || 0;
        document.getElementById('stat-confidence').textContent = stats.avg_confidence ? (stats.avg_confidence * 100).toFixed(1) + '%' : '0%';

        const resultsResponse = await fetch(API_URL + '/disaster-results?limit=5');
        const results = await resultsResponse.json();
        const resultsDiv = document.getElementById('recent-results');
        if (results.length === 0) {
            resultsDiv.innerHTML = '<p style="color: #6b7280; text-align: center; padding: 2rem;">No detections yet</p>';
        } else {
            resultsDiv.innerHTML = results.map(r =>
                '<div class="result-item result-' + r.disaster_type + '">' +
                '<div style="display: flex; justify-content: space-between;">' +
                '<div><strong>' + r.disaster_type.toUpperCase() + '</strong>' +
                '<div style="font-size: 0.875rem;">Confidence: ' + (r.confidence * 100).toFixed(1) + '%</div></div>' +
                '<div style="font-size: 0.875rem;">' + new Date(r.analysis_date).toLocaleDateString() + '</div>' +
                '</div></div>'
            ).join('');
        }

        if (stats.disaster_breakdown) {
            const breakdownDiv = document.getElementById('disaster-breakdown');
            breakdownDiv.innerHTML = Object.entries(stats.disaster_breakdown).map(([type, count]) =>
                '<div style="display: flex; justify-content: space-between; padding: 0.75rem; border-bottom: 1px solid #e5e7eb;">' +
                '<span style="font-weight: 500; text-transform: capitalize;">' + type + '</span>' +
                '<span class="badge badge-' + (count > 5 ? 'high' : count > 2 ? 'medium' : 'low') + '">' + count + '</span></div>'
            ).join('');
        }
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }
}

async function handleFileUpload(event) {
    const file = event.target.files[0];
    if (!file) return;

    const loadingDiv = document.getElementById('loading-indicator');
    const successDiv = document.getElementById('upload-success');
    const resultDiv = document.getElementById('analysis-result');

    loadingDiv.classList.remove('hidden');
    successDiv.classList.add('hidden');
    resultDiv.classList.add('hidden');

    try {
        const formData = new FormData();
        formData.append('file', file);

        const uploadResponse = await fetch(API_URL + '/upload-satellite-image', {
            method: 'POST',
            body: formData
        });

        const uploadResult = await uploadResponse.json();
        currentImageId = uploadResult.image_id;

        successDiv.classList.remove('hidden');
        document.getElementById('upload-details').innerHTML = 'File: ' + uploadResult.filename + ' (' + (uploadResult.size / 1024).toFixed(1) + ' KB)';

        const analyzeResponse = await fetch(API_URL + '/analyze-disaster/' + currentImageId, {
            method: 'POST'
        });

        const analyzeResult = await analyzeResponse.json();
        loadingDiv.classList.add('hidden');

        // Check if the result exists and is valid
        if (!analyzeResult || !analyzeResult.result) {
            throw new Error("Invalid response from server: " + JSON.stringify(analyzeResult));
        }

        const result = analyzeResult.result;

        // Validate result has required properties
        if (!result.confidence || !result.disaster_type || !result.details) {
            throw new Error("Incomplete result data from server");
        }

        const confClass = result.confidence > 0.8 ? 'high' : result.confidence > 0.5 ? 'medium' : 'low';

        resultDiv.classList.remove('hidden');
        
        let htmlContent = '<div class="card-title">Analysis Results - Google Cloud Vision</div>' +
            '<div class="result-item result-' + result.disaster_type + '">' +
            '<div style="display: flex; justify-content: space-between;">' +
            '<div><h3 style="font-size: 1.5rem; margin-bottom: 0.5rem;">' +
            result.disaster_type.toUpperCase() + '</h3>' +
            '<div>Confidence: ' + (result.confidence * 100).toFixed(1) + '%</div>' +
            '<div class="confidence-bar"><div class="confidence-fill confidence-' + confClass + '" style="width: ' + (result.confidence * 100) + '%;"></div></div>' +
            '<div style="font-size: 0.75rem; margin-top: 0.5rem;">Analysis ID: ' + result.id.substring(0, 8) + '...</div></div>' +
            '<div style="text-align: right;"><div style="font-size: 0.875rem;">' +
            new Date(result.analysis_date).toLocaleString() + '</div></div></div>' +
            (result.details.analysis_details && result.details.analysis_details.top_labels ?
                '<div style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #e5e7eb; font-size: 0.875rem;">' +
                '<strong>Detected Labels:</strong> ' + result.details.analysis_details.top_labels.join(', ') + '</div>' : '') +
            '<div style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #e5e7eb;"><strong>All Probabilities:</strong>' +
            '<div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 0.5rem; margin-top: 0.5rem; font-size: 0.875rem;">' +
            Object.entries(result.details.probabilities).map(([type, prob]) =>
                '<div>' + type.charAt(0).toUpperCase() + type.slice(1) + ': ' + (prob * 100).toFixed(1) + '%</div>'
            ).join('') + '</div></div>';

        // Add the detailed report if available
        if (result.detailed_report) {
            htmlContent += '<div style="margin-top: 1rem; padding-top: 1rem; border-top: 1px solid #e5e7eb;">' +
                '<strong>Detailed AI Analysis Report:</strong>' +
                '<div style="background: #f8fafc; padding: 1rem; border: 1px solid #e2e8f0; border-radius: 0.5rem; white-space: pre-line; font-size: 0.875rem; font-family: monospace; max-height: 500px; overflow-y: auto; margin-top: 0.5rem; color: #1e293b;">' +
                result.detailed_report + '</div></div>';
        }

        htmlContent += '</div>';
        resultDiv.innerHTML = htmlContent;

        loadDashboardData();

    } catch (error) {
        console.error('Error:', error);
        loadingDiv.classList.add('hidden');
        alert('Error processing image: ' + error.message);
    }
}

async function createHistoricalAnalysis(event) {
    event.preventDefault();
    const btn = document.getElementById('create-analysis-btn');
    btn.disabled = true;
    btn.textContent = 'Creating Analysis...';

    try {
        const formData = new FormData();
        formData.append('region', document.getElementById('region').value);
        formData.append('disaster_type', document.getElementById('disaster-type').value);
        formData.append('start_date', document.getElementById('start-date').value + 'T00:00:00Z');
        formData.append('end_date', document.getElementById('end-date').value + 'T23:59:59Z');

        const response = await fetch(API_URL + '/historical-analysis', {
            method: 'POST',
            body: formData
        });

        await response.json();
        event.target.reset();
        loadHistoricalAnalyses();

    } catch (error) {
        console.error('Error:', error);
        alert('Error creating analysis: ' + error.message);
    } finally {
        btn.disabled = false;
        btn.textContent = 'Create Analysis';
    }
}

async function loadHistoricalAnalyses() {
    try {
        const response = await fetch(API_URL + '/historical-analyses?limit=5');
        const analyses = await response.json();
        const analysesDiv = document.getElementById('historical-analyses');

        if (analyses.length === 0) {
            analysesDiv.innerHTML = '<p style="color: #6b7280; text-align: center; padding: 2rem;">No analyses yet</p>';
        } else {
            analysesDiv.innerHTML = analyses.map(a => {
                const riskBadgeClass = a.risk_badge ||
                    (a.findings && a.findings.risk_assessment === 'High' ? 'high' :
                        a.findings && a.findings.risk_assessment === 'Medium' ? 'medium' : 'low');
                const riskLevel = a.risk_assessment ||
                    (a.findings ? a.findings.risk_assessment : 'Low');
                const riskScore = a.risk_score ? (a.risk_score * 100).toFixed(0) + '%' : 'N/A';

                return '<div class="analysis-card">' +
                    '<div style="display: flex; justify-content: space-between; align-items: start; margin-bottom: 1rem;">' +
                    '<div>' +
                    '<h4 style="font-size: 1.125rem; margin-bottom: 0.5rem;">' + a.region + '</h4>' +
                    '<div style="font-size: 0.875rem; color: #6b7280; margin-bottom: 0.5rem;">' +
                    (a.disaster_type ? a.disaster_type.charAt(0).toUpperCase() + a.disaster_type.slice(1) : 'All') + ' Analysis</div>' +
                    '<div class="badge badge-' + riskBadgeClass + '" style="margin-top: 0.25rem;">' +
                    '🎯 Risk: ' + riskLevel + '</div>' +
                    (a.risk_score ? '<div style="font-size: 0.75rem; color: #6b7280; margin-top: 0.25rem;">Risk Score: ' + riskScore + '</div>' : '') +
                    '</div>' +
                    '<div style="text-align: right;">' +
                    '<div style="font-size: 0.75rem; color: #6b7280; margin-bottom: 0.5rem;">' +
                    new Date(a.created_date).toLocaleDateString() + '</div>' +
                    '</div>' +
                    '</div>' +
                    '<div style="background: #f8fafc; padding: 1rem; border: 1px solid #e2e8f0; border-radius: 0.5rem; white-space: pre-line; font-size: 0.875rem; font-family: monospace; max-height: 400px; overflow-y: auto; color: #1e293b;">' +
                    a.ai_insights + '</div></div>';
            }).join('');
        }
    } catch (error) {
        console.error('Error loading analyses:', error);
    }
}

window.onload = () => loadDashboardData();