# Diabetic Retinopathy Flask Backend with Frontend Integration
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
import torch
import torch.nn as nn
from torchvision import transforms, models
from PIL import Image
import pandas as pd
import numpy as np
import joblib
import os
import logging
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Configuration
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'csv', 'xlsx', 'xls'}

# Create upload folder
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Global variables for models
image_model = None
progression_model = None
device = None

# Configure Gemini API for DR-specific care plans
try:
    import google.generativeai as genai
    from dotenv import load_dotenv
    load_dotenv()
    
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
    if GEMINI_API_KEY:
        genai.configure(api_key=GEMINI_API_KEY)
        
        model_names = ['gemini-1.5-flash', 'gemini-1.5-pro', 'gemini-1.0-pro', 'gemini-pro']
        gemini_model = None
        
        for model_name in model_names:
            try:
                gemini_model = genai.GenerativeModel(model_name)
                test_response = gemini_model.generate_content("Hello")
                logger.info(f"SUCCESS: Gemini API configured with model: {model_name}")
                break
            except Exception as e:
                logger.warning(f"Failed to use model {model_name}: {e}")
                continue
        
        if gemini_model is None:
            logger.error("Could not initialize any Gemini model. Using fallback care plans.")
    else:
        logger.warning("GEMINI_API_KEY not found in environment variables.")
        gemini_model = None
except ImportError:
    logger.warning("Gemini API not available. Using fallback care plans only.")
    gemini_model = None

# Model Classes
class DRClassifier(nn.Module):
    def __init__(self, num_classes=3):
        super(DRClassifier, self).__init__()
        self.backbone = models.efficientnet_b0(pretrained=True)
        self.backbone.classifier = nn.Sequential(
            nn.Dropout(0.3),
            nn.Linear(self.backbone.classifier[1].in_features, 128),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(128, num_classes)
        )
    
    def forward(self, x):
        return self.backbone(x)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# UPDATED: New biomarker ranges function to match clinical table
def create_updated_biomarker_ranges():
    """Define updated biomarker ranges for each DR stage - Based on clinical table"""
    ranges = {
        0: {  # No DR - values should be less than the thresholds
            'HbA1c': (0, 6.4),  # <6.5
            'Fasting Glucose': (0, 109),  # ≤110
            'CRP': (0, 2.9),  # <3
            'VEGF': (0, 149),  # <150
            'IL-6': (0, 4.9),  # <5
            'TNF-alpha': (0, 7.9),  # <8
            'UACR': (0, 29),  # <30
            'Serum Creatinine': (0.6, 1.0)  # 0.6-1.0
        },
        1: {  # Proliferative DR - values in the specified ranges
            'HbA1c': (6.5, 7.5),  # 6.5-7.5
            'Fasting Glucose': (110, 130),  # 110-130
            'CRP': (3.0, 5.0),  # 3-5
            'VEGF': (150, 200),  # 150-200
            'IL-6': (5.0, 10.0),  # 5-10
            'TNF-alpha': (8.0, 12.0),  # 8-12
            'UACR': (30, 100),  # 30-100
            'Serum Creatinine': (0.7, 1.1)  # 0.7-1.1
        },
        2: {  # Proliferative DR (Severe) - values greater than thresholds
            'HbA1c': (9.5, 15.0),  # >9.5
            'Fasting Glucose': (200, 400),  # >200
            'CRP': (10.0, 50.0),  # >10
            'VEGF': (400, 1000),  # >400
            'IL-6': (30.0, 100.0),  # >30
            'TNF-alpha': (30.0, 100.0),  # >30
            'UACR': (1000, 5000),  # >1000
            'Serum Creatinine': (1.5, 5.0)  # >1.5
        }
    }
    return ranges

def load_models():
    """Load both models at startup and update biomarker ranges"""
    global image_model, progression_model, device
    
    try:
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        logger.info(f"Using device: {device}")
        
        # Load image classification model
        if os.path.exists('dr_classification_model.pth'):
            image_model = DRClassifier(num_classes=3)
            checkpoint = torch.load('dr_classification_model.pth', map_location=device)
            image_model.load_state_dict(checkpoint['model_state_dict'])
            image_model.eval()
            image_model.to(device)
            logger.info("DR image classification model loaded successfully")
        else:
            logger.error("DR image classification model not found!")
            return False
        
        # Load progression model and UPDATE ranges
        if os.path.exists('dr_progression_model.pkl'):
            progression_model = joblib.load('dr_progression_model.pkl')
            
            # CRITICAL UPDATE: Replace old ranges with new clinical ranges
            progression_model['biomarker_ranges'] = create_updated_biomarker_ranges()
            logger.info("DR progression model loaded and updated with new clinical ranges")
            
            # Log the updated ranges for verification
            logger.info("Updated biomarker ranges:")
            for stage, ranges in progression_model['biomarker_ranges'].items():
                stage_names = {0: "No DR", 1: "Proliferative DR", 2: "Severe Proliferative DR"}
                logger.info(f"  Stage {stage} ({stage_names[stage]}):")
                for biomarker, (min_val, max_val) in ranges.items():
                    logger.info(f"    {biomarker}: {min_val} - {max_val}")
                    
        else:
            logger.error("DR progression model not found!")
            return False
        
        return True
    except Exception as e:
        logger.error(f"Error loading models: {str(e)}")
        return False

def preprocess_image(image):
    """Preprocess image for model input"""
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])
    ])
    return transform(image).unsqueeze(0)

def predict_dr_stage(image):
    """Predict DR stage from OCT image"""
    try:
        processed_image = preprocess_image(image)
        processed_image = processed_image.to(device)
        
        with torch.no_grad():
            outputs = image_model(processed_image)
            probabilities = torch.nn.functional.softmax(outputs, dim=1)
            _, predicted = torch.max(outputs, 1)
        
        stage = predicted.item()
        confidence = probabilities[0][stage].item()
        
        return {
            'stage': stage,
            'confidence': confidence,
            'probabilities': probabilities[0].cpu().numpy().tolist()
        }
    except Exception as e:
        logger.error(f"Error in image prediction: {str(e)}")
        return None

def check_biomarker_compatibility(biomarker_values, predicted_stage):
    """Check if biomarker values are compatible with predicted DR stage"""
    try:
        ranges = progression_model['biomarker_ranges']
        stage_ranges = ranges[predicted_stage]
        
        compatible = True
        incompatible_biomarkers = []
        
        for biomarker, value in biomarker_values.items():
            if biomarker in stage_ranges:
                min_val, max_val = stage_ranges[biomarker]
                if not (min_val <= value <= max_val):
                    compatible = False
                    incompatible_biomarkers.append({
                        'biomarker': biomarker,
                        'value': value,
                        'expected_range': f"{min_val} - {max_val}"
                    })
        
        return compatible, incompatible_biomarkers
    except Exception as e:
        logger.error(f"Error checking biomarker compatibility: {str(e)}")
        return False, []

def predict_progression_time(biomarker_values):
    """Predict progression time using biomarker values"""
    try:
        model = progression_model['model']
        scaler = progression_model['scaler']
        feature_names = progression_model['feature_names']
        
        # Prepare features
        features = np.array([[biomarker_values[name] for name in feature_names]])
        features_scaled = scaler.transform(features)
        
        # Make prediction
        prediction = model.predict(features_scaled)[0]
        
        return max(1, round(prediction, 1))
    except Exception as e:
        logger.error(f"Error in progression prediction: {str(e)}")
        return None

# DR-specific care plan generation
def generate_dr_care_plan_with_gemini(stage, biomarkers, confidence):
    """Generate DR-specific care plan using Gemini API"""
    
    # Create detailed DR biomarker analysis
    biomarker_analysis = analyze_dr_biomarkers_for_prompt(biomarkers)
    
    prompt = f"""
You are a specialist ophthalmologist creating a personalized diabetic retinopathy care plan based on detailed biomarker analysis and OCT imaging results.

PATIENT CLINICAL PROFILE:
- Diabetic Retinopathy Stage: {stage}
- Diagnostic Confidence: {confidence:.1%}
- Biomarker Analysis: {biomarker_analysis}

BIOMARKER VALUES:
{format_dr_biomarkers_for_prompt(biomarkers)}

CRITICAL REQUIREMENTS:
1. Generate EXACTLY 5 care recommendations
2. Each recommendation should be 1-2 sentences (100-150 characters)
3. Make recommendations SPECIFIC to the DR stage and biomarker levels
4. Include both immediate actions and long-term strategies
5. Focus on diabetes management, retinal health, and vision preservation

FORMATTING REQUIREMENTS:
- Start each with number: "1.", "2.", "3.", "4.", "5."
- Be specific about frequency, duration, or intensity when relevant
- Reference diabetic retinopathy implications where appropriate

DR CARE PLAN FOCUS AREAS (tailor to biomarker profile):

For Glucose Control (HbA1c, Fasting Glucose):
- Intensive glucose monitoring and management
- Dietary modifications for glycemic control
- Medication adherence and optimization

For Inflammation Markers (CRP, IL-6, TNF-alpha):
- Anti-inflammatory interventions
- Lifestyle modifications to reduce inflammation
- Cardiovascular risk management

For Vascular Health (VEGF, UACR):
- Retinal vascular protection strategies
- Blood pressure and kidney function monitoring
- Anti-VEGF treatment considerations

STAGE-SPECIFIC CONSIDERATIONS:
{get_dr_stage_specific_guidance(stage)}

Generate 5 numbered recommendations that are:
- DR stage-appropriate
- Biomarker-informed
- Actionable and specific
- Evidence-based for diabetic retinopathy
- Patient and family-friendly

EXAMPLE FORMAT:
1. Maintain HbA1c below 7% through intensive glucose monitoring and dietary modifications to slow retinopathy progression
2. Schedule ophthalmology follow-up every 3-4 months for dilated fundus examination and OCT monitoring
3. Implement strict blood pressure control below 130/80 mmHg to reduce retinal vascular damage risk
4. Begin anti-inflammatory diet with omega-3 supplementation to address elevated inflammatory markers
5. Coordinate with endocrinologist for diabetes medication optimization based on current biomarker profile

NOW GENERATE 5 SPECIFIC DR CARE RECOMMENDATIONS:
"""

    try:
        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = gemini_model.generate_content(
                    prompt,
                    generation_config={
                        'temperature': 0.4,
                        'top_p': 0.9,
                        'max_output_tokens': 800,
                    }
                )
                
                if hasattr(response, 'candidates') and response.candidates:
                    if response.candidates[0].content.parts:
                        response_text = response.candidates[0].content.parts[0].text
                        break
                elif hasattr(response, 'text') and response.text:
                    response_text = response.text
                    break
                else:
                    continue
                    
            except Exception as e:
                logger.warning(f"Gemini API attempt {attempt + 1} failed: {e}")
                if attempt == max_retries - 1:
                    raise e
                continue
        
        recommendations = parse_gemini_response_strict(response_text)
        
        if len(recommendations) != 5:
            logger.warning(f"Gemini returned {len(recommendations)} recommendations. Using enhanced fallback.")
            return get_enhanced_dr_fallback_care_plan(stage, biomarkers)
        
        # Validate and enhance recommendations
        validated_recommendations = []
        for i, rec in enumerate(recommendations):
            rec = rec.strip()
            
            if len(rec) > 150:
                rec = rec[:147] + "..."
            elif len(rec) < 20:
                enhanced_fallback = get_enhanced_dr_fallback_care_plan(stage, biomarkers)
                rec = enhanced_fallback[i] if i < len(enhanced_fallback) else "Follow ophthalmology care protocols"
            
            validated_recommendations.append(rec)
        
        logger.info(f"Generated DR-specific care plan with {len(validated_recommendations)} recommendations")
        return validated_recommendations
        
    except Exception as e:
        logger.error(f"Error generating DR care plan with Gemini: {e}")
        return get_enhanced_dr_fallback_care_plan(stage, biomarkers)

# UPDATED: Analysis function with new thresholds
def analyze_dr_biomarkers_for_prompt(biomarkers):
    """Analyze DR biomarker levels for care planning context - UPDATED with new thresholds"""
    analysis = []
    
    # Glucose control analysis - UPDATED thresholds
    hba1c = biomarkers.get('HbA1c', 0)
    fasting_glucose = biomarkers.get('Fasting Glucose', 0)
    
    # Updated thresholds based on new clinical table
    if hba1c > 9.5 or fasting_glucose > 200:  # Stage 2 thresholds
        analysis.append("Poor glucose control indicating high retinopathy progression risk")
    elif hba1c > 7.5 or fasting_glucose > 130:  # Stage 1 upper thresholds
        analysis.append("Suboptimal glucose control suggesting moderate progression risk")
    elif hba1c > 6.5 or fasting_glucose > 110:  # Stage 1 lower thresholds
        analysis.append("Borderline glucose control requiring monitoring")
    else:
        analysis.append("Good glucose control indicating lower progression risk")
    
    # Inflammation analysis - UPDATED thresholds
    crp = biomarkers.get('CRP', 0)
    vegf = biomarkers.get('VEGF', 0)
    
    # Updated thresholds based on new clinical table
    if crp > 10 or vegf > 400:  # Stage 2 thresholds
        analysis.append("Elevated inflammation and angiogenic factors indicating active retinal damage")
    elif crp > 5 or vegf > 200:  # Stage 1 upper thresholds
        analysis.append("Moderate inflammation suggesting ongoing retinal stress")
    elif crp > 3 or vegf > 150:  # Stage 1 lower thresholds
        analysis.append("Mild inflammation requiring monitoring")
    else:
        analysis.append("Low inflammation indicating stable retinal environment")
    
    return "; ".join(analysis)

def format_dr_biomarkers_for_prompt(biomarkers):
    """Format DR biomarkers for the prompt with clinical context"""
    formatted = []
    for marker, value in biomarkers.items():
        if 'HbA1c' in marker:
            formatted.append(f"- {marker}: {value:.1f}% (glucose control marker)")
        elif 'Glucose' in marker:
            formatted.append(f"- {marker}: {value:.1f} mg/dL (acute glucose marker)")
        elif 'CRP' in marker:
            formatted.append(f"- {marker}: {value:.2f} mg/L (inflammation marker)")
        elif 'VEGF' in marker:
            formatted.append(f"- {marker}: {value:.1f} pg/mL (angiogenesis marker)")
        elif 'IL-6' in marker or 'TNF' in marker:
            formatted.append(f"- {marker}: {value:.2f} pg/mL (cytokine marker)")
        elif 'UACR' in marker:
            formatted.append(f"- {marker}: {value:.1f} mg/g (kidney function marker)")
        elif 'Creatinine' in marker:
            formatted.append(f"- {marker}: {value:.2f} mg/dL (kidney function marker)")
        else:
            formatted.append(f"- {marker}: {value:.2f}")
    return "\n".join(formatted)

def get_dr_stage_specific_guidance(stage):
    guidance = {
        'No DR': """
        Focus on primary prevention and risk factor modification...
        """,
        'Non Proliferative DR': """
        Early intervention and careful monitoring required. Focus on preventing progression.
        Implement regular ophthalmology follow-ups and optimize diabetes management.
        """,
        'Proliferative DR': """
        Intensive monitoring and intervention required. Consider anti-VEGF therapy and laser treatment...
        """
    }
    return guidance.get(stage, guidance['Non Proliferative DR'])

# UPDATED: Enhanced fallback care plan with new thresholds
def get_enhanced_dr_fallback_care_plan(stage, biomarkers):
    """Enhanced fallback care plans that consider DR biomarker levels - UPDATED thresholds"""
    
    # Analyze biomarkers for tailored recommendations - UPDATED thresholds
    glucose_high = biomarkers.get('HbA1c', 0) > 7.5 or biomarkers.get('Fasting Glucose', 0) > 130  # Updated
    inflammation_high = biomarkers.get('CRP', 0) > 5 or biomarkers.get('VEGF', 0) > 200  # Updated
    severe_glucose = biomarkers.get('HbA1c', 0) > 9.5 or biomarkers.get('Fasting Glucose', 0) > 200  # New
    severe_inflammation = biomarkers.get('CRP', 0) > 10 or biomarkers.get('VEGF', 0) > 400  # New
    
    base_plans = {
        'No DR': [
            "Maintain HbA1c below 6.5% through regular glucose monitoring and dietary management to prevent DR onset",
            "Schedule annual comprehensive dilated eye examinations to detect early retinal changes",
            "Implement cardiovascular risk reduction through blood pressure control and lipid management",
            "Follow diabetic diet with low glycemic index foods and regular meal timing for glucose stability",
            "Engage in regular aerobic exercise 150 minutes weekly to improve insulin sensitivity and vascular health"
        ],
        'Proliferative DR': [
            "Schedule immediate ophthalmology consultation for anti-VEGF therapy evaluation and laser treatment consideration",
            "Implement intensive glucose monitoring with HbA1c target below 7% to slow retinopathy progression",
            "Coordinate multidisciplinary diabetes care with endocrinologist for medication optimization",
            "Monitor for diabetic macular edema symptoms and report vision changes immediately to eye care provider",
            "Maintain strict blood pressure control below 130/80 mmHg to reduce retinal vascular complications"
        ],
        'Moderate DR': [
            "Schedule ophthalmology follow-up every 3-4 months for dilated examination and OCT monitoring",
            "Optimize diabetes management with HbA1c target below 7.5% to prevent progression to proliferative stage",
            "Implement anti-inflammatory interventions including omega-3 supplementation and Mediterranean diet",
            "Monitor kidney function regularly with UACR and creatinine testing due to diabetic nephropathy risk",
            "Educate patient on retinopathy warning signs including sudden vision changes or floaters"
        ]
    }
    
    plan = base_plans.get(stage, base_plans['Proliferative DR'])
    
    # Modify recommendations based on biomarker profile - UPDATED logic
    if severe_glucose:
        # Severe glucose control issues
        plan[1] = plan[1].replace("HbA1c target below 7%", "urgent HbA1c reduction below 9.5% with endocrinologist consultation")
    elif glucose_high:
        # Moderate glucose control issues
        plan[1] = plan[1].replace("HbA1c target below 7%", "intensive HbA1c target below 7% with continuous glucose monitoring")
    
    if severe_inflammation:
        # Severe inflammation
        plan[2] = plan[2].replace("dietary management", "immediate anti-inflammatory therapy with specialist consultation")
    elif inflammation_high:
        # Moderate inflammation
        plan[2] = plan[2].replace("dietary management", "anti-inflammatory diet with curcumin and omega-3 supplements")
    
    return plan

def parse_gemini_response_strict(response_text):
    """Parse Gemini response with strict validation for exactly 5 numbered recommendations"""
    recommendations = []
    lines = response_text.strip().split('\n')
    
    expected_numbers = ['1.', '2.', '3.', '4.', '5.']
    
    for line in lines:
        line = line.strip()
        
        if not line:
            continue
            
        for i, expected_num in enumerate(expected_numbers):
            if line.startswith(expected_num):
                clean_line = line[len(expected_num):].strip()
                clean_line = clean_line.lstrip('-•*: ')
                
                if len(clean_line) >= 15:
                    recommendations.append(clean_line)
                    break
        
        if len(recommendations) == 5:
            break
    
    return recommendations

def get_fallback_dr_care_plan(stage):
    """Basic fallback DR care plans with exactly 5 recommendations"""
    care_plans = {
        'No DR': [
            "Maintain HbA1c below 6.5% through regular glucose monitoring and medication adherence",
            "Schedule annual comprehensive dilated eye examinations for early DR detection",
            "Follow diabetic diet with consistent carbohydrate counting and portion control",
            "Engage in regular aerobic exercise 30 minutes daily to improve glucose control",
            "Monitor blood pressure and maintain below 130/80 mmHg for vascular protection"
        ],
        'Proliferative DR': [
            "Schedule urgent ophthalmology consultation for anti-VEGF therapy evaluation",
            "Implement intensive glucose monitoring with HbA1c target below 7%",
            "Monitor for vision changes and report symptoms immediately to eye doctor",
            "Coordinate care with endocrinologist for optimal diabetes medication management",
            "Avoid activities that increase intraocular pressure such as heavy lifting"
        ],
        'Moderate DR': [
            "Schedule ophthalmology follow-up every 3-4 months for progression monitoring",
            "Optimize diabetes control with HbA1c target below 7.5%",
            "Implement blood pressure control below 130/80 mmHg to reduce progression risk",
            "Follow anti-inflammatory diet with omega-3 rich foods for retinal health",
            "Monitor kidney function regularly due to associated diabetic nephropathy risk"
        ]
    }
    
    return care_plans.get(stage, care_plans['Proliferative DR'])

# API Routes
@app.route('/')
def index():
    """Serve the main frontend page"""
    return send_from_directory('.', 'index.html')

@app.route('/<path:filename>')
def serve_static(filename):
    """Serve static files"""
    return send_from_directory('.', filename)

@app.route('/api/analyze', methods=['POST'])
def analyze_patient_data():
    """Main API endpoint for DR patient analysis"""
    try:
        if image_model is None:
            return jsonify({'error': 'DR image classification model not loaded'}), 500
        
        if 'mri_image' not in request.files or 'biomarker_data' not in request.files:
            return jsonify({'error': 'Missing required files (OCT image and biomarker data)'}), 400
        
        oct_file = request.files['mri_image']  # OCT image (keeping 'mri_image' for frontend compatibility)
        biomarker_file = request.files['biomarker_data']
        
        # Process OCT image
        image = Image.open(oct_file.stream).convert('RGB')
        
        # Predict DR stage
        stage_result = predict_dr_stage(image)
        
        if stage_result is None:
            return jsonify({'error': 'Failed to predict DR stage'}), 500
        
        # Process biomarker file
        if biomarker_file.filename.endswith('.csv'):
            biomarker_df = pd.read_csv(biomarker_file)
        elif biomarker_file.filename.endswith(('.xlsx', '.xls')):
            biomarker_df = pd.read_excel(biomarker_file)
        else:
            return jsonify({'error': 'Unsupported biomarker file format'}), 400
        
        # Extract biomarker values
        required_biomarkers = ['HbA1c', 'Fasting Glucose', 'CRP', 'VEGF', 
                             'IL-6', 'TNF-alpha', 'UACR', 'Serum Creatinine']
        
        missing_biomarkers = [b for b in required_biomarkers if b not in biomarker_df.columns]
        if missing_biomarkers:
            return jsonify({
                'error': f'Missing required biomarkers: {missing_biomarkers}'
            }), 400
        
        # Use first row of biomarker data
        biomarker_values = {}
        for biomarker in required_biomarkers:
            biomarker_values[biomarker] = float(biomarker_df[biomarker].iloc[0])
        
        # Check compatibility
        predicted_stage = stage_result['stage']
        stage_names = ['No DR', 'Non Proliferative DR', 'Proliferative DR']
        stage_name = stage_names[predicted_stage]
        
        compatible, incompatible_biomarkers = check_biomarker_compatibility(
            biomarker_values, predicted_stage
        )
        
        result = {
            'predicted_stage': stage_name,
            'stage_index': predicted_stage,
            'confidence': stage_result['confidence'],
            'all_probabilities': {stage_names[i]: float(prob) for i, prob in enumerate(stage_result['probabilities'])},
            'compatible': compatible,
            'biomarkers': biomarker_values
        }
        
        if compatible and progression_model is not None:
            # Predict progression time
            progression_time = predict_progression_time(biomarker_values)
            if progression_time is not None:
                result['progression_months'] = progression_time
            else:
                result['progression_months'] = 0.0
        else:
            result['progression_months'] = 0.0
            if not compatible:
                result['incompatible_biomarkers'] = incompatible_biomarkers
        
        return jsonify({
            'success': True,
            'results': result
        })
        
    except Exception as e:
        logger.error(f"Error in analyze_patient_data: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/generate_care_plan', methods=['POST'])
def generate_care_plan():
    """Generate DR-specific care plan"""
    try:
        data = request.json
        stage = data.get('stage', '')
        biomarkers = data.get('biomarkers', {})
        confidence = data.get('confidence', 0.0)
        
        logger.info(f"Generating DR care plan for stage: {stage}")
        
        if gemini_model:
            try:
                care_plan = generate_dr_care_plan_with_gemini(stage, biomarkers, confidence)
                plan_source = "AI-Generated"
            except Exception as e:
                logger.error(f"Gemini API error: {e}")
                care_plan = get_fallback_dr_care_plan(stage)
                plan_source = "Fallback"
        else:
            care_plan = get_fallback_dr_care_plan(stage)
            plan_source = "Fallback"
        
        if len(care_plan) != 5:
            logger.warning(f"Care plan has {len(care_plan)} points, adjusting to 5")
            fallback = get_fallback_dr_care_plan(stage)
            if len(care_plan) < 5:
                care_plan.extend(fallback[len(care_plan):5])
            else:
                care_plan = care_plan[:5]
        
        logger.info(f"Generated DR care plan with {len(care_plan)} recommendations ({plan_source})")
        
        return jsonify({
            'success': True,
            'care_plan': care_plan,
            'source': plan_source,
            'stage': stage,
            'recommendations_count': len(care_plan)
        })
        
    except Exception as e:
        logger.error(f"ERROR in generate_care_plan: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'model_loaded': image_model is not None,
        'progression_model_loaded': progression_model is not None,
        'gemini_configured': gemini_model is not None,
        'system_type': 'Diabetic Retinopathy Diagnosis',
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/initialize', methods=['POST'])
def initialize_models():
    """Initialize DR models"""
    
    data = request.get_json() or {}
    encoder_name = data.get('encoder', 'efficientnet_b0')  # Default for DR
    
    logger.info(f"Initializing DR models with encoder: {encoder_name}")
    
    # Load models
    models_loaded = load_models()
    
    return jsonify({
        'model_loaded': models_loaded,
        'progression_model_loaded': progression_model is not None,
        'gemini_configured': gemini_model is not None,
        'encoder_used': encoder_name,
        'system_type': 'Diabetic Retinopathy Diagnosis',
        'ready': models_loaded,
        'care_plan_available': True
    })

@app.errorhandler(413)
def too_large(e):
    return jsonify({'error': 'File too large. Maximum size is 16MB.'}), 413

@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(e):
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    print("Diabetic Retinopathy Diagnosis System - Flask Backend")
    print("=" * 60)
    
    if gemini_model:
        print("SUCCESS: Gemini API configured for DR care plans")
    else:
        print("WARNING: Gemini API not available - using fallback DR care plans")
    
    print("\nLooking for trained DR models...")
    
    # Check for DR model files
    dr_image_model = 'dr_classification_model.pth'
    dr_progression_model = 'dr_progression_model.pkl'
    
    if os.path.exists(dr_image_model):
        print(f"✓ Found: {dr_image_model}")
    else:
        print(f"✗ Missing: {dr_image_model}")
    
    if os.path.exists(dr_progression_model):
        print(f"✓ Found: {dr_progression_model}")
    else:
        print(f"✗ Missing: {dr_progression_model}")
    
    # Load models
    if os.path.exists(dr_image_model) and os.path.exists(dr_progression_model):
        models_loaded = load_models()
        
        print("=" * 60)
        if models_loaded:
            print("SYSTEM READY!")
            print("SUCCESS: DR image classification model: LOADED")
            print("SUCCESS: DR progression model: LOADED")
            print("✓ Biomarker compatibility checking: ENABLED")
            print("✓ Stage-based progression prediction: ENABLED")
            print("✓ Updated clinical biomarker ranges: APPLIED")
        else:
            print("SYSTEM INITIALIZATION FAILED")
            print("ERROR: Failed to load DR models")
    else:
        print("ERROR: DR model files not found!")
        print("Please ensure you have:")
        print("- dr_classification_model.pth (from image training)")
        print("- dr_progression_model.pkl (from RF training)")
    
    if gemini_model:
        print("DR-specific AI care plan generation: ENABLED")
    else:
        print("DR care plan generation: FALLBACK MODE")
    
    print(f"\nFrontend available at: http://localhost:5000")
    print(f"API endpoints at: http://localhost:5001/api/")
    print("=" * 60)
    
    app.run(debug=True, host='0.0.0.0', port=5001)