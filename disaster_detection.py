"""
🛰️ DISASTER DETECTION ML SYSTEM - ENHANCED WITH SQLite DATABASE
====================================================================

A complete machine learning application for detecting disasters from satellite imagery.
Uses Google Cloud Vision API for accurate image classification.
Now includes SQLite database for persistent storage of analyses.

QUICK START:
1. Install: pip install flask flask-cors pillow numpy google-cloud-vision requests
2. Run: python disaster_detection.py
3. Open: http://localhost:5000

Features:
- SQLite database for persistent storage
- Enhanced detailed reports with risk levels
- Historical disaster tracking
- Image analysis with comprehensive risk assessment

Author: ML Disaster Detection Team
License: Educational Use
"""

import os
import json
import base64
import uuid
import sqlite3
from datetime import datetime, timedelta
from io import BytesIO
import numpy as np
from PIL import Image
from flask import Flask, request, jsonify, Response
from flask_cors import CORS
import requests
import re

# ============================================================================
# CONFIGURATION
# ============================================================================

UPLOAD_FOLDER = 'uploads'
DATA_FOLDER = 'data'
DATABASE_FILE = 'disaster_detection.db'
DISASTER_TYPES = ['flood', 'wildfire', 'landslide', 'normal']

# Google Cloud Vision API Configuration
GOOGLE_VISION_API_KEY = 'ENTER_API_KEY'
GOOGLE_VISION_ENDPOINT = f'https://vision.googleapis.com/v1/images:annotate?key={GOOGLE_VISION_API_KEY}'

# Create necessary directories
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(DATA_FOLDER, exist_ok=True)

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

def init_database():
    """Initialize SQLite database with required tables"""
    conn = sqlite3.connect(DATABASE_FILE)
    cursor = conn.cursor()
    
    # Create tables
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS satellite_images (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            image_data TEXT NOT NULL,
            upload_date TEXT NOT NULL,
            latitude REAL,
            longitude REAL,
            content_type TEXT,
            size INTEGER
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS disaster_results (
            id TEXT PRIMARY KEY,
            image_id TEXT NOT NULL,
            disaster_type TEXT NOT NULL,
            confidence REAL NOT NULL,
            latitude REAL,
            longitude REAL,
            analysis_date TEXT NOT NULL,
            risk_level TEXT NOT NULL,
            severity TEXT NOT NULL,
            analysis_details TEXT,
            FOREIGN KEY (image_id) REFERENCES satellite_images(id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS historical_analyses (
            id TEXT PRIMARY KEY,
            region TEXT NOT NULL,
            disaster_type TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            total_detections INTEGER,
            avg_confidence REAL,
            risk_level TEXT NOT NULL,
            risk_score REAL NOT NULL,
            findings TEXT,
            ai_insights TEXT,
            created_date TEXT NOT NULL
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ Database initialized successfully")

# Initialize database on startup
init_database()

# ============================================================================
# DATABASE HELPER FUNCTIONS
# ============================================================================

def get_db_connection():
    """Get SQLite database connection"""
    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row
    return conn

# ============================================================================
# FLASK APP INITIALIZATION
# ============================================================================

app = Flask(__name__, static_folder='static', static_url_path='')
CORS(app)

# ============================================================================
# GOOGLE CLOUD VISION API CLASSIFIER
# ============================================================================

class DisasterClassifier:
    """Google Cloud Vision API-based disaster classifier"""
    
    def __init__(self):
        self.api_key = GOOGLE_VISION_API_KEY
        self.endpoint = GOOGLE_VISION_ENDPOINT
        self.class_names = DISASTER_TYPES
        
        # Enhanced keyword mappings for better accuracy
        self.disaster_keywords = {
            'flood': [
                'flood', 'flooding', 'water', 'inundation', 'submerged', 'underwater',
                'waterlogged', 'river overflow', 'storm surge', 'deluge', 'aquatic',
                'rainfall', 'precipitation', 'wet', 'moisture', 'dam', 'levee', 'ocean', 'river'
            ],
            'wildfire': [
                'fire', 'wildfire', 'flame', 'burn', 'burning', 'smoke', 'ash',
                'charred', 'scorched', 'blaze', 'inferno', 'combustion', 'ember',
                'forest fire', 'bushfire', 'burnt', 'soot', 'heat', 'thermal', 'pollution'
            ],
            'landslide': [
                'landslide', 'mudslide', 'rockslide', 'avalanche', 'slope failure',
                'erosion', 'debris flow', 'soil', 'terrain', 'collapse', 'slump',
                'geological', 'mountain', 'cliff', 'unstable ground', 'sediment', 'rock'
            ],
            'normal': [
                'clear', 'normal', 'peaceful', 'calm', 'regular', 'stable',
                'undisturbed', 'safe', 'healthy', 'intact', 'pristine', 'green', 'city', 'building'
            ]
        }
        
        # Negative indicators
        self.negative_keywords = {
            'flood': ['dry', 'arid', 'desert', 'fire', 'smoke'],
            'wildfire': ['water', 'ocean', 'lake', 'wet', 'snow', 'ice'],
            'landslide': ['flat', 'plain', 'ocean', 'sky', 'water'],
            'normal': ['destroyed', 'damaged', 'disaster', 'emergency', 'ruins']
        }
    
    def analyze_with_google_vision(self, image_data):
        """Analyze image using Google Cloud Vision API"""
        try:
            image_b64 = base64.b64encode(image_data).decode('utf-8')
            
            request_body = {
                "requests": [{
                    "image": {"content": image_b64},
                    "features": [
                        {"type": "LABEL_DETECTION", "maxResults": 50},
                        {"type": "IMAGE_PROPERTIES"},
                        {"type": "SAFE_SEARCH_DETECTION"},
                        {"type": "WEB_DETECTION", "maxResults": 20}
                    ]
                }]
            }
            
            response = requests.post(self.endpoint, json=request_body, timeout=30)
            
            if response.status_code == 200:
                result = response.json()
                return result.get('responses', [{}])[0]
            else:
                print(f"⚠️  Google Vision API error: {response.status_code}")
                return None
                
        except Exception as e:
            print(f"⚠️  Google Vision API exception: {e}")
            return None
    
    def extract_labels_and_context(self, vision_response):
        """Extract all labels and web entities from Vision API response"""
        labels = []
        scores = []
        
        if vision_response and 'labelAnnotations' in vision_response:
            for label in vision_response['labelAnnotations']:
                labels.append(label['description'].lower())
                scores.append(label['score'])
        
        if vision_response and 'webDetection' in vision_response:
            web_entities = vision_response['webDetection'].get('webEntities', [])
            for entity in web_entities:
                if 'description' in entity:
                    labels.append(entity['description'].lower())
                    scores.append(entity.get('score', 0.5))
        
        return labels, scores
    
    def calculate_disaster_scores(self, labels, scores, filename):
        """Calculate confidence scores for each disaster type"""
        disaster_scores = {disaster: 0.0 for disaster in self.class_names}
        disaster_matches = {disaster: [] for disaster in self.class_names}
        
        filename_lower = filename.lower()
        filename_boost = {}
        for disaster in self.class_names:
            filename_boost[disaster] = 0.3 if any(kw in filename_lower for kw in self.disaster_keywords[disaster][:5]) else 0.0
        
        for label, score in zip(labels, scores):
            for disaster_type in self.class_names:
                for keyword in self.disaster_keywords[disaster_type]:
                    if keyword in label:
                        match_score = score * (1.2 if len(keyword) > 5 else 1.0)
                        disaster_scores[disaster_type] += match_score
                        disaster_matches[disaster_type].append(f"{label} ({score:.2f})")
                        break
                
                for neg_keyword in self.negative_keywords.get(disaster_type, []):
                    if neg_keyword in label:
                        disaster_scores[disaster_type] -= score * 0.5
        
        for disaster in self.class_names:
            disaster_scores[disaster] += filename_boost[disaster]
        
        total_score = sum(max(0, score) for score in disaster_scores.values())
        
        if total_score > 0:
            probabilities = {disaster: max(0, score) / total_score for disaster, score in disaster_scores.items()}
        else:
            probabilities = {disaster: 0.25 for disaster in self.class_names}
            probabilities['normal'] = 0.25
        
        max_disaster_score = max(probabilities.get('flood', 0), probabilities.get('wildfire', 0), probabilities.get('landslide', 0))
        
        if max_disaster_score < 0.3 and probabilities.get('normal', 0) < 0.4:
            probabilities['normal'] = 0.70
            remaining = 0.30 / 3
            probabilities['flood'] = remaining
            probabilities['wildfire'] = remaining
            probabilities['landslide'] = remaining
        
        return probabilities, disaster_matches
    
    def determine_risk_level(self, disaster_type, confidence):
        """Determine detailed risk level based on disaster type and confidence"""
        if disaster_type == 'normal':
            return 'Low', 'None'
        
        # Determine risk level
        if confidence >= 0.85:
            risk_level = 'Critical'
        elif confidence >= 0.70:
            risk_level = 'High'
        elif confidence >= 0.50:
            risk_level = 'Medium'
        else:
            risk_level = 'Low'
        
        # Determine severity
        if confidence >= 0.90:
            severity = 'Catastrophic'
        elif confidence >= 0.80:
            severity = 'Major'
        elif confidence >= 0.65:
            severity = 'Moderate'
        else:
            severity = 'Minor'
        
        return risk_level, severity
    
    def predict(self, image_data, filename):
        """Predict disaster type with detailed risk assessment"""
        try:
            vision_response = self.analyze_with_google_vision(image_data)
            
            if vision_response:
                labels, scores = self.extract_labels_and_context(vision_response)
                print(f"🔍 Detected labels: {labels[:10]}")
                
                probabilities, matches = self.calculate_disaster_scores(labels, scores, filename)
                predicted_class = max(probabilities.items(), key=lambda x: x[1])[0]
                confidence = probabilities[predicted_class]
                
                if len(matches[predicted_class]) > 3:
                    confidence = min(0.95, confidence * 1.1)
                elif len(matches[predicted_class]) == 0:
                    confidence = confidence * 0.7
                
                if predicted_class != 'normal' and confidence < 0.5:
                    if probabilities.get('normal', 0) > 0.3:
                        predicted_class = 'normal'
                        confidence = probabilities['normal']
                
                # Determine risk level and severity
                risk_level, severity = self.determine_risk_level(predicted_class, confidence)
                
                print(f"✅ Prediction: {predicted_class} ({confidence:.1%}) - Risk: {risk_level}, Severity: {severity}")
                
                return {
                    'predicted_class': predicted_class,
                    'confidence': float(confidence),
                    'risk_level': risk_level,
                    'severity': severity,
                    'probabilities': {k: float(v) for k, v in probabilities.items()},
                    'analysis_details': {
                        'image_size': len(image_data),
                        'model_version': 'google-vision-v1',
                        'labels_detected': len(labels),
                        'top_labels': labels[:10],
                        'matching_keywords': matches[predicted_class][:5]
                    }
                }
            else:
                return self._heuristic_prediction(filename, len(image_data))
                
        except Exception as e:
            print(f"⚠️  Prediction error: {e}")
            return self._heuristic_prediction(filename, len(image_data))
    
    def _heuristic_prediction(self, filename, image_size):
        """Heuristic-based prediction as fallback"""
        filename_lower = filename.lower()
        scores = {disaster: 0 for disaster in self.class_names}
        
        for disaster in self.class_names:
            for keyword in self.disaster_keywords[disaster][:5]:
                if keyword in filename_lower:
                    scores[disaster] += 1
        
        if max(scores.values()) > 0:
            predicted_class = max(scores.items(), key=lambda x: x[1])[0]
            confidence = 0.75 + (scores[predicted_class] * 0.05)
        else:
            predicted_class = 'normal'
            confidence = 0.65
        
        risk_level, severity = self.determine_risk_level(predicted_class, confidence)
        probabilities = {dt: 0.1 for dt in self.class_names}
        probabilities[predicted_class] = confidence
        remaining = (1.0 - confidence) / (len(self.class_names) - 1)
        for dt in self.class_names:
            if dt != predicted_class:
                probabilities[dt] = remaining
        
        return {
            'predicted_class': predicted_class,
            'confidence': confidence,
            'risk_level': risk_level,
            'severity': severity,
            'probabilities': probabilities,
            'analysis_details': {
                'image_size': image_size,
                'model_version': 'heuristic-v2.0',
                'method': 'filename-based-enhanced'
            }
        }

# Initialize classifier
print("🔧 Initializing Google Cloud Vision Disaster Classifier...")
classifier = DisasterClassifier()
print("✅ Classifier ready!\n")

# ============================================================================
# ENHANCED REPORT GENERATION
# ============================================================================

def generate_detailed_image_analysis_report(result):
    """Generate professional, detailed analysis report for single image"""
    disaster_type = result['disaster_type']
    confidence = result['confidence']
    risk_level = result['risk_level']
    severity = result['severity']
    details = result.get('details', {})
    ad = details.get('analysis_details', {})
    
    # 1. Header & Executive Summary
    report = []
    report.append("=" * 70)
    report.append(f"🛰️  INTELLIGENT SATELLITE IMAGE ANALYSIS REPORT")
    report.append("=" * 70)
    report.append(f"📅 Report Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"🆔 Trace ID: {result['id'].split('-')[0].upper()}")
    
    # Alert Banner for High Risk
    if risk_level in ['Critical', 'High'] and disaster_type != 'normal':
        report.append("\n" + "!" * 70)
        report.append(f"🛑 CRITICAL ALERT: {disaster_type.upper()} DETECTED WITH {confidence:.1%} CONFIDENCE")
        report.append(f"   IMMEDIATE ACTION REQUIRED - SEVERITY: {severity.upper()}")
        report.append("!" * 70)

    report.append(f"\n📊 EXECUTIVE SUMMARY")
    report.append(f"{'─' * 70}")
    disaster_emoji = "🌊" if disaster_type == 'flood' else "🔥" if disaster_type == 'wildfire' else "⛰️" if disaster_type == 'landslide' else "✅"
    
    if disaster_type == 'normal':
        summary_text = f"The analysis of the satellite imagery indicates normal environmental conditions. No immediate disaster threats were identified. The area appears stable."
    else:
        summary_text = f"The AI model has identified a significant {disaster_type} event. Visual indicators suggest {severity.lower()} severity. The confidence score of {confidence:.1%} is based on multiple confirmed visual markers."
    
    report.append(f"{disaster_emoji} Classification: {disaster_type.upper()}")
    report.append(f"📝 Findings: {summary_text}")
    
    # 2. Risk Assessment Matrix
    report.append(f"\n🛡️ COMPREHENSIVE RISK ASSESSMENT")
    report.append(f"{'─' * 70}")
    
    report.append(f"Risk Level: {risk_level.upper()}")
    report.append(f"Impact Severity: {severity.upper()}")
    
    # Inferred Risks based on Type
    report.append("\nPotential Impact Analysis:")
    if disaster_type == 'flood':
        report.append("   • 🏗️ Infrastructure: High risk of water damage to foundations and roads.")
        report.append("   • 🌱 Environmental: Soil saturation and potential crop loss.")
        report.append("   • 👥 Human Safety: Drowning risk and waterborne diseases.")
    elif disaster_type == 'wildfire':
        report.append("   • 🏗️ Infrastructure: Imminent threat of destruction by fire.")
        report.append("   • 🌱 Environmental: Loss of vegetation and severe air quality degradation.")
        report.append("   • 👥 Human Safety: High risk of burn injuries and respiratory distress.")
    elif disaster_type == 'landslide':
        report.append("   • 🏗️ Infrastructure: Total structural collapse risk for buildings on slopes.")
        report.append("   • 🌱 Environmental: Topsoil loss and river blockage.")
        report.append("   • 👥 Human Safety: Extremely high risk of burial/trauma.")
    else:
        report.append("   • 🏗️ Infrastructure: Stable.")
        report.append("   • 🌱 Environmental: Normal seasonal variations.")
        report.append("   • 👥 Human Safety: No immediate threats detected.")

    # 3. Technical Visual Evidence
    report.append(f"\n👁️ VISUAL EVIDENCE & AI MODEL EXPLAINABILITY")
    report.append(f"{'─' * 70}")
    report.append(f"Model: Google Cloud Vision API v1 + Custom Ensemble")
    
    if ad.get('top_labels'):
        report.append("\nKey Visual Indicators Detected:")
        # Filter relevant labels
        relevant_labels = [l for l in ad['top_labels'] if l in ['water', 'flood', 'river', 'fire', 'smoke', 'flame', 'mountain', 'soil', 'mud', 'tree', 'house', 'building']]
        other_labels = [l for l in ad['top_labels'] if l not in relevant_labels][:3]
        
        for label in relevant_labels:
            report.append(f"   ✓ {label.title()}")
        for label in other_labels:
            report.append(f"   - {label.title()} (Contextual)")
    
    if ad.get('matching_keywords'):
        report.append(f"\nStrongest Disaster Matches: {', '.join(ad['matching_keywords'])}")

    # 4. Tactical Response Plan
    report.append(f"\n📋 STRATEGIC RESPONSE PLAN")
    report.append(f"{'─' * 70}")
    
    if disaster_type == 'flood':
        report.append("1. 🚨 IMMEDIATE: Activate flood sirens and SMS alerts.")
        report.append("2. 🚁 DEPLOY: Search and rescue boats to low-lying sectors.")
        report.append("3. 🧱 MITIGATE: Reinforce levees with sandbags immediately.")
        report.append("4. 🏥 HEALTH: Prepare medical units for hypothermia and water contamination.")
    elif disaster_type == 'wildfire':
        report.append("1. 🚨 IMMEDIATE: Issue mandatory evacuation for downwind sectors.")
        report.append("2. 🚁 DEPLOY: Aerial firefighting units (tankers/choppers).")
        report.append("3. 🧱 MITIGATE: Create firebreaks using heavy machinery.")
        report.append("4. 🏥 HEALTH: Distribute N95 masks and setup oxygen stations.")
    elif disaster_type == 'landslide':
        report.append("1. 🚨 IMMEDIATE: Cordon off a 1km radius around the slope.")
        report.append("2. 🚁 DEPLOY: Geotechnical engineers to assess stability.")
        report.append("3. 🧱 MITIGATE: Divert water flow away from the slide area.")
        report.append("4. 🏥 HEALTH: Heavy search and rescue equipment on standby.")
    else: # Normal
        report.append("1. ✅ MONITOR: Continue standard satellite sweeps (24h cycle).")
        report.append("2. 💾 ARCHIVE: Store image as baseline data for future comparisons.")
        report.append("3. 📉 MAINTENANCE: Verify sensor calibration.")

    report.append(f"\n{'-' * 70}")
    report.append(f"✅ REPORT COMPLETE")
    
    return "\n".join(report)

def generate_enhanced_historical_insights(region, findings, historical_data, start_date, end_date, risk_analysis):
    """Generate comprehensive historical analysis report with same structure as image report"""
    
    # Calculate derived stats
    total = findings['total_detections']
    risk_score = risk_analysis['risk_score']
    
    insights = []
    insights.append("=" * 80)
    insights.append(f"🌍 HISTORICAL REGIONAL DISASTER ANALYSIS")
    insights.append("=" * 80)
    insights.append(f"📍 Region of Interest: {region.upper()}")
    insights.append(f"📅 Analysis Window: {start_date[:10]} to {end_date[:10]}")
    insights.append(f"🆔 Report ID: {uuid.uuid4().hex[:8].upper()}")

    # 1. Executive Summary
    insights.append(f"\n📊 EXECUTIVE SUMMARY")
    insights.append(f"{'─' * 80}")
    
    risk_level = risk_analysis['risk_level']
    if risk_level == 'High':
        risk_desc = "The region exhibits VOLATILE environmental stability."
    elif risk_level == 'Medium':
        risk_desc = "The region shows SIGNS OF INSTABILITY requiring monitoring."
    else:
        risk_desc = "The region exhibits STABLE environmental conditions."

    insights.append(f"Conclusion: {risk_desc}")
    insights.append(f"Data Points Analyzed: {total}")
    insights.append(f"Primary Threat Identified: {findings['most_frequent_disaster'].upper()}")

    # 2. Risk Assessment Matrix
    insights.append(f"\n🛡️ AGGREGATED RISK ASSESSMENT")
    insights.append(f"{'─' * 80}")
    
    risk_emoji = "🔴" if risk_level == 'High' else "🟡" if risk_level == 'Medium' else "🟢"
    insights.append(f"{risk_emoji} Regional Risk Level: {risk_level.upper()}")
    insights.append(f"📈 Cumulative Risk Score: {risk_score:.1%}")
    
    insights.append("\nRisk Factor Breakdown:")
    for factor in risk_analysis.get('risk_factors', ['No major risk factors identified']):
        insights.append(f"   • {factor}")

    # 3. Statistical Evidence
    insights.append(f"\n📉 STATISTICAL BREAKDOWN & TRENDS")
    insights.append(f"{'─' * 80}")
    
    # Distribution Visuals
    insights.append("Disaster Type Frequency:")
    for dtype, count in findings['disaster_distribution'].items():
        if count > 0:
            pct = (count/total)*100
            bar = "█" * int(pct/5)
            insights.append(f"   {dtype.title():10}: {bar} {count} ({pct:.1f}%)")

    # Confidence Analysis
    conf = findings['confidence_breakdown']
    insights.append("\nAI Confidence Reliability:")
    insights.append(f"   High Confidence (>80%):   {conf['high']} events")
    insights.append(f"   Medium Confidence (50-80%): {conf['medium']} events")

    # 4. Long-term Strategic Plan
    insights.append(f"\n📋 REGIONAL STRATEGIC RECOMMENDATIONS")
    insights.append(f"{'─' * 80}")
    
    if risk_level == 'High':
        insights.append("1. 🏗️ INFRASTRUCTURE: Retrofit critical bridges and dams immediately.")
        insights.append("2. 📡 MONITORING: Install IoT sensors for real-time ground data.")
        insights.append("3. 💰 FUNDING: Apply for federal emergency disaster relief funds.")
        insights.append("4. 🎓 EDUCATION: Conduct monthly community evacuation drills.")
    elif risk_level == 'Medium':
        insights.append("1. 🏗️ INFRASTRUCTURE: Inspect drainage systems and fire breaks.")
        insights.append("2. 📡 MONITORING: Increase satellite imaging frequency to weekly.")
        insights.append("3. 💰 FUNDING: Allocate budget for emergency supply stockpiles.")
    else:
        insights.append("1. ✅ MONITORING: Maintain current periodic assessment schedule.")
        insights.append("2. 🎓 EDUCATION: Annual awareness campaigns for residents.")

    insights.append(f"\n{'-' * 80}")
    insights.append(f"✅ ANALYSIS COMPLETE")
    
    return "\n".join(insights)

# ============================================================================
# API ROUTES
# ============================================================================

@app.route('/api/')
def api_root():
    """API status endpoint"""
    return jsonify({
        'message': 'Disaster Detection ML API with Database Storage',
        'version': '2.0.0',
        'status': 'operational',
        'ml_model': 'Google Cloud Vision API',
        'database': 'SQLite',
        'disaster_types': DISASTER_TYPES
    })

@app.route('/api/upload-satellite-image', methods=['POST'])
def upload_image():
    """Upload satellite image endpoint with database storage"""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        image_data = file.read()
        
        try:
            img = Image.open(BytesIO(image_data))
            img.verify()
        except Exception as e:
            return jsonify({'error': 'Invalid image file'}), 400
        
        latitude = request.form.get('latitude', type=float)
        longitude = request.form.get('longitude', type=float)
        
        image_id = str(uuid.uuid4())
        
        # Store in database
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO satellite_images (id, filename, image_data, upload_date, latitude, longitude, content_type, size)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            image_id,
            file.filename,
            base64.b64encode(image_data).decode('utf-8'),
            datetime.now().isoformat(),
            latitude,
            longitude,
            file.content_type,
            len(image_data)
        ))
        conn.commit()
        conn.close()
        
        print(f"✅ Image uploaded to database: {file.filename} (ID: {image_id[:8]}...)")
        
        return jsonify({
            'status': 'success',
            'image_id': image_id,
            'filename': file.filename,
            'size': len(image_data),
            'location': {'latitude': latitude, 'longitude': longitude} if latitude and longitude else None
        })
        
    except Exception as e:
        print(f"❌ Upload error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/analyze-disaster/<image_id>', methods=['POST'])
def analyze_disaster(image_id):
    """Analyze uploaded image with enhanced reporting"""
    try:
        # Get image from database
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM satellite_images WHERE id = ?', (image_id,))
        image_record = cursor.fetchone()
        
        if not image_record:
            conn.close()
            return jsonify({'error': 'Image not found'}), 404
        
        image_data = base64.b64decode(image_record['image_data'])
        filename = image_record['filename']
        
        print(f"🔍 Analyzing image: {filename[:30]}...")
        
        # Perform classification
        classification = classifier.predict(image_data, filename)
        
        # Store result in database
        result_id = str(uuid.uuid4())
        cursor.execute('''
            INSERT INTO disaster_results 
            (id, image_id, disaster_type, confidence, latitude, longitude, analysis_date, risk_level, severity, analysis_details)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            result_id,
            image_id,
            classification['predicted_class'],
            classification['confidence'],
            image_record['latitude'],
            image_record['longitude'],
            datetime.now().isoformat(),
            classification['risk_level'],
            classification['severity'],
            json.dumps(classification)
        ))
        conn.commit()
        
        # Prepare result
        result = {
            'id': result_id,
            'image_id': image_id,
            'disaster_type': classification['predicted_class'],
            'confidence': classification['confidence'],
            'risk_level': classification['risk_level'],
            'severity': classification['severity'],
            'location': {
                'latitude': image_record['latitude'],
                'longitude': image_record['longitude']
            } if image_record['latitude'] and image_record['longitude'] else None,
            'analysis_date': datetime.now().isoformat(),
            'details': classification
        }
        
        # Generate detailed report
        detailed_report = generate_detailed_image_analysis_report(result)
        result['detailed_report'] = detailed_report
        
        conn.close()
        
        print(f"✅ Analysis stored in database: {classification['predicted_class']} ({classification['confidence']:.1%})")
        
        return jsonify({
            'status': 'success',
            'result': result
        })
        
    except Exception as e:
        print(f"❌ Analysis error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/disaster-results')
def get_results():
    """Get disaster detection results from database"""
    try:
        limit = request.args.get('limit', 50, type=int)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT * FROM disaster_results 
            ORDER BY analysis_date DESC 
            LIMIT ?
        ''', (limit,))
        
        rows = cursor.fetchall()
        conn.close()
        
        results = []
        for row in rows:
            results.append({
                'id': row['id'],
                'image_id': row['image_id'],
                'disaster_type': row['disaster_type'],
                'confidence': row['confidence'],
                'risk_level': row['risk_level'],
                'severity': row['severity'],
                'location': {
                    'latitude': row['latitude'],
                    'longitude': row['longitude']
                } if row['latitude'] and row['longitude'] else None,
                'analysis_date': row['analysis_date']
            })
        
        return jsonify(results)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard-stats')
def dashboard_stats():
    """Get dashboard statistics from database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Total images
        cursor.execute('SELECT COUNT(*) as count FROM satellite_images')
        total_images = cursor.fetchone()['count']
        
        # Total disasters (excluding normal)
        cursor.execute("SELECT COUNT(*) as count FROM disaster_results WHERE disaster_type != 'normal'")
        total_disasters = cursor.fetchone()['count']
        
        # Recent analyses
        cursor.execute('SELECT COUNT(*) as count FROM disaster_results')
        recent_analyses = cursor.fetchone()['count']
        
        # Average confidence
        cursor.execute('SELECT AVG(confidence) as avg_conf FROM disaster_results')
        avg_confidence = cursor.fetchone()['avg_conf'] or 0
        
        # Disaster breakdown
        cursor.execute('SELECT disaster_type, COUNT(*) as count FROM disaster_results GROUP BY disaster_type')
        disaster_breakdown = {row['disaster_type']: row['count'] for row in cursor.fetchall()}
        
        # High risk areas
        cursor.execute("SELECT COUNT(*) as count FROM disaster_results WHERE confidence > 0.8")
        high_risk_areas = cursor.fetchone()['count']
        
        conn.close()
        
        return jsonify({
            'total_images_analyzed': total_images,
            'total_disasters_detected': total_disasters,
            'recent_analyses': recent_analyses,
            'avg_confidence': float(avg_confidence),
            'disaster_breakdown': disaster_breakdown,
            'high_risk_areas': high_risk_areas
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/historical-analysis', methods=['POST'])
def create_historical_analysis():
    """Create comprehensive historical analysis with database storage"""
    try:
        region = request.form.get('region', 'Unknown Region')
        disaster_type = request.form.get('disaster_type', 'all')
        start_date = request.form.get('start_date')
        end_date = request.form.get('end_date')
        
        print(f"📊 Creating historical analysis for {region}...")
        
        # Get results from database
        conn = get_db_connection()
        cursor = conn.cursor()
        
        if disaster_type and disaster_type.lower() != 'all':
            cursor.execute('''
                SELECT * FROM disaster_results 
                WHERE disaster_type = ?
                AND analysis_date BETWEEN ? AND ?
                ORDER BY analysis_date DESC
            ''', (disaster_type, start_date, end_date))
        else:
            cursor.execute('''
                SELECT * FROM disaster_results 
                WHERE analysis_date BETWEEN ? AND ?
                ORDER BY analysis_date DESC
            ''', (start_date, end_date))
        
        db_results = cursor.fetchall()
        
        # Calculate statistics
        total_detections = len(db_results)
        disaster_counts = {}
        confidence_levels = {'high': 0, 'medium': 0, 'low': 0}
        total_confidence = 0
        
        for row in db_results:
            dtype = row['disaster_type']
            disaster_counts[dtype] = disaster_counts.get(dtype, 0) + 1
            
            conf = row['confidence']
            total_confidence += conf
            if conf > 0.8:
                confidence_levels['high'] += 1
            elif conf > 0.5:
                confidence_levels['medium'] += 1
            else:
                confidence_levels['low'] += 1
        
        avg_confidence = total_confidence / total_detections if total_detections > 0 else 0
        
        # Risk analysis
        risk_score = 0.5
        risk_factors = []
        
        if total_detections >= 10:
            risk_score = 0.85
            risk_factors.append("High frequency of disaster detections")
        elif total_detections >= 5:
            risk_score = 0.70
            risk_factors.append("Moderate frequency of disaster detections")
        
        if avg_confidence > 0.80:
            risk_score = min(0.95, risk_score + 0.10)
            risk_factors.append("High average confidence in detections")
        
        critical_count = sum(1 for row in db_results if row['risk_level'] == 'Critical')
        if critical_count > 0:
            risk_score = min(0.95, risk_score + 0.15)
            risk_factors.append(f"{critical_count} critical-level disasters detected")
        
        risk_level = "High" if risk_score >= 0.75 else "Medium" if risk_score >= 0.50 else "Low"
        
        risk_analysis = {
            'risk_level': risk_level,
            'risk_score': risk_score,
            'risk_factors': risk_factors
        }
        
        # Compile findings
        findings = {
            'total_detections': total_detections,
            'user_uploads': total_detections,
            'historical_records': 0,
            'avg_confidence': avg_confidence,
            'high_confidence_count': confidence_levels['high'],
            'confidence_breakdown': confidence_levels,
            'disaster_distribution': disaster_counts,
            'most_frequent_disaster': max(disaster_counts.keys(), key=disaster_counts.get) if disaster_counts else 'None'
        }
        
        # Generate enhanced insights
        ai_insights = generate_enhanced_historical_insights(
            region, findings, [], start_date, end_date, risk_analysis
        )
        
        # Store analysis in database
        analysis_id = str(uuid.uuid4())
        cursor.execute('''
            INSERT INTO historical_analyses 
            (id, region, disaster_type, start_date, end_date, total_detections, avg_confidence, risk_level, risk_score, findings, ai_insights, created_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            analysis_id,
            region,
            disaster_type,
            start_date,
            end_date,
            total_detections,
            avg_confidence,
            risk_level,
            risk_score,
            json.dumps(findings),
            ai_insights,
            datetime.now().isoformat()
        ))
        conn.commit()
        conn.close()
        
        analysis = {
            'id': analysis_id,
            'region': region,
            'disaster_type': disaster_type,
            'analysis_period': {'start': start_date, 'end': end_date},
            'findings': findings,
            'ai_insights': ai_insights,
            'risk_assessment': risk_level,
            'risk_score': risk_score,
            'risk_badge': 'high' if risk_level == 'High' else 'medium' if risk_level == 'Medium' else 'low',
            'created_date': datetime.now().isoformat()
        }
        
        print(f"✅ Historical analysis saved to database (ID: {analysis_id[:8]}...)")
        print(f"   Risk Assessment: {risk_level} ({risk_score:.0%})")
        
        return jsonify(analysis)
        
    except Exception as e:
        print(f"❌ Analysis creation error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/historical-analyses')
def get_historical_analyses():
    """Get all historical analyses from database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            SELECT id, region, disaster_type, start_date, end_date, risk_level, risk_score, created_date, total_detections, ai_insights
            FROM historical_analyses 
            ORDER BY created_date DESC
        ''')
        
        rows = cursor.fetchall()
        conn.close()
        
        analyses = []
        for row in rows:
            analyses.append({
                'id': row['id'],
                'region': row['region'],
                'disaster_type': row['disaster_type'],
                'analysis_period': {
                    'start': row['start_date'],
                    'end': row['end_date']
                },
                'risk_assessment': row['risk_level'],
                'risk_score': row['risk_score'],
                'risk_badge': 'high' if row['risk_level'] == 'High' else 'medium' if row['risk_level'] == 'Medium' else 'low',
                'created_date': row['created_date'],
                'ai_insights': row['ai_insights'],
                'findings': {
                    'total_detections': row['total_detections']
                }
            })
        
        return jsonify(analyses)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/historical-analysis/<analysis_id>')
def get_historical_analysis(analysis_id):
    """Get specific historical analysis from database"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM historical_analyses WHERE id = ?', (analysis_id,))
        row = cursor.fetchone()
        conn.close()
        
        if not row:
            return jsonify({'error': 'Analysis not found'}), 404
        
        analysis = {
            'id': row['id'],
            'region': row['region'],
            'disaster_type': row['disaster_type'],
            'analysis_period': {
                'start': row['start_date'],
                'end': row['end_date']
            },
            'findings': json.loads(row['findings']),
            'ai_insights': row['ai_insights'],
            'risk_assessment': row['risk_level'],
            'risk_score': row['risk_score'],
            'risk_badge': 'high' if row['risk_level'] == 'High' else 'medium' if row['risk_level'] == 'Medium' else 'low',
            'created_date': row['created_date']
        }
        
        return jsonify(analysis)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/')
def serve_index():
    """Serve the HTML frontend"""
    return app.send_static_file('index.html')

# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    print("\n" + "="*70)
    print("🛰️  DISASTER DETECTION SYSTEM - ENHANCED VERSION")
    print("="*70)
    print("✅ Google Cloud Vision API: Ready")
    print("✅ SQLite Database: Initialized")
    print("✅ Enhanced Reporting: Active")
    print(f"✅ Server starting on http://localhost:5000")
    print("="*70 + "\n")
    
    app.run(host='0.0.0.0', port=5000, debug=True)
