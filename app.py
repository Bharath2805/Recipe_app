"""
================================================================================
NUTRIWELL KITCHEN - STREAMLIT USER INTERFACE
================================================================================

This is the main user interface file for the NutriWell Kitchen recipe generation
application. It provides a web-based interface using Streamlit that allows users
to:

1. Select validation mode (STRICT, FLEXIBLE, or FUSION)
2. Input ingredients or recipe names
3. Validate ingredients using AI agents
4. Generate complete recipes with nutrition and allergen data
5. View and manage saved recipes

The app uses a 4-step workflow:
- Step 1: Setup (choose validation mode and cuisine)
- Step 2: Ingredients (input ingredients or recipe name)
- Step 3: AI Validation (validate ingredient combinations)
- Step 4: Recipe Generation (create complete recipe)

Key Features:
- Neon dark theme UI with smooth animations
- Three validation modes (strict/flexible/fusion)
- Multi-agent AI system (CrewAI)
- Comprehensive nutrition and allergen analysis
- Auto-save functionality for generated recipes
- Structured recipe display with all details

================================================================================
"""

import streamlit as st
import json
import sys
from pathlib import Path
import os
from dotenv import load_dotenv
import traceback
import re
from typing import Dict, List, Optional, Union, Any

# ============================================================================
# ENVIRONMENT SETUP
# ============================================================================
# Load environment variables from .env file (for API keys, etc.)
load_dotenv()

# ============================================================================
# PYTHON PATH CONFIGURATION
# ============================================================================
# Add the project source directory to Python path so we can import modules
# This allows importing from src/recipe_appp/ directory
current_dir = Path(__file__).parent
src_path = current_dir / 'src' / 'recipe_appp'
if src_path.exists():
    sys.path.insert(0, str(src_path))
else:
    # Fallback for different directory structures (in case app.py is in a different location)
    alt_path = current_dir.parent / 'src' / 'recipe_appp'
    if alt_path.exists():
        sys.path.insert(0, str(alt_path))

# ============================================================================
# MODULE IMPORTS
# ============================================================================
# Import core functions and classes from the recipe app modules
try:
    # Main crew functions for recipe generation and validation
    from crew import create_recipe_crew, run_recipe_generation, validate_ingredients
    # Data models for cuisine types, meal types, etc.
    from models import CuisineType, MealType, DishType, get_cuisine_suggestions
    # Token tracking for monitoring AI usage
    from token_tracker import start_recipe_tracking, end_recipe_tracking
except ImportError as e:
    # If imports fail, show error and stop the app
    st.error(f"❌ Import Error: {e}")
    st.error("Please ensure all files are in the correct directory structure")
    st.stop()

# ============================================================================
# STREAMLIT PAGE CONFIGURATION
# ============================================================================
# Configure the Streamlit page appearance and layout
st.set_page_config(
    page_title="NutriWell - AI Recipe Generator",  # Browser tab title
    page_icon="🍳",  # Browser tab icon
    layout="wide",  # Use wide layout for better use of screen space
    initial_sidebar_state="expanded"  # Sidebar starts expanded
)

# ============================================================================
# COMMERCIAL-GRADE UI STYLING - NEON DARK THEME
# ============================================================================
# This section defines all the CSS styling for the application.
# The theme is a "neon dark" design with:
# - Dark background (#0A0E27) with gradient overlays
# - Neon accent colors (cyan #00F5FF, purple #9D4EDD, pink #FF006E)
# - Smooth animations and transitions
# - Glow effects on interactive elements
# - Responsive design with hover effects
# ============================================================================
st.markdown("""
<style>
    /* Main Theme Colors - Neon Dark Theme */
    :root {
        --primary-color: #00F5FF;
        --primary-dark: #00D4E6;
        --secondary-color: #9D4EDD;
        --accent-color: #FF006E;
        --success-color: #39FF14;
        --warning-color: #FFBE0B;
        --danger-color: #FF006E;
        --bg-color: #0A0E27;
        --card-bg: #1A1F3A;
        --card-bg-hover: #252B4A;
        --text-primary: #E0E0E0;
        --text-secondary: #B0B0B0;
        --border-color: #2A2F4A;
        --neon-glow: 0 0 10px, 0 0 20px, 0 0 30px;
        --shadow-sm: 0 2px 8px rgba(0, 245, 255, 0.1);
        --shadow-md: 0 4px 16px rgba(0, 245, 255, 0.2);
        --shadow-lg: 0 8px 32px rgba(0, 245, 255, 0.3);
        --neon-primary-glow: 0 0 5px #00F5FF, 0 0 10px #00F5FF, 0 0 15px #00F5FF;
        --neon-purple-glow: 0 0 5px #9D4EDD, 0 0 10px #9D4EDD, 0 0 15px #9D4EDD;
        --neon-pink-glow: 0 0 5px #FF006E, 0 0 10px #FF006E, 0 0 15px #FF006E;
    }
    
    /* Global Styles - Dark Theme */
    .main {
        background: linear-gradient(135deg, #0A0E27 0%, #1A1F3A 100%);
        padding: 2rem 1rem;
        animation: fadeIn 0.5s ease-in;
        min-height: 100vh;
    }
    
    body {
        background: #0A0E27 !important;
        color: var(--text-primary) !important;
    }
    
    /* Scrollbar Styling */
    ::-webkit-scrollbar {
        width: 10px;
    }
    
    ::-webkit-scrollbar-track {
        background: #0A0E27;
    }
    
    ::-webkit-scrollbar-thumb {
        background: linear-gradient(180deg, #00F5FF 0%, #9D4EDD 100%);
        border-radius: 5px;
    }
    
    ::-webkit-scrollbar-thumb:hover {
        background: linear-gradient(180deg, #00D4E6 0%, #8B3DD0 100%);
        box-shadow: 0 0 10px rgba(0, 245, 255, 0.5);
    }
    
    /* Smooth Page Transitions */
    @keyframes fadeIn {
        from {
            opacity: 0;
            transform: translateY(10px);
        }
        to {
            opacity: 1;
            transform: translateY(0);
        }
    }
    
    @keyframes slideIn {
        from {
            opacity: 0;
            transform: translateX(-20px);
        }
        to {
            opacity: 1;
            transform: translateX(0);
        }
    }
    
    @keyframes scaleIn {
        from {
            opacity: 0;
            transform: scale(0.95);
        }
        to {
            opacity: 1;
            transform: scale(1);
        }
    }
    
    @keyframes pulse {
        0%, 100% {
            opacity: 1;
        }
        50% {
            opacity: 0.7;
        }
    }
    
    @keyframes shimmer {
        0% {
            background-position: -1000px 0;
        }
        100% {
            background-position: 1000px 0;
        }
    }
    
    /* Remove extra spacing */
    .element-container {
        margin-bottom: 0.5rem !important;
        animation: fadeIn 0.6s ease-in;
    }
    
    /* Fix text area visibility - Dark Theme */
    .stTextArea textarea {
        background-color: var(--card-bg) !important;
        color: var(--text-primary) !important;
        border: 1px solid var(--border-color) !important;
        transition: all 0.3s ease;
    }
    
    .stTextArea textarea:focus {
        transform: scale(1.01);
        border-color: var(--primary-color) !important;
        box-shadow: var(--neon-primary-glow) !important;
        background-color: var(--card-bg-hover) !important;
    }
    
    .stTextInput input {
        background-color: var(--card-bg) !important;
        color: var(--text-primary) !important;
        border: 1px solid var(--border-color) !important;
        transition: all 0.3s ease;
    }
    
    .stTextInput input:focus {
        transform: scale(1.01);
        border-color: var(--primary-color) !important;
        box-shadow: var(--neon-primary-glow) !important;
        background-color: var(--card-bg-hover) !important;
    }
    
    /* Header Styling - Neon Dark */
    h1 {
        color: var(--primary-color) !important;
        font-weight: 700 !important;
        font-size: 2.5rem !important;
        margin-bottom: 0.5rem !important;
        text-shadow: var(--neon-primary-glow);
        animation: fadeIn 0.8s ease-in;
    }
    
    h2 {
        color: #B8E6FF !important;
        font-weight: 600 !important;
        font-size: 1.75rem !important;
        margin-top: 1.5rem !important;
        margin-bottom: 1rem !important;
        text-shadow: 0 0 10px #00F5FF, 0 0 20px #00F5FF, 0 0 30px #00F5FF, 0 0 40px #00F5FF, 0 0 50px #00F5FF;
    }
    
    h2, h3 {
        color: #B8E6FF !important;
        text-shadow: 0 0 10px #00F5FF, 0 0 20px #00F5FF, 0 0 30px #00F5FF !important;
    }
    
    h3 {
        color: #B8E6FF !important;
        font-weight: 600 !important;
        font-size: 1.5rem !important;
        text-shadow: 0 0 10px #00F5FF, 0 0 20px #00F5FF, 0 0 30px #00F5FF !important;
    }
    
    p, span, div {
        color: var(--text-primary) !important;
    }
    
    /* Card Styling with Neon Animations */
    .stCard {
        background: var(--card-bg);
        border-radius: 12px;
        padding: 1.5rem;
        box-shadow: var(--shadow-md);
        border: 1px solid var(--border-color);
        margin-bottom: 1.5rem;
        animation: fadeIn 0.6s ease-in;
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    }
    
    .stCard:hover {
        transform: translateY(-4px);
        box-shadow: var(--neon-primary-glow), var(--shadow-lg);
        border-color: var(--primary-color);
        background: var(--card-bg-hover);
    }
    
    /* Animated Cards - Neon Dark */
    [class*="card"], [style*="border-radius"][style*="background"] {
        animation: scaleIn 0.5s ease-out;
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
    }
    
    [class*="card"]:hover, [style*="border-radius"][style*="background"]:hover {
        transform: translateY(-2px);
        box-shadow: var(--neon-primary-glow), 0 6px 20px rgba(0, 245, 255, 0.2);
    }
    
    /* Button Styling with Neon Animations */
    .stButton > button {
        background: linear-gradient(135deg, var(--primary-color) 0%, var(--secondary-color) 100%);
        color: #0A0E27;
        border: none;
        border-radius: 8px;
        padding: 0.75rem 2rem;
        font-weight: 700;
        font-size: 1rem;
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        box-shadow: var(--neon-primary-glow);
        position: relative;
        overflow: hidden;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    
    .stButton > button::before {
        content: '';
        position: absolute;
        top: 50%;
        left: 50%;
        width: 0;
        height: 0;
        border-radius: 50%;
        background: rgba(255, 255, 255, 0.3);
        transform: translate(-50%, -50%);
        transition: width 0.6s, height 0.6s;
    }
    
    .stButton > button:hover::before {
        width: 300px;
        height: 300px;
    }
    
    .stButton > button:hover {
        transform: translateY(-3px) scale(1.02);
        box-shadow: var(--neon-primary-glow), var(--neon-purple-glow), 0 6px 30px rgba(0, 245, 255, 0.4);
        background: linear-gradient(135deg, var(--secondary-color) 0%, var(--primary-color) 100%);
    }
    
    .stButton > button:active {
        transform: translateY(-1px) scale(0.98);
        transition: all 0.1s ease;
        box-shadow: var(--neon-primary-glow);
    }
    
    /* Sidebar Styling - Neon Dark */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0A0E27 0%, #1A1F3A 100%);
        border-right: 2px solid var(--primary-color);
        box-shadow: var(--neon-primary-glow);
    }
    
    [data-testid="stSidebar"] .css-1d391kg {
        color: white;
    }
    
    [data-testid="stSidebar"] h1 {
        color: white !important;
        -webkit-text-fill-color: white !important;
    }
    
    [data-testid="stSidebar"] .stMarkdown {
        color: rgba(255, 255, 255, 0.9);
    }
    
    /* Progress Indicator with Animations */
    .progress-step {
        background: var(--card-bg);
        border-radius: 10px;
        padding: 1rem;
        text-align: center;
        box-shadow: var(--shadow-sm);
        border: 2px solid var(--border-color);
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
        animation: fadeIn 0.6s ease-in;
        position: relative;
        overflow: hidden;
    }
    
    .progress-step::before {
        content: '';
        position: absolute;
        top: 0;
        left: -100%;
        width: 100%;
        height: 100%;
        background: linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent);
        transition: left 0.5s;
    }
    
    .progress-step:hover::before {
        left: 100%;
    }
    
    .progress-step.active {
        border-color: var(--primary-color);
        background: linear-gradient(135deg, rgba(0, 245, 255, 0.15) 0%, rgba(157, 78, 221, 0.15) 100%);
        box-shadow: var(--neon-primary-glow);
        transform: scale(1.05);
        animation: pulse 2s ease-in-out infinite;
    }
    
    .progress-step.completed {
        border-color: var(--success-color);
        background: linear-gradient(135deg, rgba(57, 255, 20, 0.15) 0%, rgba(57, 255, 20, 0.05) 100%);
        box-shadow: 0 0 10px rgba(57, 255, 20, 0.5);
        animation: scaleIn 0.5s ease-out;
    }
    
    .progress-step.completed::after {
        content: '✓';
        position: absolute;
        top: 5px;
        right: 5px;
        color: var(--success-color);
        font-weight: bold;
        text-shadow: 0 0 10px var(--success-color);
        animation: scaleIn 0.3s ease-out 0.2s both;
    }
    
    /* Info Boxes */
    .stInfo {
        background: linear-gradient(135deg, rgba(26, 101, 158, 0.1) 0%, rgba(26, 101, 158, 0.05) 100%);
        border-left: 4px solid var(--accent-color);
        border-radius: 8px;
        padding: 1rem;
    }
    
    .stSuccess {
        background: linear-gradient(135deg, rgba(6, 167, 125, 0.1) 0%, rgba(6, 167, 125, 0.05) 100%);
        border-left: 4px solid var(--success-color);
        border-radius: 8px;
        padding: 1rem;
    }
    
    .stWarning {
        background: linear-gradient(135deg, rgba(255, 182, 39, 0.1) 0%, rgba(255, 182, 39, 0.05) 100%);
        border-left: 4px solid var(--warning-color);
        border-radius: 8px;
        padding: 1rem;
    }
    
    /* Metric Cards */
    [data-testid="stMetricValue"] {
        font-size: 2rem !important;
        font-weight: 700 !important;
        color: var(--primary-color) !important;
    }
    
    [data-testid="stMetricLabel"] {
        font-size: 0.9rem !important;
        color: var(--text-secondary) !important;
        font-weight: 500 !important;
    }
    
    /* Input Styling */
    .stTextInput > div > div > input {
        border-radius: 8px;
        border: 2px solid var(--border-color);
        transition: all 0.3s ease;
    }
    
    .stTextInput > div > div > input:focus {
        border-color: var(--primary-color);
        box-shadow: var(--neon-primary-glow);
        outline: none;
    }
    
    .stTextInput > div > div > input::placeholder {
        color: var(--text-secondary) !important;
        opacity: 0.6;
    }
    
    .stTextArea > div > div > textarea {
        border-radius: 8px;
        border: 2px solid var(--border-color);
        transition: all 0.3s ease;
    }
    
    .stTextArea > div > div > textarea:focus {
        border-color: var(--primary-color);
        box-shadow: var(--neon-primary-glow);
        outline: none;
    }
    
    .stTextArea > div > div > textarea::placeholder {
        color: var(--text-secondary) !important;
        opacity: 0.6;
    }
    
    /* Selectbox Styling with Animations */
    .stSelectbox > div > div > select {
        border-radius: 8px;
        border: 2px solid var(--border-color);
        transition: all 0.3s ease;
    }
    
    .stSelectbox > div > div > select:hover {
        border-color: var(--primary-color);
        box-shadow: 0 0 0 3px rgba(44, 62, 80, 0.1);
    }
    
    .stSelectbox > div > div > select:focus {
        transform: scale(1.01);
        box-shadow: 0 4px 12px rgba(44, 62, 80, 0.15);
    }
    
    /* Checkbox and Radio Animations */
    .stCheckbox, .stRadio {
        animation: fadeIn 0.5s ease-in;
    }
    
    .stCheckbox > label, .stRadio > label {
        transition: all 0.2s ease;
    }
    
    .stCheckbox > label:hover, .stRadio > label:hover {
        transform: translateX(4px);
        color: var(--primary-color);
    }
    
    /* Tabs Styling with Animations */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        background-color: var(--bg-color);
        padding: 0.5rem;
        border-radius: 10px;
        animation: fadeIn 0.5s ease-in;
    }
    
    .stTabs [data-baseweb="tab"] {
        border-radius: 8px;
        padding: 0.75rem 1.5rem;
        font-weight: 600;
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        position: relative;
        overflow: hidden;
    }
    
    .stTabs [data-baseweb="tab"]::before {
        content: '';
        position: absolute;
        bottom: 0;
        left: 50%;
        width: 0;
        height: 3px;
        background: var(--primary-color);
        transform: translateX(-50%);
        transition: width 0.3s ease;
    }
    
    .stTabs [data-baseweb="tab"]:hover::before {
        width: 80%;
    }
    
    .stTabs [data-baseweb="tab"]:hover {
        transform: translateY(-2px);
        background: rgba(44, 62, 80, 0.05);
    }
    }
    
    .stTabs [aria-selected="true"] {
        background: linear-gradient(135deg, var(--primary-color) 0%, var(--secondary-color) 100%);
        color: #0A0E27;
        box-shadow: var(--neon-primary-glow);
        font-weight: 700;
    }
    
    /* Recipe Card */
    .recipe-card {
        background: var(--card-bg);
        border-radius: 16px;
        padding: 2rem;
        box-shadow: var(--shadow-lg);
        margin-bottom: 2rem;
        border: 1px solid var(--border-color);
    }
    
    /* Badge Styling */
    .badge {
        display: inline-block;
        padding: 0.4rem 0.8rem;
        border-radius: 20px;
        font-size: 0.85rem;
        font-weight: 600;
        margin: 0.25rem;
    }
    
    .badge-success {
        background: rgba(6, 167, 125, 0.15);
        color: var(--success-color);
        border: 1px solid rgba(6, 167, 125, 0.3);
    }
    
    .badge-warning {
        background: rgba(255, 182, 39, 0.15);
        color: var(--warning-color);
        border: 1px solid rgba(255, 182, 39, 0.3);
    }
    
    .badge-info {
        background: rgba(26, 101, 158, 0.15);
        color: var(--accent-color);
        border: 1px solid rgba(26, 101, 158, 0.3);
    }
    
    /* Divider */
    hr {
        border: none;
        height: 2px;
        background: linear-gradient(90deg, transparent 0%, var(--border-color) 50%, transparent 100%);
        margin: 2rem 0;
    }
    
    /* Loading Spinner */
    .stSpinner > div {
        border-color: var(--primary-color) transparent transparent transparent;
    }
    
    /* Checkbox Styling */
    .stCheckbox label {
        font-weight: 500;
        color: var(--text-primary);
    }
    
    /* Radio Button Styling */
    .stRadio label {
        font-weight: 500;
        color: var(--text-primary);
    }
    
    /* Custom Container */
    .custom-container {
        background: var(--card-bg);
        border-radius: 12px;
        padding: 2rem;
        box-shadow: var(--shadow-md);
        margin: 1.5rem 0;
        border: 1px solid var(--border-color);
    }
    
    /* Gradient Text */
    .gradient-text {
        background: linear-gradient(135deg, var(--primary-color) 0%, var(--primary-dark) 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        background-clip: text;
        font-weight: 700;
    }
    /* Custom Animation Classes */
    .fade-in {
        animation: fadeIn 0.6s ease-in;
    }
    
    .slide-in {
        animation: slideIn 0.6s ease-out;
    }
    
    .scale-in {
        animation: scaleIn 0.5s ease-out;
    }
    
    /* Smooth Transitions for All Interactive Elements */
    * {
        transition-property: transform, opacity, box-shadow, background-color, border-color;
        transition-duration: 0.3s;
        transition-timing-function: cubic-bezier(0.4, 0, 0.2, 1);
    }
    
    /* Prevent animation on page load for better performance */
    @media (prefers-reduced-motion: reduce) {
        *, *::before, *::after {
            animation-duration: 0.01ms !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.01ms !important;
        }
    }
</style>
""", unsafe_allow_html=True)

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
# These functions provide utility functionality for:
# - Safe image display with fallbacks
# - JSON extraction from various formats
# - Recipe data parsing and extraction
# - Text cleaning and ingredient parsing
# ============================================================================

def safe_image_display(image_url: str, caption: str = "Recipe Image", 
                       use_container_width: bool = True, 
                       fallback_text: str = "🍳") -> bool:
    """Display recipe images with fallback handling.
    
    Attempts to display recipe images via Streamlit. If the image URL is invalid,
    a placeholder, or fails to load, displays an emoji fallback instead of a
    broken image icon.
    
    Args:
        image_url: URL or file path to the image.
        caption: Text to display below the image.
        use_container_width: Whether to use full container width for image.
        fallback_text: Emoji or text to display if image fails.
        
    Returns:
        True if image displayed successfully, False if fallback was used.
    """
    if not image_url or image_url.startswith('placeholder_') or image_url == "placeholder_main_image.jpg":
        # Show emoji or text fallback instead of broken image
        st.markdown(f"<div style='text-align: center; font-size: 4em; padding: 20px; background: #f0f0f0; border-radius: 10px;'>{fallback_text}</div>", unsafe_allow_html=True)
        st.caption(f"📸 {caption}")
        return False
    
    try:
        # Try to display the image
        st.image(image_url, caption=caption, use_container_width=use_container_width)
        return True
    except Exception as e:
        # Fallback to emoji display
        st.markdown(f"<div style='text-align: center; font-size: 4em; padding: 20px; background: #f0f0f0; border-radius: 10px;'>{fallback_text}</div>", unsafe_allow_html=True)
        st.caption(f"📸 {caption} (Image not available)")
        return False

def extract_recipe_from_saved_data(result_data: Any) -> Optional[Dict]:
    """Extract recipe JSON from saved data, handling multiple storage formats.
    
    Handles various data structures including direct dictionaries, nested
    dictionaries with 'result' keys, JSON strings, and multiple nesting levels.
    Recipes may be saved in different formats depending on generation process.
    
    Args:
        result_data: Saved recipe data (dict, string, or nested structure).
        
    Returns:
        Extracted recipe dictionary, or None if extraction fails.
    """
    if not result_data:
        return None
    
    # If it's already a dict with recipe fields, return it
    if isinstance(result_data, dict):
        # Check if it has recipe-like fields directly
        if any(key in result_data for key in ['title', 'ingredients', 'preparationDesc', 'nutrients', 'basicInformation']):
            return result_data
        
        # Check for nested 'result' key (common in saved format)
        if 'result' in result_data:
            nested = result_data['result']
            if isinstance(nested, dict):
                # Recursively check if this nested dict has recipe fields
                if any(key in nested for key in ['title', 'ingredients', 'preparationDesc', 'nutrients', 'basicInformation']):
                    return nested
                # If nested dict has another 'result', go deeper
                if 'result' in nested and isinstance(nested['result'], dict):
                    return nested['result']
            elif isinstance(nested, str):
                parsed = extract_json_from_text(nested)
                if parsed and isinstance(parsed, dict):
                    return parsed
    
    # If it's a string, try to parse it
    if isinstance(result_data, str):
        parsed = extract_json_from_text(result_data)
        if parsed and isinstance(parsed, dict):
            return parsed
    
    return None

def extract_json_from_text(text: str) -> Optional[Union[Dict, List]]:
    """Extract JSON from text using multiple parsing strategies.
    
    AI agents may return JSON wrapped in markdown code blocks, with escaped
    characters, or nested in strings. This function attempts multiple extraction
    strategies in order:
    
    1. Direct JSON parsing
    2. Extract from markdown code blocks (```json ... ```)
    3. Extract from generic code blocks (``` ... ```)
    4. Find JSON within text (locate { ... })
    5. Clean escaped characters and parse
    6. Remove common prefixes/suffixes and parse
    
    Args:
        text: Text that may contain JSON data.
        
    Returns:
        Parsed JSON object (dict or list), or None if all strategies fail.
    """
    if not text:
        return None
    
    if not isinstance(text, str):
        # If it's already a dict/list, return it
        if isinstance(text, (dict, list)):
            return text
        return None
    
    try:
        # Strategy 1: Direct JSON parsing
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 2: Extract from markdown code blocks (```json ... ```)
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
        if json_match:
            json_str = json_match.group(1).strip()
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 3: Extract from any code blocks (``` ... ```)
        json_match = re.search(r'```[a-zA-Z]*\s*(\{.*?\})\s*```', text, re.DOTALL)
        if json_match:
            json_str = json_match.group(1).strip()
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 4: Find JSON within the text (look for { ... })
        start = text.find('{')
        end = text.rfind('}') + 1
        
        if start != -1 and end > start:
            json_str = text[start:end]
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 5: Clean up escaped characters and parse
        # Handle escaped newlines from the result
        clean_text = text.replace('\\n', '\n').replace('\\"', '"')
        
        # Try to find JSON in cleaned text
        start = clean_text.find('{')
        end = clean_text.rfind('}') + 1
        
        if start != -1 and end > start:
            json_str = clean_text[start:end]
            return json.loads(json_str)
    except json.JSONDecodeError:
        pass
    
    try:
        # Strategy 6: Remove common prefixes/suffixes and parse
        clean_text = text.strip()
        
        # Remove markdown code block markers
        for prefix in ['```json', '```', 'json:', 'JSON:', 'Result:', 'Output:']:
            if clean_text.startswith(prefix):
                clean_text = clean_text[len(prefix):].strip()
        
        for suffix in ['```', '```json']:
            if clean_text.endswith(suffix):
                clean_text = clean_text[:-len(suffix)].strip()
        
        # Handle escaped characters
        clean_text = clean_text.replace('\\n', '\n').replace('\\"', '"')
        
        return json.loads(clean_text)
    except json.JSONDecodeError:
        pass
    
    print(f"⚠️ Could not extract JSON from text. Preview: {text[:200]}...")
    return None

def display_recipe(recipe_result: Dict) -> None:
    """Render complete recipe in structured format with error handling.
    
    Main function for displaying generated recipes. Extracts all recipe fields
    and renders them in a structured, visually appealing format including:
    title, images, servings, prep/cook times, ingredients, instructions,
    nutrition data, allergen information, and dietary labels.
    
    Args:
        recipe_result: Dictionary containing recipe data from AI generation.
    """
    try:
        recipe_text = recipe_result.get('recipe', '')
        
        # Use the enhanced JSON extraction
        recipe_json = extract_json_from_text(recipe_text)
        
        if not recipe_json:
            st.error("Could not parse recipe data - displaying raw output")
            
            # Try to extract key information from raw text
            if isinstance(recipe_text, str) and len(recipe_text) > 50:
                st.text_area("Recipe Content:", str(recipe_text)[:2000] + ("..." if len(str(recipe_text)) > 2000 else ""), height=400)
            else:
                st.text_area("Raw Recipe Output:", str(recipe_text), height=300)
            return
        
        # Extract fields using enhanced JSON structure with better error handling
        title, subtitle, title_image, additional_images, cuisine, servings, prep_time, cook_time, ingredients, prep_desc, other_info, nutrition_labels, nutrients, allergies, allergen_warnings = extract_recipe_fields(recipe_json)
        
        # Show validation mode info if available
        validation_mode = recipe_result.get('validation_mode', 'unknown')
        suggested_cuisine = recipe_result.get('suggested_cuisine')
        fusion_type = recipe_result.get('fusion_type')
        
        # Enhanced Title and basic info with validation mode badge
        st.markdown(f"""
        <div style='background: linear-gradient(135deg, rgba(255,107,53,0.1) 0%, rgba(26,101,158,0.1) 100%); border-radius: 16px; padding: 2rem; margin-bottom: 2rem; box-shadow: 0 4px 6px rgba(0,0,0,0.1);'>
            <h1 style='color: #FF6B35; margin: 0 0 0.5rem 0; font-size: 2.5rem;'>{title}</h1>
            <p style='color: #718096; font-size: 1.1rem; margin: 0; font-style: italic;'>{subtitle if subtitle else ''}</p>
        </div>
        """, unsafe_allow_html=True)
        
        # Mode badge
        mode_colors = {
            'strict': {'icon': '🔒', 'color': '#FF6B35', 'bg': 'rgba(255,107,53,0.1)'},
            'flexible': {'icon': '🔄', 'color': '#06A77D', 'bg': 'rgba(6,167,125,0.1)'}, 
            'fusion': {'icon': '🌍', 'color': '#FFB627', 'bg': 'rgba(255,182,39,0.1)'}
        }
        mode_style = mode_colors.get(validation_mode, {'icon': '🤖', 'color': '#1A659E', 'bg': 'rgba(26,101,158,0.1)'})
        
        mode_info = f"{mode_style['icon']} {validation_mode.upper()} Mode"
        if validation_mode == 'flexible' and suggested_cuisine:
            mode_info += f"<br><small style='color: #718096;'>AI suggested: {suggested_cuisine}</small>"
        elif validation_mode == 'fusion' and fusion_type:
            mode_info += f"<br><small style='color: #718096;'>Fusion: {fusion_type}</small>"
        
        st.markdown(f"""
        <div style='background: {mode_style['bg']}; border-left: 4px solid {mode_style['color']}; border-radius: 8px; padding: 1rem; margin-bottom: 1.5rem;'>
            <strong style='color: {mode_style['color']};'>{mode_info}</strong>
        </div>
        """, unsafe_allow_html=True)
        
        # Display main image with safe handling
        safe_image_display(title_image, caption=title, fallback_text="🍽️")
        
        # Enhanced Recipe details in cards
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.markdown(f"""
            <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.1); border-top: 4px solid #FF6B35;'>
                <div style='font-size: 2.5rem; font-weight: 700; color: #FF6B35; margin-bottom: 0.5rem;'>{servings or 'N/A'}</div>
                <div style='color: #718096; font-weight: 600;'>Servings</div>
            </div>
            """, unsafe_allow_html=True)
        with col2:
            st.markdown(f"""
            <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.1); border-top: 4px solid #06A77D;'>
                <div style='font-size: 2.5rem; font-weight: 700; color: #06A77D; margin-bottom: 0.5rem;'>{prep_time or 0}</div>
                <div style='color: #718096; font-weight: 600;'>Prep Time (min)</div>
            </div>
            """, unsafe_allow_html=True)
        with col3:
            st.markdown(f"""
            <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.1); border-top: 4px solid #FFB627;'>
                <div style='font-size: 2.5rem; font-weight: 700; color: #FFB627; margin-bottom: 0.5rem;'>{cook_time or 0}</div>
                <div style='color: #718096; font-weight: 600;'>Cook Time (min)</div>
            </div>
            """, unsafe_allow_html=True)
        with col4:
            st.markdown(f"""
            <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.1); border-top: 4px solid #1A659E;'>
                <div style='font-size: 1.8rem; font-weight: 700; color: #1A659E; margin-bottom: 0.5rem;'>{cuisine or 'N/A'}</div>
                <div style='color: #718096; font-weight: 600;'>Cuisine</div>
            </div>
            """, unsafe_allow_html=True)
        
        # Display nutrition labels if available
        if nutrition_labels and len(nutrition_labels) > 0:
            st.subheader("🏷️ Dietary Labels")
            
            # Create columns for labels
            label_cols = st.columns(min(4, len(nutrition_labels)))
            for i, label in enumerate(nutrition_labels[:4]):
                with label_cols[i]:
                    # Format label for display
                    display_label = label.replace('_', ' ').title()
                    if 'FREE' in label:
                        st.success(f"✅ {display_label}")
                    elif any(health_word in label.lower() for health_word in ['high', 'low', 'heart', 'diabetic']):
                        st.info(f"💚 {display_label}")
                    else:
                        st.warning(f"🍃 {display_label}")
            
            # Show remaining labels in a compact format
            if len(nutrition_labels) > 4:
                remaining_labels = nutrition_labels[4:]
                formatted_remaining = [label.replace('_', ' ').title() for label in remaining_labels]
                st.caption(f"**Additional labels:** {', '.join(formatted_remaining)}")
        
        # Ingredients
        st.markdown("### 🛒 Ingredients")
        st.markdown("""
        <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; box-shadow: 0 0 15px rgba(0, 245, 255, 0.2); margin-bottom: 1.5rem; border: 1px solid rgba(0, 245, 255, 0.3);'>
        """, unsafe_allow_html=True)
        if ingredients and len(ingredients) > 0:
            for ing in ingredients:
                if isinstance(ing, dict):
                    quantity = ing.get('quantity', '')
                    measure = ing.get('measure', '')
                    food = ing.get('food', ing.get('text', 'Unknown'))
                    
                    if quantity and measure and str(quantity) != 'None':
                        st.write(f"• **{quantity} {measure}** {food}")
                    else:
                        st.write(f"• {food}")
                else:
                    # Handle string ingredients
                    st.write(f"• {str(ing)}")
        else:
            st.write("No ingredients listed")
        
        # Preparation Instructions
        if prep_desc:
            st.subheader("👨‍🍳 Instructions")
            if len(prep_desc) > 500:
                st.write(prep_desc[:500] + "...")
                with st.expander("See full instructions"):
                    st.write(prep_desc)
            else:
                st.write(prep_desc)
        
        # Additional Information
        if other_info:
            st.subheader("💡 Chef's Tips & Additional Info")
            st.info(other_info)
        
        # Nutrition Information with better error handling
        if nutrients and len(nutrients) > 0:
            st.subheader("📊 Nutrition (per serving)")
            
            # Display key nutrients in columns
            key_nutrients = []
            for nutrient in nutrients:
                if isinstance(nutrient, dict):
                    name = str(nutrient.get('name', '')).lower()
                    label = str(nutrient.get('label', '')).lower()
                    # Look for energy, protein, carbs, fats using both name and label
                    if any(key in name for key in ['en-', 'energy', 'calorie']) or any(key in label for key in ['energy', 'calorie']):
                        key_nutrients.append(nutrient)
                    elif any(key in name for key in ['prot-', 'protein']) or any(key in label for key in ['protein']):
                        key_nutrients.append(nutrient)
                    elif any(key in name for key in ['carb-', 'carbohydrate']) or any(key in label for key in ['carb']):
                        key_nutrients.append(nutrient)
                    elif any(key in name for key in ['fat-', 'lipid']) or any(key in label for key in ['fat', 'lipid']):
                        key_nutrients.append(nutrient)
            
            if key_nutrients:
                nutr_cols = st.columns(min(4, len(key_nutrients)))
                for i, nutrient in enumerate(key_nutrients[:4]):
                    with nutr_cols[i]:
                        label = nutrient.get('label', nutrient.get('name', 'Unknown')).title()
                        # Clean up label for display
                        if '(' in label:
                            label = label.split('(')[0].strip()
                        quantity = nutrient.get('quantity', 0)
                        unit = nutrient.get('unit', '')
                        st.metric(label, f"{quantity} {unit}")
            
            # Show all nutrients in expander
            if len(nutrients) > 4:
                with st.expander(f"See all {len(nutrients)} nutrients"):
                    for nutrient in nutrients:
                        if isinstance(nutrient, dict):
                            name = nutrient.get('name', 'Unknown')
                            label = nutrient.get('label', nutrient.get('name', 'Unknown'))
                            quantity = nutrient.get('quantity', 0)
                            unit = nutrient.get('unit', '')
                            st.write(f"**{label}:** {quantity} {unit}")
                            if name.startswith('NW-'):
                                st.caption(f"Code: {name}")
        
        # Enhanced Allergen Information 
        if allergies and len(allergies) > 0:
            st.markdown("</div>", unsafe_allow_html=True)
        
        st.markdown("### ⚠️ Allergen Information")
        st.markdown("""
        <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; box-shadow: 0 0 15px rgba(0, 245, 255, 0.2); margin-bottom: 1.5rem; border: 1px solid rgba(0, 245, 255, 0.3);'>
        """, unsafe_allow_html=True)
        
        # Group allergens by type
        free_from = []
        contains = []
        
        for allergen in allergies:
            if str(allergen).endswith('_FREE'):
                display_name = str(allergen).replace('_FREE', '').replace('_', ' ').title()
                free_from.append(display_name)
            else:
                contains.append(str(allergen))
        
        if free_from:
            st.success(f"✅ **Free from:** {', '.join(free_from)}")
        
        if contains:
            st.warning(f"⚠️ **Contains:** {', '.join(contains)}")
        
        st.markdown("</div>", unsafe_allow_html=True)
        
        if not allergies:
            st.info("No specific allergen information available")
        
        # Enhanced Allergen Warnings Display
        if allergen_warnings and len(allergen_warnings) > 0:
            st.subheader("🚨 Allergen Warnings & Cross-Contamination")
            for warning in allergen_warnings:
                st.warning(f"⚠️ {warning}")
        
        # Display additional images if available with safe handling
        if additional_images and len(additional_images) > 0:
            # Filter out placeholder images
            real_images = [img for img in additional_images if not str(img).startswith('placeholder_')]
            if real_images:
                st.subheader("📸 Additional Images")
                img_cols = st.columns(min(3, len(real_images)))
                for i, img_url in enumerate(real_images[:3]):
                    with img_cols[i]:
                        safe_image_display(img_url, caption=f"Step {i+1}", fallback_text="📷")
    
    except Exception as e:
        st.error(f"Error displaying recipe: {str(e)}")
        st.error("Showing raw recipe data instead:")
        
        # Fallback display
        if isinstance(recipe_result.get('recipe'), str):
            st.text_area("Raw Recipe Data:", recipe_result.get('recipe', 'No recipe data')[:2000], height=400)
        else:
            st.json(recipe_result)

def extract_recipe_fields(recipe_json: Dict) -> tuple:
    """Extract all recipe fields from JSON structure.
    
    Safely extracts recipe fields handling missing or unexpected formats.
    Returns tuple of all fields for use in display_recipe().
    
    Args:
        recipe_json: Dictionary containing recipe data.
        
    Returns:
        Tuple containing (title, subtitle, title_image, additional_images,
        cuisine, servings, prep_time, cook_time, ingredients, prep_desc,
        other_info, nutrition_labels, nutrients, allergies, allergen_warnings).
    """
    try:
        # Handle the enhanced flat JSON structure
        title = recipe_json.get('title', 'Unknown Recipe')
        subtitle = recipe_json.get('subtitle', '')
        
        # Enhanced image fields
        title_image = recipe_json.get('titleImage', '')
        additional_images = recipe_json.get('additionalImages', [])
        other_info = recipe_json.get('otherInfo', '')
        nutrition_labels = recipe_json.get('nutritionLabels', [])
        allergen_warnings = recipe_json.get('allergenWarnings', [])
        
        # Handle cuisine - could be string or array
        cuisine = recipe_json.get('cuisine', 'Unknown')
        if isinstance(cuisine, list):
            cuisine = cuisine[0] if cuisine else 'Unknown'
        
        servings = recipe_json.get('servings', 'Unknown')
        prep_time = recipe_json.get('preparationTimeMin', 0)
        cook_time = recipe_json.get('cookingTimeMin', 0)
        ingredients = recipe_json.get('ingredients', [])
        prep_desc = recipe_json.get('preparationDesc', '')
        
        nutrients = recipe_json.get('nutrients', [])
        allergies = recipe_json.get('allergies', [])
        
        return title, subtitle, title_image, additional_images, cuisine, servings, prep_time, cook_time, ingredients, prep_desc, other_info, nutrition_labels, nutrients, allergies, allergen_warnings
    
    except Exception as e:
        st.error(f"Error extracting recipe fields: {e}")
        # Return safe defaults
        return "Unknown Recipe", "", "", [], "Unknown", "Unknown", 0, 0, [], "", "", [], [], [], []

def get_recipe_title_from_saved(recipe_data: Dict) -> str:
    """Extract recipe title from saved recipe data.
    
    Attempts to extract title from result text, falling back to generating
    a title from input ingredients if title is missing.
    
    Args:
        recipe_data: Saved recipe data dictionary.
        
    Returns:
        Recipe title string, or "Unknown Recipe" if extraction fails.
    """
    try:
        # Try to get title from the result text
        result_text = recipe_data.get('result', '')
        if isinstance(result_text, str):
            # Use the enhanced JSON extraction
            recipe_json = extract_json_from_text(result_text)
            if recipe_json:
                title = recipe_json.get('title', 'Unknown Recipe')
                
                # Clean up the title if it's still unknown
                if title and title != 'Unknown Recipe':
                    return title
        
        # Fallback: try to extract from inputs
        inputs = recipe_data.get('inputs', {})
        ingredients = inputs.get('ingredients', [])
        if ingredients:
            # Create a simple title from ingredients
            if len(ingredients) > 3:
                return f"{ingredients[0].title()} & {ingredients[1].title()} Recipe"
            else:
                return f"{' & '.join([ing.title() for ing in ingredients[:2]])} Recipe"
        
        return "Unknown Recipe"
    except Exception as e:
        print(f"Error extracting title: {e}")
        return "Unknown Recipe"

def extract_recommendations_from_message(message: str) -> List[str]:
    """Extract recommended ingredients from AI validation message.
    
    Uses multiple parsing strategies to extract ingredient recommendations
    from validation messages, including pattern matching, list extraction,
    and text cleaning.
    
    Args:
        message: Validation message text from AI agent.
        
    Returns:
        List of recommended ingredient names (max 8).
    """
    try:
        recommendations = []
        
        # Strategy 1: Look for the new "RECOMMENDED INGREDIENTS:" format
        recommended_pattern = r'RECOMMENDED INGREDIENTS:\s*([^\n.]+)'
        recommended_match = re.search(recommended_pattern, message, re.IGNORECASE)
        
        if recommended_match:
            ingredients_text = recommended_match.group(1)
            # Split by commas and clean each ingredient
            ingredients = [ing.strip() for ing in ingredients_text.split(',')]
            for ingredient in ingredients:
                cleaned = clean_ingredient_text(ingredient)
                if cleaned:
                    recommendations.append(cleaned)
            return recommendations[:8]  # Return early if we found the new format
        
        # Strategy 2: Look for ingredients after specific phrases
        trigger_phrases = [
            "alternative ingredient suggestions:",
            "suggested ingredients:",
            "try these instead:",
            "consider using:",
            "better alternatives:"
        ]
        
        for phrase in trigger_phrases:
            if phrase in message.lower():
                # Find text after the trigger phrase
                start_idx = message.lower().find(phrase) + len(phrase)
                remaining_text = message[start_idx:]
                
                # Extract ingredients from this section
                ingredients_from_section = extract_ingredients_from_text(remaining_text)
                recommendations.extend(ingredients_from_section)
                break
        
        # Strategy 3: Look for numbered lists with more flexible parsing
        numbered_pattern = r'\d+\.\s*["\']?([^"\'\n.]+?)(?:["\']|\.|\n|$)'
        numbered_matches = re.findall(numbered_pattern, message, re.IGNORECASE)
        
        for match in numbered_matches:
            cleaned_ingredient = clean_ingredient_text(match)
            if cleaned_ingredient:
                recommendations.append(cleaned_ingredient)
        
        # Strategy 4: Look for comma-separated ingredients in the message
        # Find patterns like "fresh basil leaves, balsamic glaze, grilled chicken breast"
        comma_pattern = r'([a-zA-Z\s-]+(?:leaves|glaze|breast|cheese|bread|drizzle|sauce|oil|powder)(?:\s*,\s*[a-zA-Z\s-]+(?:leaves|glaze|breast|cheese|bread|drizzle|sauce|oil|powder))*)'
        comma_matches = re.findall(comma_pattern, message, re.IGNORECASE)
        
        for match in comma_matches:
            # Split by commas and clean each ingredient
            ingredients = [ing.strip() for ing in match.split(',')]
            for ingredient in ingredients:
                cleaned = clean_ingredient_text(ingredient)
                if cleaned and len(cleaned.split()) <= 4:  # Reasonable ingredient length
                    recommendations.append(cleaned)
        
        # Strategy 5: Extract quoted ingredients
        quoted_pattern = r'["\']([^"\']{3,30})["\']'
        quoted_matches = re.findall(quoted_pattern, message)
        
        for match in quoted_matches:
            cleaned = clean_ingredient_text(match)
            if cleaned:
                recommendations.append(cleaned)
        
        # Clean up and deduplicate
        final_recommendations = []
        seen = set()
        
        for rec in recommendations:
            # Normalize for comparison
            normalized = rec.lower().strip()
            if (normalized not in seen and 
                len(normalized) > 2 and 
                not is_non_ingredient(normalized) and
                len(normalized.split()) <= 6):  # Reasonable word count
                
                final_recommendations.append(rec)
                seen.add(normalized)
        
        return final_recommendations[:8]  # Limit to 8 recommendations
        
    except Exception as e:
        print(f"Error extracting recommendations: {e}")
        return []

def extract_ingredients_from_text(text: str) -> List[str]:
    """Extract ingredient names from text block.
    
    Splits text by common separators (newlines, commas, semicolons, bullets)
    and cleans each potential ingredient.
    
    Args:
        text: Text block potentially containing ingredients.
        
    Returns:
        List of extracted ingredient names.
    """
    ingredients = []
    
    # Split by common separators
    separators = ['\n', ',', ';', '•', '-', '*']
    lines = [text]
    
    for sep in separators:
        new_lines = []
        for line in lines:
            new_lines.extend(line.split(sep))
        lines = new_lines
    
    for line in lines:
        cleaned = clean_ingredient_text(line)
        if cleaned:
            ingredients.append(cleaned)
    
    return ingredients

def clean_ingredient_text(text: str) -> str:
    """Clean and normalize ingredient text.
    
    Removes prefixes, quotes, parentheses content, quantity descriptions,
    and extra punctuation to extract clean ingredient name.
    
    Args:
        text: Raw ingredient text to clean.
        
    Returns:
        Cleaned ingredient name, or empty string if invalid.
    """
    if not text or not isinstance(text, str):
        return ""
    
    # Remove common prefixes
    prefixes_to_remove = [
        "replace", "add", "use", "try", "consider", "substitute",
        "instead of", "swap", "change to", "alternative:",
        "suggestion:", "recommendation:"
    ]
    
    cleaned = text.strip()
    
    for prefix in prefixes_to_remove:
        if cleaned.lower().startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()
            break
    
    # Remove quotes and extra punctuation
    cleaned = cleaned.strip(' \'".,()[]{}:')
    
    # Remove descriptions in parentheses
    if '(' in cleaned:
        cleaned = cleaned.split('(')[0].strip()
    
    # Remove "with" descriptions
    if ' with ' in cleaned:
        cleaned = cleaned.split(' with ')[0].strip()
    
    # Remove quantity descriptions at the start
    quantity_patterns = [
        r'^\d+\s*(cups?|tbsp|tsp|oz|lbs?|grams?|kg)\s+',
        r'^a\s+few\s+',
        r'^some\s+',
        r'^fresh\s+',
        r'^\d+\s+'
    ]
    
    for pattern in quantity_patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
    
    # Final cleanup
    cleaned = cleaned.strip(' \'".,()-')
    
    return cleaned if len(cleaned) > 2 else ""

def is_non_ingredient(text: str) -> bool:
    """Check if text is likely not a real ingredient name.
    
    Filters out common words, descriptions, and non-ingredient phrases
    that may be extracted during parsing.
    
    Args:
        text: Text to validate.
        
    Returns:
        True if text is likely not an ingredient, False otherwise.
    """
    non_ingredients = [
        'and', 'or', 'the', 'a', 'an', 'with', 'to', 'for', 'in', 'on',
        'quality', 'compatibility', 'redundancy', 'enhancement', 'lack',
        'instead', 'alternative', 'suggestion', 'recommendation',
        'description', 'thinly sliced', 'preparation', 'cooking'
    ]
    
    text_lower = text.lower()
    
    # Check if it's just non-ingredient words
    if any(text_lower == non_ing for non_ing in non_ingredients):
        return True
    
    # Check if it contains mostly non-ingredient words
    words = text_lower.split()
    non_ingredient_count = sum(1 for word in words if word in non_ingredients)
    
    if len(words) > 0 and non_ingredient_count / len(words) > 0.5:
        return True
    
    return False

def reset_session() -> None:
    """Reset Streamlit session state to initial values.
    
    Clears all workflow state variables to allow starting a new recipe
    generation session from the beginning.
    """
    st.session_state.step = 1
    st.session_state.selected_cuisine = None
    st.session_state.validation_mode = None
    st.session_state.ingredients = []
    st.session_state.generated_recipe = None
    st.session_state.validation_result = None

# ============================================================================
# SESSION STATE INITIALIZATION
# ============================================================================
# Streamlit uses session_state to maintain data across page reruns.
# We initialize all the state variables we need to track user progress
# through the 4-step recipe generation workflow.
# ============================================================================
if 'step' not in st.session_state:
    st.session_state.step = 1  # Current step in workflow (1-4)
if 'selected_cuisine' not in st.session_state:
    st.session_state.selected_cuisine = None  # User's selected cuisine (for STRICT mode)
if 'validation_mode' not in st.session_state:
    st.session_state.validation_mode = None  # Validation mode: 'strict', 'flexible', or 'fusion'
if 'ingredients' not in st.session_state:
    st.session_state.ingredients = []  # List of ingredients user has selected
if 'generated_recipe' not in st.session_state:
    st.session_state.generated_recipe = None  # The final generated recipe result
if 'validation_result' not in st.session_state:
    st.session_state.validation_result = None  # Result from AI validation step

# ============================================================================
# SIDEBAR NAVIGATION
# ============================================================================
# The sidebar provides navigation between different pages:
# - Generate Recipe: Main recipe creation workflow
# - Saved Recipes: View previously generated recipes
# - CSV Status: Check data loading status
# - About: Information about the application
# ============================================================================
st.sidebar.markdown("""
<div style='text-align: center; padding: 1.5rem 0;'>
    <h1 style='color: white; margin: 0; font-size: 2rem; font-weight: 600; letter-spacing: -0.5px;'>🍳 NutriWell</h1>
    <p style='color: rgba(255,255,255,0.9); margin: 0.5rem 0 0 0; font-size: 0.9rem; font-weight: 400;'>AI Recipe Generator</p>
</div>
""", unsafe_allow_html=True)

# API Status Check (only show if missing)
if not os.getenv("OPENAI_API_KEY"):
    st.sidebar.markdown("""
    <div style='background: rgba(230,57,70,0.2); border-left: 3px solid #E63946; border-radius: 6px; padding: 0.75rem; margin: 1rem 0;'>
        <p style='color: white; margin: 0; font-size: 0.85rem;'>⚠️ API key required</p>
    </div>
    """, unsafe_allow_html=True)

page = st.sidebar.selectbox(
    "Navigate",
    ["🎯 Generate Recipe", "📚 Saved Recipes", "📊 CSV Status", "ℹ️ About"]
)

# ============================================================================
# MAIN PAGE ROUTING
# ============================================================================
# Based on the selected page in the sidebar, we route to different sections.
# The main page is "Generate Recipe" which contains the 4-step workflow.
# ============================================================================

if page == "🎯 Generate Recipe":
    # ========================================================================
    # STEP 1: SETUP - CHOOSE YOUR APPROACH
    # ========================================================================
    # In this step, the user:
    # 1. Selects validation mode (STRICT, FLEXIBLE, or FUSION)
    # 2. If STRICT mode, selects a cuisine type
    # 3. Selects meal type and servings
    # ========================================================================
    # Enhanced Header
    st.markdown("""
    <div style='text-align: center; padding: 3rem 2rem; background: linear-gradient(135deg, #E63946 0%, #F77F00 100%); border-radius: 20px; margin-bottom: 2.5rem; box-shadow: 0 8px 16px rgba(230,57,70,0.2);'>
        <h1 style='margin: 0; color: white; font-size: 3rem; font-weight: 700; text-shadow: 2px 2px 4px rgba(0,0,0,0.2);'>🍳 NutriWell Kitchen</h1>
        <p style='font-size: 1.3rem; color: rgba(255,255,255,0.95); margin: 1rem 0 0 0; font-weight: 500;'>Create Amazing Recipes from Ingredients or Recipe Names</p>
        <p style='font-size: 1rem; color: rgba(255,255,255,0.85); margin: 0.5rem 0 0 0;'>Enter ingredients you have, or describe a recipe you want - our AI chef will create it!</p>
    </div>
    """, unsafe_allow_html=True)
    
    # Enhanced Progress indicator
    progress_col1, progress_col2, progress_col3, progress_col4 = st.columns(4)
    
    step1_class = "completed" if st.session_state.step > 1 else ("active" if st.session_state.step == 1 else "")
    step2_class = "completed" if st.session_state.step > 2 else ("active" if st.session_state.step == 2 else "")
    step3_class = "completed" if st.session_state.step > 3 else ("active" if st.session_state.step == 3 else "")
    step4_class = "completed" if st.session_state.step > 4 else ("active" if st.session_state.step == 4 else "")
    
    with progress_col1:
        st.markdown(f"""
        <div class='progress-step {step1_class}' style='text-align: center; padding: 1rem; border-radius: 10px; margin-bottom: 1rem;'>
            <div style='font-size: 1.5rem; margin-bottom: 0.5rem;'>{"✅" if st.session_state.step > 1 else "👈" if st.session_state.step == 1 else "⏳"}</div>
            <div style='font-weight: 600; color: #2D3748;'>1. Setup</div>
        </div>
        """, unsafe_allow_html=True)
    with progress_col2:
        st.markdown(f"""
        <div class='progress-step {step2_class}' style='text-align: center; padding: 1rem; border-radius: 10px; margin-bottom: 1rem;'>
            <div style='font-size: 1.5rem; margin-bottom: 0.5rem;'>{"✅" if st.session_state.step > 2 else "⏳" if st.session_state.step == 2 else "⏳"}</div>
            <div style='font-weight: 600; color: #B8E6FF; text-shadow: 0 0 5px #00F5FF;'>2. Ingredients</div>
        </div>
        """, unsafe_allow_html=True)
    with progress_col3:
        st.markdown(f"""
        <div class='progress-step {step3_class}' style='text-align: center; padding: 1rem; border-radius: 10px; margin-bottom: 1rem;'>
            <div style='font-size: 1.5rem; margin-bottom: 0.5rem;'>{"✅" if st.session_state.step > 3 else "⏳" if st.session_state.step == 3 else "⏳"}</div>
            <div style='font-weight: 600; color: #B8E6FF; text-shadow: 0 0 5px #00F5FF;'>3. AI Validate</div>
        </div>
        """, unsafe_allow_html=True)
    with progress_col4:
        st.markdown(f"""
        <div class='progress-step {step4_class}' style='text-align: center; padding: 1rem; border-radius: 10px; margin-bottom: 1rem;'>
            <div style='font-size: 1.5rem; margin-bottom: 0.5rem;'>{"✅" if st.session_state.step > 4 else "⏳" if st.session_state.step == 4 else "⏳"}</div>
            <div style='font-weight: 600; color: #B8E6FF; text-shadow: 0 0 5px #00F5FF;'>4. Recipe</div>
        </div>
        """, unsafe_allow_html=True)
    
    st.markdown("<hr>", unsafe_allow_html=True)
    
    # ========================================================================
    # STEP 1 IMPLEMENTATION: Cuisine & Validation Mode Selection
    # ========================================================================
    if st.session_state.step == 1:
        st.markdown("""
        <div style='background: #1A1F3A; border-radius: 12px; padding: 2rem; box-shadow: 0 0 20px rgba(0, 245, 255, 0.4), 0 0 40px rgba(157, 78, 221, 0.2); margin-bottom: 2rem; border: 1px solid rgba(0, 245, 255, 0.5);'>
            <h2 style='color: #B8E6FF; margin-bottom: 1rem; text-shadow: 0 0 10px #00F5FF, 0 0 20px #00F5FF, 0 0 30px #00F5FF, 0 0 40px #00F5FF, 0 0 50px #00F5FF;'>🌍 Step 1: Setup - Choose Your Approach</h2>
        </div>
        """, unsafe_allow_html=True)
        
        # Validation Mode Selection
        st.markdown("### 🎯 Choose Validation Mode")
        
        validation_mode_labels = {
            "strict": "🔒 STRICT - Traditional cuisine authenticity",
            "flexible": "🔄 FLEXIBLE - AI picks best cuisine for you",
            "fusion": "🌍 FUSION - Creative cross-cuisine combinations"
        }
        validation_mode = st.radio(
            "How should the AI chef work with your ingredients?",
            options=["strict", "flexible", "fusion"],
            format_func=lambda x: validation_mode_labels[x],
            index=0
        )
        
        # Mode explanations
        mode_explanations = {
            "strict": {
                "emoji": "🔒",
                "title": "STRICT Mode",
                "description": "Validate ingredients specifically FOR your selected cuisine. Rejects anything that doesn't traditionally belong.",
                "example": "Italian + [pasta, tomatoes, basil] = ✅ VALID\nItalian + [kimchi, soy sauce] = ❌ INVALID",
                "color": "blue"
            },
            "flexible": {
                "emoji": "🔄",
                "title": "FLEXIBLE Mode",
                "description": "Focus ONLY on ingredient safety and compatibility. AI automatically picks the BEST cuisine for your ingredients.",
                "example": "[kimchi, beef, rice] → AI chooses KOREAN cuisine\n[pasta, tomatoes, basil] → AI chooses ITALIAN cuisine",
                "color": "green"
            },
            "fusion": {
                "emoji": "🌍",
                "title": "FUSION Mode", 
                "description": "Create innovative cross-cuisine combinations. AI validates creative fusion concepts that blend cultures harmoniously.",
                "example": "[tortillas, kimchi, bulgogi] = ✅ Korean-Mexican Fusion\n[pasta, curry, coconut] = ✅ Italian-Thai Fusion",
                "color": "orange"
            }
        }
        
        explanation = mode_explanations[validation_mode]
        
        if explanation["color"] == "blue":
            st.info(f"**{explanation['emoji']} {explanation['title']}**\n\n{explanation['description']}\n\n**Example:**\n{explanation['example']}")
        elif explanation["color"] == "green":
            st.success(f"**{explanation['emoji']} {explanation['title']}**\n\n{explanation['description']}\n\n**Example:**\n{explanation['example']}")
        else:
            st.warning(f"**{explanation['emoji']} {explanation['title']}**\n\n{explanation['description']}\n\n**Example:**\n{explanation['example']}")
        
        st.divider()
        
        # Cuisine Selection - ONLY for STRICT mode
        if validation_mode == "strict":
            st.subheader("🌍 Choose Your Cuisine")
            
            col1, col2 = st.columns([2, 1])
            
            with col1:
                # Create cuisine options
                cuisine_options = [cuisine.value for cuisine in CuisineType]
                selected_cuisine = st.selectbox(
                    "Choose your cuisine type:",
                    cuisine_options,
                    index=0
                )
                
                # Show suggested ingredients for selected cuisine
                if selected_cuisine:
                    try:
                        suggested = get_cuisine_suggestions(CuisineType(selected_cuisine))
                        st.info(f"**Traditional {selected_cuisine} ingredients:** {', '.join(suggested[:6])}")
                    except Exception as e:
                        st.warning(f"Could not load suggestions for {selected_cuisine}")
            
            with col2:
                # Safe emoji display instead of broken image
                st.markdown(f"<div style='text-align: center; font-size: 4em; padding: 20px;'>🌍</div>", unsafe_allow_html=True)
                st.caption(f"{selected_cuisine} Cuisine")
        
        elif validation_mode == "flexible":
            # No cuisine selection for FLEXIBLE mode
            st.subheader("🔄 AI Will Choose The Perfect Cuisine")
            st.success("🤖 **The AI chef will analyze your ingredients and automatically select the best cuisine that fits them perfectly!**")
            st.info("💡 Just focus on choosing ingredients you like - the AI handles the rest!")
            selected_cuisine = "AUTO_DETECT"  # Placeholder value
            
        else:  # fusion mode
            # No cuisine selection for FUSION mode
            st.subheader("🌍 Creative Fusion Cooking")
            st.warning("🎨 **The AI chef will create innovative fusion combinations that blend different culinary traditions!**")
            st.info("💡 Mix ingredients from any culture - the AI will make them work together harmoniously!")
            selected_cuisine = "FUSION_CREATIVE"  # Placeholder value
        
        st.markdown("<br>", unsafe_allow_html=True)
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            if st.button("🎯 Continue to Ingredients", type="primary", use_container_width=True):
                st.session_state.selected_cuisine = selected_cuisine
                st.session_state.validation_mode = validation_mode
                st.session_state.step = 2
                st.rerun()
    
    # ========================================================================
    # STEP 2: INGREDIENT SELECTION
    # ========================================================================
    # In this step, the user can:
    # 1. Select from suggested ingredients (based on cuisine/mode)
    # 2. Enter custom ingredients in a text area
    # 3. Enter a recipe name and let AI extract ingredients
    # ========================================================================
    elif st.session_state.step == 2:
        st.markdown("""
        <div style='background: #1A1F3A; border-radius: 8px; padding: 1.5rem; box-shadow: 0 0 15px rgba(0, 245, 255, 0.2); margin-bottom: 1.5rem; border-left: 4px solid #00F5FF; border: 1px solid rgba(0, 245, 255, 0.3);'>
            <h2 style='color: #00F5FF; margin: 0 0 0.5rem 0; font-size: 1.5rem; font-weight: 600; text-shadow: 0 0 10px #00F5FF;'>🥕 Step 2: Ingredients or Recipe Name</h2>
            <p style='color: #B0B0B0; margin: 0; font-size: 0.95rem;'>Enter ingredients you have, or describe a recipe you want to create!</p>
        </div>
        """, unsafe_allow_html=True)
        
        # Show current settings with mode-specific display in cards
        if st.session_state.validation_mode == "strict":
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"""
                <div style='background: linear-gradient(135deg, rgba(26,101,158,0.1) 0%, rgba(26,101,158,0.05) 100%); border-left: 4px solid #1A659E; border-radius: 8px; padding: 1rem; margin-bottom: 1rem;'>
                    <strong>Selected Cuisine:</strong> {st.session_state.selected_cuisine}
                </div>
                """, unsafe_allow_html=True)
            with col2:
                st.markdown(f"""
                <div style='background: linear-gradient(135deg, rgba(255,107,53,0.1) 0%, rgba(255,107,53,0.05) 100%); border-left: 4px solid #FF6B35; border-radius: 8px; padding: 1rem; margin-bottom: 1rem;'>
                    <strong>Validation Mode:</strong> 🔒 STRICT
                </div>
                """, unsafe_allow_html=True)
        elif st.session_state.validation_mode == "flexible":
            st.markdown(f"""
            <div style='background: linear-gradient(135deg, rgba(6,167,125,0.1) 0%, rgba(6,167,125,0.05) 100%); border-left: 4px solid #06A77D; border-radius: 8px; padding: 1rem; margin-bottom: 1rem;'>
                <strong>Validation Mode:</strong> 🔄 FLEXIBLE - AI will choose the perfect cuisine!
            </div>
            """, unsafe_allow_html=True)
        else:  # fusion
            st.markdown(f"""
            <div style='background: linear-gradient(135deg, rgba(255,182,39,0.1) 0%, rgba(255,182,39,0.05) 100%); border-left: 4px solid #FFB627; border-radius: 8px; padding: 1rem; margin-bottom: 1rem;'>
                <strong>Validation Mode:</strong> 🌍 FUSION - Creative fusion cooking!
            </div>
            """, unsafe_allow_html=True)
        
        # Mode-specific guidance
        if st.session_state.validation_mode == "strict":
            st.info(f"🔒 Choose ingredients that traditionally belong in {st.session_state.selected_cuisine} cuisine")
        elif st.session_state.validation_mode == "flexible":
            st.success("🔄 Choose ANY ingredients from any cuisine! AI will find the perfect match")
        else:  # fusion
            st.warning("🌍 Mix ingredients from different cultures for creative fusion combinations!")
        
        # Show pre-filled ingredients if they exist from recommendations
        if hasattr(st.session_state, 'ingredients') and st.session_state.ingredients:
            st.success(f"🤖 **AI Recommended Ingredients Pre-loaded:** {', '.join(st.session_state.ingredients)}")
            st.info("💡 Check the **Custom** tab below to see and modify your ingredients!")
        
        # Determine which tab to show based on recommendations
        if hasattr(st.session_state, 'show_custom_tab') and st.session_state.show_custom_tab:
            # Reset the flag and show custom tab first
            st.session_state.show_custom_tab = False
            tab_names = ["✏️ Custom", "🎯 Ingredients", "📝 Recipe Name"]
        else:
            tab_names = ["🎯 Ingredients", "✏️ Custom", "📝 Recipe Name"]
        
        tabs = st.tabs(tab_names)
        
        # Map tab content based on order
        if tab_names[0] == "✏️ Custom":
            tab_custom, tab_ingredients, tab_recipe = tabs
        else:
            tab_ingredients, tab_custom, tab_recipe = tabs
        
        # Initialize selected_ingredients from session state if available
        if hasattr(st.session_state, 'ingredients') and st.session_state.ingredients:
            selected_ingredients = st.session_state.ingredients.copy()
        else:
            selected_ingredients = []
        
        with tab_ingredients:
            if st.session_state.validation_mode == "strict":
                st.subheader("Traditional Ingredients")
                try:
                    suggested = get_cuisine_suggestions(CuisineType(st.session_state.selected_cuisine))
                    
                    # Create checkboxes for suggested ingredients
                    cols = st.columns(3)
                    for i, ingredient in enumerate(suggested):
                        with cols[i % 3]:
                            # Check if ingredient is already in session state
                            is_checked = ingredient in selected_ingredients
                            if st.checkbox(ingredient.title(), key=f"suggest_{ingredient}", value=is_checked):
                                if ingredient not in selected_ingredients:
                                    selected_ingredients.append(ingredient)
                            elif ingredient in selected_ingredients:
                                selected_ingredients.remove(ingredient)
                                
                except Exception as e:
                    st.error(f"Error loading suggestions: {e}")
                    
            elif st.session_state.validation_mode == "flexible":
                st.subheader("Popular Ingredients (Any Cuisine)")
                # Mix of popular ingredients from all cuisines
                all_cuisines_ingredients = [
                    "chicken", "beef", "pork", "fish", "shrimp", "eggs",
                    "rice", "pasta", "noodles", "bread", "potatoes",
                    "onions", "garlic", "tomatoes", "peppers", "mushrooms",
                    "soy sauce", "olive oil", "butter", "coconut milk",
                    "lemon", "lime", "ginger", "cilantro", "basil"
                ]
                
                cols = st.columns(4)
                for i, ingredient in enumerate(all_cuisines_ingredients):
                    with cols[i % 4]:
                        # Check if ingredient is already in session state
                        is_checked = ingredient in selected_ingredients
                        if st.checkbox(ingredient.title(), key=f"flexible_{ingredient}", value=is_checked):
                            if ingredient not in selected_ingredients:
                                selected_ingredients.append(ingredient)
                        elif ingredient in selected_ingredients:
                            selected_ingredients.remove(ingredient)
                            
            else:  # fusion mode
                st.subheader("Fusion-Friendly Ingredients")
                # Ingredients that work well in fusion cooking
                fusion_ingredients = [
                    "kimchi", "soy sauce", "miso", "curry powder", "coconut milk",
                    "sriracha", "gochujang", "tahini", "harissa", "mirin",
                    "fish sauce", "lemongrass", "cilantro", "lime", "ginger",
                    "sesame oil", "rice vinegar", "ponzu", "wasabi", "nori",
                    "chorizo", "chipotle", "jalapeños", "avocado", "quinoa"
                ]
                
                cols = st.columns(4)
                for i, ingredient in enumerate(fusion_ingredients):
                    with cols[i % 4]:
                        # Check if ingredient is already in session state
                        is_checked = ingredient in selected_ingredients
                        if st.checkbox(f"🌍 {ingredient.title()}", key=f"fusion_{ingredient}", value=is_checked):
                            if ingredient not in selected_ingredients:
                                selected_ingredients.append(ingredient)
                        elif ingredient in selected_ingredients:
                            selected_ingredients.remove(ingredient)
        
        with tab_custom:
            st.subheader("Add Your Own Ingredients")
            
            # Mode-specific placeholder text
            if st.session_state.validation_mode == "strict":
                placeholder_text = f"Enter {st.session_state.selected_cuisine.lower()} ingredients:\nchicken breast\ntomatoes\ngarlic\nonions"
            elif st.session_state.validation_mode == "flexible":
                placeholder_text = "Enter ANY ingredients from any cuisine:\nkimchi, pasta, curry\nchocolate, fish, soy sauce\navocado, miso, noodles"
            else:  # fusion
                placeholder_text = "Mix ingredients from different cultures:\npasta + kimchi + gochujang\ntacos + tikka masala + cilantro\nsushi rice + salsa + jalapeños"
            
            # Pre-fill with session state ingredients if available
            default_text = ""
            if hasattr(st.session_state, 'ingredients') and st.session_state.ingredients:
                default_text = ", ".join(st.session_state.ingredients)
            
            st.markdown("""
            <style>
            .ingredient-input-label {
                color: #2C3E50 !important;
                font-weight: 600 !important;
                font-size: 1rem !important;
                margin-bottom: 0.5rem !important;
            }
            </style>
            """, unsafe_allow_html=True)
            custom_ingredients = st.text_area(
                "Enter ingredients or recipe name:",
                placeholder="e.g., 'chicken, tomatoes, onions' OR 'Chicken Tikka Masala'",
                height=120,
                help="Enter ingredients (comma-separated) OR a recipe name you want to create",
                value=default_text,
                label_visibility="visible"
            )
            if custom_ingredients:
                # Parse custom ingredients and replace selected_ingredients
                custom_list = [ing.strip() for ing in custom_ingredients.replace(',', '\n').split('\n') if ing.strip()]
                selected_ingredients = custom_list
        
        with tab_recipe:
            st.subheader("Generate from Recipe Name")
            
            if st.session_state.validation_mode == "strict":
                placeholder = f"e.g., Classic {st.session_state.selected_cuisine.title()} Pasta, Traditional Curry"
            elif st.session_state.validation_mode == "flexible":
                placeholder = "e.g., Creamy Chicken Dish, Spicy Noodle Bowl, Comfort Food"
            else:  # fusion
                placeholder = "e.g., Korean-Italian Pasta, Tikka Masala Pizza, Thai-Mexican Tacos"
            
            # Check if we have a recipe name in session state
            default_recipe_name = ""
            if (hasattr(st.session_state, 'ingredients') and st.session_state.ingredients and 
                len(st.session_state.ingredients) == 1 and st.session_state.ingredients[0].startswith("Recipe:")):
                default_recipe_name = st.session_state.ingredients[0].replace("Recipe:", "").strip()
                
            recipe_name = st.text_input(
                "Enter a recipe name:",
                placeholder=placeholder,
                value=default_recipe_name
            )
            if recipe_name:
                selected_ingredients = [f"Recipe: {recipe_name}"]
        
        # Show selected ingredients with mode-specific messaging
        if selected_ingredients:
            st.success(f"**Selected Ingredients:** {', '.join(selected_ingredients)}")
            
            if st.session_state.validation_mode == "strict":
                st.info(f"🔒 AI will validate these for authentic {st.session_state.selected_cuisine} cuisine")
            elif st.session_state.validation_mode == "flexible":
                st.info("🔄 AI will find the perfect cuisine that matches these ingredients")
            else:  # fusion
                st.info("🌍 AI will create an innovative fusion concept with these ingredients")
        
        # Additional settings
        col1, col2 = st.columns(2)
        with col1:
            # Make meal type optional with AUTO_DETECT option
            meal_type_options = ["AUTO_DETECT"] + [meal.value for meal in MealType]
            meal_type = st.selectbox(
                "Meal Type (Optional - AI can decide):", 
                meal_type_options,
                help="Choose AUTO_DETECT to let AI determine the best meal type for your recipe"
            )
        with col2:
            servings = st.number_input("Servings:", min_value=1, max_value=12, value=4)
        
        # Navigation buttons with enhanced styling
        st.markdown("<br>", unsafe_allow_html=True)
        button_col1, button_col2 = st.columns(2)
        with button_col1:
            if st.button("⬅️ Back to Setup", use_container_width=True):
                st.session_state.step = 1
                st.rerun()
        
        with button_col2:
            if st.button("🤖 Let AI Validate", type="primary", disabled=not selected_ingredients, use_container_width=True):
                st.session_state.ingredients = selected_ingredients
                st.session_state.meal_type = meal_type
                st.session_state.servings = servings
                st.session_state.step = 3
                st.rerun()
    
    # ========================================================================
    # STEP 3: AI CHEF VALIDATION
    # ========================================================================
    # In this step:
    # 1. AI agent validates the ingredient combination
    # 2. Validation mode determines how strict the validation is
    # 3. User sees approval/rejection with suggestions if rejected
    # 4. If approved, user can proceed to recipe generation
    # ========================================================================
    elif st.session_state.step == 3:
        st.markdown("""
        <div style='background: #1A1F3A; border-radius: 12px; padding: 2rem; box-shadow: 0 0 20px rgba(0, 245, 255, 0.4), 0 0 40px rgba(157, 78, 221, 0.2); margin-bottom: 2rem; border: 1px solid rgba(0, 245, 255, 0.5);'>
            <h2 style='color: #B8E6FF; margin-bottom: 1rem; text-shadow: 0 0 10px #00F5FF, 0 0 20px #00F5FF, 0 0 30px #00F5FF, 0 0 40px #00F5FF, 0 0 50px #00F5FF;'>🤖 Step 3: AI Chef Validation</h2>
        </div>
        """, unsafe_allow_html=True)
        
        # Show validation mode prominently in a card
        mode_icons = {"strict": "🔒", "flexible": "🔄", "fusion": "🌍"}
        mode_colors = {"strict": "#FF6B35", "flexible": "#06A77D", "fusion": "#FFB627"}
        mode_icon = mode_icons.get(st.session_state.validation_mode, "🤖")
        mode_color = mode_colors.get(st.session_state.validation_mode, "#1A659E")
        
        st.markdown(f"""
        <div style='background: linear-gradient(135deg, rgba({int(mode_color[1:3], 16)},{int(mode_color[3:5], 16)},{int(mode_color[5:7], 16)},0.1) 0%, rgba({int(mode_color[1:3], 16)},{int(mode_color[3:5], 16)},{int(mode_color[5:7], 16)},0.05) 100%); border-left: 4px solid {mode_color}; border-radius: 8px; padding: 1.5rem; margin-bottom: 2rem;'>
            <h3 style='margin: 0; color: {mode_color};'>{mode_icon} {st.session_state.validation_mode.upper()} Mode Validation</h3>
        </div>
        """, unsafe_allow_html=True)
        
        # Show what we're validating with mode-specific display
        st.write(f"**Ingredients:** {', '.join(st.session_state.ingredients)}")
        
        if st.session_state.validation_mode == "strict":
            st.write(f"**Target Cuisine:** {st.session_state.selected_cuisine}")
        elif st.session_state.validation_mode == "flexible":
            st.write(f"**AI Task:** Find the perfect cuisine for these ingredients")
        else:  # fusion
            st.write(f"**AI Task:** Create innovative fusion concept")
        
        if st.session_state.validation_result is None:
            # Mode-specific spinner messages
            if st.session_state.validation_mode == "strict":
                base_msg = f"🤖 AI Chef validating ingredients for {st.session_state.selected_cuisine} cuisine..."
            elif st.session_state.validation_mode == "flexible":
                base_msg = "🤖 AI Chef finding the perfect cuisine for your ingredients..."
            else:  # fusion
                base_msg = "🤖 AI Chef creating innovative fusion concept..."
            
            # Create placeholder for dynamic messages
            message_placeholder = st.empty()
            
            # Enhanced progress messages
            progress_messages = [
                f"{base_msg}",
                "👨‍🍳 Still analyzing flavor combinations...",
                "🔥 The AI is really thinking hard about this one...", 
                "✨ Adding some extra culinary wisdom...",
                "🧠 Complex ingredient analysis in progress...",
                "⏰ Good validation takes time - almost there!",
                "🎨 Crafting the perfect culinary assessment..."
            ]
            
            try:
                import time
                
                # For flexible and fusion modes, we need to pass a cuisine for the backend
                # but it will be ignored by the AI agent based on the validation mode
                backend_cuisine = st.session_state.selected_cuisine if st.session_state.validation_mode == "strict" else "ITALIAN"
                
                # Show initial message
                message_placeholder.info(f"💭 {progress_messages[0]}")
                
                with st.spinner(progress_messages[0]):
                    # CrewAI validation with mode parameter
                    validation_result = validate_ingredients(
                        st.session_state.ingredients, 
                        backend_cuisine,
                        validation_mode=st.session_state.validation_mode
                    )
                    st.session_state.validation_result = validation_result
                    
                # Clear progress messages on completion
                message_placeholder.empty()
                    
            except Exception as e:
                # Clear progress messages on error
                message_placeholder.empty()
                
                st.error(f"AI validation error: {str(e)}")
                validation_result = {
                    "is_valid": False,
                    "validation_message": f"AI system error: {str(e)}",
                    "validation_mode": st.session_state.validation_mode
                }
                st.session_state.validation_result = validation_result
        
        validation_result = st.session_state.validation_result
        
        if validation_result.get('is_valid'):
            st.success("✅ **AI Chef Approves!**")
            
            # Show validation message
            message = validation_result.get('validation_message', 'AI chef thinks this will work!')
            if message.startswith('VALID:'):
                message = message[6:].strip()  # Remove 'VALID:' prefix
            st.info(f"🤖 **AI Chef says:** {message}")
            
            # Show mode-specific information
            if st.session_state.validation_mode == "flexible" and validation_result.get('suggested_cuisine'):
                st.success(f"🔄 **Perfect Cuisine Match:** {validation_result['suggested_cuisine']}")
                st.caption("The AI found the ideal cuisine for your ingredients!")
            elif st.session_state.validation_mode == "fusion" and validation_result.get('fusion_type'):
                st.warning(f"🌍 **Fusion Concept:** {validation_result['fusion_type']}")
                st.caption("Creative fusion combination approved!")
            elif st.session_state.validation_mode == "strict":
                st.success(f"🔒 **Authentic {st.session_state.selected_cuisine} Recipe Approved!**")
                st.caption("Your ingredients honor traditional cuisine standards!")
            
            # Buttons
            col1, col2 = st.columns(2)
            with col1:
                if st.button("⬅️ Try Different Ingredients", key="try_different_valid"):
                    st.session_state.validation_result = None
                    st.session_state.step = 2
                    st.rerun()
            with col2:
                if st.button("🍳 Generate Recipe", type="primary", key="generate_recipe_btn"):
                    st.session_state.step = 4
                    st.rerun()
        else:
            st.error("❌ **AI Chef Says No**")
            
            # Show validation message
            message = validation_result.get('validation_message', 'AI chef thinks this needs work')
            if message.startswith('INVALID:'):
                message = message[8:].strip()  # Remove 'INVALID:' prefix
            st.warning(f"🤖 **AI Chef feedback:** {message}")
            
            # Extract and display recommended ingredients in a user-friendly way
            recommended_ingredients = extract_recommendations_from_message(message)
            
            if recommended_ingredients:
                st.markdown("### 🛒 **AI Recommended Ingredients:**")
                
                # Display as comma-separated list for easy copying
                ingredients_list = ", ".join(recommended_ingredients)
                
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.code(ingredients_list, language="text")
                with col2:
                    if st.button("🔄 Use These Ingredients", key="use_recommended"):
                        # Set the recommended ingredients and go back to step 2
                        st.session_state.ingredients = recommended_ingredients
                        st.session_state.validation_result = None
                        st.session_state.step = 2
                        st.session_state.show_custom_tab = True  # Flag to show custom tab
                        # Clear any checkbox states to force refresh
                        for key in list(st.session_state.keys()):
                            if key.startswith(('suggest_', 'flexible_', 'fusion_')):
                                del st.session_state[key]
                        st.success("✅ Recommended ingredients loaded!")
                        st.rerun()
                
                # Also show as clickable pills for individual selection
                st.markdown("**Or select individual ingredients:**")
                selected_from_recommendations = []
                
                cols = st.columns(min(4, len(recommended_ingredients)))
                for i, ingredient in enumerate(recommended_ingredients):
                    with cols[i % len(cols)]:
                        if st.checkbox(f"✨ {ingredient.title()}", key=f"rec_{ingredient}_{i}"):
                            selected_from_recommendations.append(ingredient)
                
                if selected_from_recommendations:
                    if st.button("🎯 Use Selected Ingredients", key="use_selected_rec"):
                        st.session_state.ingredients = selected_from_recommendations
                        st.session_state.validation_result = None
                        st.session_state.step = 2
                        st.session_state.show_custom_tab = True  # Flag to show custom tab
                        # Clear any checkbox states to force refresh
                        for key in list(st.session_state.keys()):
                            if key.startswith(('suggest_', 'flexible_', 'fusion_')):
                                del st.session_state[key]
                        st.success(f"✅ Selected {len(selected_from_recommendations)} ingredients!")
                        st.rerun()
            
            # Mode-specific helpful notes
            st.markdown("### 💡 What to do:")
            if st.session_state.validation_mode == "strict":
                st.markdown(f"""
                **STRICT Mode:** The AI chef maintains {st.session_state.selected_cuisine} authenticity.
                - Try ingredients traditional to {st.session_state.selected_cuisine} cuisine
                - Or switch to FLEXIBLE mode to let AI pick the best cuisine
                """)
            elif st.session_state.validation_mode == "flexible":
                st.markdown("""
                **FLEXIBLE Mode:** The AI chef couldn't find ANY cuisine that works well.
                - Try ingredients that naturally complement each other
                - Avoid conflicting flavors (sweet + savory inappropriately)
                """)
            else:  # fusion
                st.markdown("""
                **FUSION Mode:** The AI chef thinks this fusion concept needs work.
                - Try combinations that blend cultures more harmoniously
                - Consider how flavors would actually work together
                """)
            
            # Navigation buttons
            col1, col2 = st.columns(2)
            with col1:
                if st.button("⬅️ Choose Different Ingredients"):
                    st.session_state.validation_result = None
                    st.session_state.step = 2
                    st.rerun()
            with col2:
                if st.button("🔄 Ask AI Again"):
                    st.session_state.validation_result = None
                    with st.spinner(f"Analyzing your ingredients in {st.session_state.validation_mode.upper()} mode... This may take 30-60 seconds."):
                        try:
                            validation_result = validate_ingredients(
                                st.session_state.ingredients,
                                st.session_state.selected_cuisine,
                                validation_mode=st.session_state.validation_mode
                            )
                            st.session_state.validation_result = validation_result
                        except Exception as e:
                            st.error(f"AI validation error: {str(e)}")
                            validation_result = {
                                "is_valid": False,
                                "validation_message": f"AI system error: {str(e)}",
                                "validation_mode": st.session_state.validation_mode
                            }
                            st.session_state.validation_result = validation_result
                    st.rerun()
    
    # ========================================================================
    # STEP 4: AI RECIPE CREATION
    # ========================================================================
    # In this step:
    # 1. All 5 AI agents work together to create the complete recipe
    # 2. Recipe includes: title, ingredients, instructions, nutrition, allergens
    # 3. Recipe is automatically saved to generated_recipes.json
    # 4. User sees the complete formatted recipe
    # ========================================================================
    elif st.session_state.step == 4:
        st.markdown("""
        <h2 style='color: #B8E6FF; text-shadow: 0 0 10px #00F5FF, 0 0 20px #00F5FF, 0 0 30px #00F5FF, 0 0 40px #00F5FF, 0 0 50px #00F5FF;'>🍳 Step 4: AI Recipe Creation</h2>
        """, unsafe_allow_html=True)
        
        if st.session_state.generated_recipe is None:
            # Create placeholders for dynamic messages
            main_message = st.empty()
            progress_message = st.empty()
            
            # Enhanced recipe generation messages
            recipe_messages = [
                "🚀 NutriWell Kitchen AI chefs are creating your recipe...",
                "👨‍🍳 Still cooking up something amazing...",
                "🔥 The AI is really thinking hard about this one...",
                "✨ Adding some extra culinary magic...",
                "🧠 Complex recipe requires deep AI contemplation...",
                "📚 Consulting nutrition database and cookbooks...",
                "🎨 Crafting the perfect flavor combinations...",
                "🧪 Performing advanced culinary chemistry...",
                "⏰ Good recipes take time - almost there!",
                "🌟 This recipe is going to be worth the wait!",
                "🎯 Aiming for Michelin-star level perfection..."
            ]
            
            try:
                import time
                
                # Show initial message
                main_message.info("🚀 **NutriWell Kitchen Recipe Generation Started!**")
                progress_message.info(f"💭 {recipe_messages[0]}")
                
                with st.spinner("🍳 AI Chefs at work..."):
                    # For flexible and fusion modes, we need to pass a cuisine for the backend
                    # but it will be ignored by the AI agent based on the validation mode
                    backend_cuisine = st.session_state.selected_cuisine if st.session_state.validation_mode == "strict" else "ITALIAN"
                    
                    # Handle meal type - convert AUTO_DETECT to default
                    final_meal_type = st.session_state.meal_type if st.session_state.meal_type != "AUTO_DETECT" else "DINNER"
                    
                    # Generate recipe with validation mode
                    result = run_recipe_generation(
                        ingredients=st.session_state.ingredients,
                        cuisine=backend_cuisine,
                        validation_mode=st.session_state.validation_mode,
                        meal_type=final_meal_type,
                        servings=str(st.session_state.servings)
                    )
                    st.session_state.generated_recipe = result
                
                # Clear progress messages on completion
                main_message.empty()
                progress_message.empty()
                
            except Exception as e:
                # Clear progress messages on error
                main_message.empty()
                progress_message.empty()
                
                st.error(f"Recipe generation error: {str(e)}")
                result = {
                    "success": False,
                    "error": str(e),
                    "validation_mode": st.session_state.validation_mode
                }
                st.session_state.generated_recipe = result
        
        # Display results
        if st.session_state.generated_recipe:
            if st.session_state.generated_recipe.get('success'):
                display_recipe(st.session_state.generated_recipe)
                
                # Action buttons
                col1, col2, col3 = st.columns(3)
                with col1:
                    if st.button("🔄 Generate Another", key="generate_another_btn"):
                        reset_session()
                        st.rerun()
                with col2:
                    if st.button("💾 Auto-Saved", key="auto_saved_btn"):
                        st.success("✅ Recipe automatically saved!")
                with col3:
                    recipe_text = st.session_state.generated_recipe.get('recipe', '')
                    if recipe_text:
                        st.download_button(
                            "📤 Export JSON",
                            data=recipe_text,
                            file_name="recipe.json",
                            mime="application/json"
                        )
            else:
                st.error("❌ Recipe generation failed!")
                error_msg = st.session_state.generated_recipe.get('error', 'Unknown error')
                
                # Check if it's a validation failure during generation
                if st.session_state.generated_recipe.get('validation_failed'):
                    st.error("🤖 AI chef changed mind during recipe creation!")
                    st.info("Sometimes the AI discovers issues while creating the detailed recipe.")
                    validation_msg = st.session_state.generated_recipe.get('message', '')
                    if validation_msg:
                        st.warning(f"**AI Chef says:** {validation_msg}")
                    
                    if st.button("⬅️ Try Different Ingredients", key="try_different_recipe_fail"):
                        st.session_state.validation_result = None
                        st.session_state.step = 2
                        st.rerun()
                else:
                    st.error(f"Error: {error_msg}")
                    if st.button("🔄 Try Again", key="try_again_recipe_error"):
                        st.session_state.generated_recipe = None
                        st.rerun()

# ============================================================================
# SAVED RECIPES PAGE
# ============================================================================
# This page displays all previously generated recipes from generated_recipes.json.
# Users can browse recipes, view full details, and see validation mode used.
# ============================================================================
elif page == "📚 Saved Recipes":
    st.markdown("""
    <div style='text-align: center; padding: 2rem 0; background: linear-gradient(135deg, rgba(255,107,53,0.1) 0%, rgba(26,101,158,0.1) 100%); border-radius: 16px; margin-bottom: 2rem;'>
        <h1 style='margin: 0; color: #FF6B35;'>📚 Saved Recipes</h1>
        <p style='font-size: 1.1rem; color: #718096; margin: 0.5rem 0 0 0;'>Browse and view your previously generated recipes</p>
    </div>
    """, unsafe_allow_html=True)

    try:
        crew_instance = create_recipe_crew()
        saved_recipes = crew_instance.get_saved_recipes()

        if not saved_recipes:
            st.markdown("""
            <div style='background: linear-gradient(135deg, rgba(26,101,158,0.1) 0%, rgba(26,101,158,0.05) 100%); border-left: 4px solid #1A659E; border-radius: 8px; padding: 2rem; text-align: center; margin: 2rem 0;'>
                <h3 style='color: #1A659E; margin: 0 0 1rem 0;'>📝 No recipes saved yet</h3>
                <p style='color: #718096; margin: 0;'>Generate some recipes first to see them here!</p>
            </div>
            """, unsafe_allow_html=True)
            if st.button("🍳 Generate Recipe", key="saved_recipes_generate_btn", type="primary", use_container_width=True):
                st.session_state.step = 1
                st.experimental_set_query_params(page="generate")
        else:
            st.markdown(f"""
            <div style='background: linear-gradient(135deg, rgba(6,167,125,0.1) 0%, rgba(6,167,125,0.05) 100%); border-left: 4px solid #06A77D; border-radius: 8px; padding: 1rem; margin-bottom: 2rem;'>
                <strong style='color: #06A77D; font-size: 1.2rem;'>✅ Found {len(saved_recipes)} saved recipes</strong>
            </div>
            """, unsafe_allow_html=True)

            for i, recipe_data in enumerate(saved_recipes):
                validation_info = recipe_data.get('validation_result', {})
                mode = validation_info.get('mode', 'unknown')
                mode_icons = {"strict": "🔒", "flexible": "🔄", "fusion": "🌍"}
                mode_colors = {"strict": "#2C3E50", "flexible": "#27AE60", "fusion": "#3498DB"}
                mode_icon = mode_icons.get(mode, "🤖")
                mode_color = mode_colors.get(mode, "#636E72")

                recipe_title = get_recipe_title_from_saved(recipe_data)
                timestamp = recipe_data.get('timestamp', 'Unknown')[:10]
                inputs = recipe_data.get('inputs', {})
                ingredients_list = ', '.join(inputs.get('ingredients', [])[:3])
                if len(inputs.get('ingredients', [])) > 3:
                    ingredients_list += '...'
                
                # Enhanced recipe card with structured layout and animations
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 16px; padding: 2rem; box-shadow: 0 4px 12px rgba(0,0,0,0.1); margin-bottom: 2rem; border-top: 4px solid {mode_color}; transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1); animation: fadeIn 0.6s ease-in;' onmouseover="this.style.transform='translateY(-4px)'; this.style.boxShadow='0 8px 24px rgba(0,0,0,0.15)'" onmouseout="this.style.transform='translateY(0)'; this.style.boxShadow='0 4px 12px rgba(0,0,0,0.1)'">
                    <div style='display: flex; justify-content: space-between; align-items: start; margin-bottom: 1rem;'>
                        <div style='flex: 1;'>
                            <h2 style='color: #2C3E50; margin: 0 0 0.5rem 0; font-size: 1.75rem; font-weight: 600;'>{recipe_title}</h2>
                            <p style='color: #7F8C8D; margin: 0 0 0.5rem 0; font-size: 0.95rem;'>{ingredients_list}</p>
                        </div>
                        <div style='text-align: right;'>
                            <span style='background: {mode_color}; color: white; padding: 0.4rem 0.8rem; border-radius: 20px; font-size: 0.85rem; font-weight: 600; display: inline-block;'>{mode_icon} {mode.upper()}</span>
                            <p style='color: #7F8C8D; margin: 0.5rem 0 0 0; font-size: 0.85rem;'>{timestamp}</p>
                        </div>
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
                with st.expander(f"📖 View Full Recipe", expanded=False):
                    if 'inputs' in recipe_data:
                        inputs = recipe_data['inputs']
                        st.write(f"**Ingredients Prompt:** {', '.join(inputs.get('ingredients', []))}")
                        st.write(f"**Original Cuisine:** {inputs.get('cuisine', 'Unknown')}")
                        st.write(f"**Validation Mode:** {mode_icon} {inputs.get('validation_mode', 'unknown').upper()}")
                        st.write(f"**Meal Type:** {inputs.get('meal_type', 'Unknown')}")
                        st.write(f"**Servings:** {inputs.get('servings', 'Unknown')}")

                    result_text = recipe_data.get('result', '')
                    if result_text:
                        try:
                            # Use the enhanced extraction function
                            recipe_json = extract_recipe_from_saved_data(result_text)
                            
                            if recipe_json and isinstance(recipe_json, dict):
                                # Enhanced Title Section
                                title = recipe_json.get("title") or recipe_json.get("basicInformation", {}).get("title", "Untitled")
                                subtitle = recipe_json.get("subtitle") or recipe_json.get("basicInformation", {}).get("subtitle", "")
                                
                                st.markdown(f"""
                                <div style='background: linear-gradient(135deg, rgba(230,57,70,0.1) 0%, rgba(247,127,0,0.1) 100%); border-radius: 12px; padding: 2rem; margin-bottom: 2rem; border-left: 4px solid #E63946;'>
                                    <h2 style='color: #E63946; margin: 0 0 0.5rem 0; font-size: 2rem;'>{title}</h2>
                                    <p style='color: #636E72; margin: 0; font-size: 1.1rem; font-style: italic;'>{subtitle}</p>
                                </div>
                                """, unsafe_allow_html=True)

                                # Recipe Details in Cards
                                prep = recipe_json.get("preparationTimeMin") or recipe_json.get("detailedRecipeData", {}).get("preparationTimeMin")
                                cook = recipe_json.get("cookingTimeMin") or recipe_json.get("detailedRecipeData", {}).get("cookingTimeMin")
                                servings = recipe_json.get("servings", "N/A")
                                
                                col1, col2, col3 = st.columns(3)
                                with col1:
                                    st.markdown(f"""
                                    <div style='background: #1A1F3A; border-radius: 8px; padding: 1.25rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.08); border-top: 3px solid #2C3E50;'>
                                        <div style='font-size: 1.75rem; font-weight: 600; color: #2C3E50; margin-bottom: 0.5rem;'>{prep or 'N/A'}</div>
                                        <div style='color: #7F8C8D; font-weight: 500; font-size: 0.9rem;'>Prep Time (min)</div>
                                    </div>
                                    """, unsafe_allow_html=True)
                                with col2:
                                    st.markdown(f"""
                                    <div style='background: #1A1F3A; border-radius: 8px; padding: 1.25rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.08); border-top: 3px solid #34495E;'>
                                        <div style='font-size: 1.75rem; font-weight: 600; color: #34495E; margin-bottom: 0.5rem;'>{cook or 'N/A'}</div>
                                        <div style='color: #7F8C8D; font-weight: 500; font-size: 0.9rem;'>Cook Time (min)</div>
                                    </div>
                                    """, unsafe_allow_html=True)
                                with col3:
                                    st.markdown(f"""
                                    <div style='background: #1A1F3A; border-radius: 8px; padding: 1.25rem; text-align: center; box-shadow: 0 2px 4px rgba(0,0,0,0.08); border-top: 3px solid #3498DB;'>
                                        <div style='font-size: 1.75rem; font-weight: 600; color: #3498DB; margin-bottom: 0.5rem;'>{servings}</div>
                                        <div style='color: #7F8C8D; font-weight: 500; font-size: 0.9rem;'>Servings</div>
                                    </div>
                                    """, unsafe_allow_html=True)
                                
                                st.markdown("")  # Small spacing

                                # Ingredients Section
                                ingredients = recipe_json.get("ingredients") or recipe_json.get("detailedRecipeData", {}).get("ingredients", [])
                                if ingredients:
                                    st.markdown("### 🛒 Ingredients")
                                    st.markdown("""
                                    <div style='background: #1A1F3A; border-radius: 8px; padding: 1.25rem; box-shadow: 0 2px 4px rgba(0,0,0,0.08); margin-bottom: 1.5rem;'>
                                    """, unsafe_allow_html=True)
                                    for ing in ingredients:
                                        ing_text = ing.get('text', '') or ing.get('food', '')
                                        if ing_text:
                                            st.markdown(f"<div style='padding: 0.5rem 0; border-bottom: 1px solid #E1E8ED;'><strong style='color: #2C3E50;'>•</strong> <span style='color: #34495E;'>{ing_text}</span></div>", unsafe_allow_html=True)
                                    st.markdown("</div>", unsafe_allow_html=True)

                                # Instructions Section
                                prep_desc = recipe_json.get("preparationDesc")
                                if not prep_desc:
                                    prep_desc = recipe_json.get("detailedRecipeData", {}).get("preparationDesc")
                                    if isinstance(prep_desc, list):
                                        prep_desc = "\n".join(f"{i+1}. {step}" for i, step in enumerate(prep_desc))
                                if prep_desc:
                                    st.markdown("### 👨‍🍳 Instructions")
                                    st.markdown("""
                                    <div style='background: #1A1F3A; border-radius: 8px; padding: 1.25rem; box-shadow: 0 2px 4px rgba(0,0,0,0.08); margin-bottom: 1.5rem; line-height: 1.8; color: #34495E;'>
                                    """, unsafe_allow_html=True)
                                    st.markdown(prep_desc)
                                    st.markdown("</div>", unsafe_allow_html=True)

                                # Nutrition Section
                                nutrients = recipe_json.get("nutrients") or recipe_json.get("healthAndSafety", {}).get("nutrients", [])
                                if nutrients:
                                    st.markdown("### 📊 Nutrition (per serving)")
                                    st.markdown("""
                                    <div style='background: #1A1F3A; border-radius: 12px; padding: 1.5rem; box-shadow: 0 0 15px rgba(0, 245, 255, 0.2); margin-bottom: 1.5rem; border: 1px solid rgba(0, 245, 255, 0.3);'>
                                    """, unsafe_allow_html=True)
                                    
                                    # Show key nutrients
                                    key_nutrients = ['Energy', 'Protein', 'Carbohydrate', 'Fat', 'Fiber']
                                    shown = []
                                    for n in nutrients:
                                        name = n.get('name', '')
                                        label = n.get('label', '')
                                        if any(key.lower() in str(name).lower() or key.lower() in str(label).lower() for key in key_nutrients):
                                            quantity = n.get('quantity', 0)
                                            unit = n.get('unit', '')
                                            display_name = name if not name.startswith('NW-') else label
                                            st.markdown(f"<div style='padding: 0.5rem 0; border-bottom: 1px solid #DFE6E9;'><strong>{display_name}:</strong> {quantity} {unit}</div>", unsafe_allow_html=True)
                                            shown.append(display_name)
                                    
                                    if len(nutrients) > len(shown):
                                        with st.expander(f"View all {len(nutrients)} nutrients"):
                                            for n in nutrients:
                                                name = n.get('name', '')
                                                label = n.get('label', '')
                                                quantity = n.get('quantity', 0)
                                                unit = n.get('unit', '')
                                                display_name = name if not name.startswith('NW-') else label
                                                st.write(f"**{display_name}:** {quantity} {unit}")
                                    
                                    st.markdown("</div>", unsafe_allow_html=True)

                                # Allergen Information
                                allergies = recipe_json.get("allergies") or recipe_json.get("healthAndSafety", {}).get("allergies", [])
                                allergen_warnings = recipe_json.get("allergenWarnings", [])
                                
                                if allergies or allergen_warnings:
                                    st.markdown("### ⚠️ Allergen Information")
                                    st.markdown("""
                                    <div style='background: #1A1F3A; border-radius: 8px; padding: 1.25rem; box-shadow: 0 2px 4px rgba(0,0,0,0.08); margin-bottom: 1.5rem;'>
                                    """, unsafe_allow_html=True)
                                    
                                    if allergies:
                                        free_from = [a.replace('_FREE', '').replace('_', ' ').title() for a in allergies if str(a).endswith('_FREE')]
                                        if free_from:
                                            st.markdown(f"<div style='color: #27AE60; margin-bottom: 0.5rem;'><strong>✅ Free from:</strong> {', '.join(free_from)}</div>", unsafe_allow_html=True)
                                    
                                    if allergen_warnings:
                                        for warning in allergen_warnings:
                                            st.markdown(f"<div style='color: #E74C3C; margin-bottom: 0.5rem; padding: 0.75rem; background: rgba(231,76,60,0.1); border-radius: 6px; border-left: 3px solid #E74C3C;'><strong>⚠️</strong> {warning}</div>", unsafe_allow_html=True)
                                    
                                    st.markdown("</div>", unsafe_allow_html=True)
                                    st.markdown("")  # Add spacing after allergen section
                                
                                # Nutrition Labels
                                nutrition_labels = recipe_json.get("nutritionLabels", [])
                                if nutrition_labels:
                                    st.markdown("### 🏷️ Dietary Labels")
                                    labels_html = " ".join([f"<span style='background: rgba(44,62,80,0.1); color: #2C3E50; padding: 0.4rem 0.8rem; border-radius: 4px; font-size: 0.85rem; font-weight: 500; margin: 0.25rem; display: inline-block; border: 1px solid rgba(44,62,80,0.2);'>{label.replace('_', ' ').title()}</span>" for label in nutrition_labels])
                                    st.markdown(f"<div style='margin-bottom: 1.5rem;'>{labels_html}</div>", unsafe_allow_html=True)

                            else:
                                # If parsing failed, show a user-friendly message with option to view raw data
                                st.error("⚠️ Could not parse recipe data. The recipe may be in an unexpected format.")
                                
                                # Try to show at least some information if it's a dict
                                if isinstance(result_text, dict):
                                    # Check if it has any readable fields
                                    if 'title' in result_text or 'ingredients' in result_text:
                                        st.info("💡 Recipe data found but in unexpected format. Showing available fields:")
                                        # Try to display what we can
                                        if 'title' in result_text:
                                            st.write(f"**Title:** {result_text.get('title', 'N/A')}")
                                        if 'ingredients' in result_text:
                                            st.write(f"**Ingredients:** {len(result_text.get('ingredients', []))} items")
                                    else:
                                        st.json(result_text)
                                elif isinstance(result_text, str):
                                    # Try one more parsing attempt
                                    st.info("💡 Attempting to parse as JSON string...")
                                    try:
                                        parsed = json.loads(result_text)
                                        if isinstance(parsed, dict):
                                            # Recursively try to extract
                                            recipe_json = extract_recipe_from_saved_data(parsed)
                                            if recipe_json:
                                                st.success("✅ Successfully parsed! Refreshing display...")
                                                st.rerun()
                                    except:
                                        pass
                                    
                                    # Show raw data in expander (not prominently)
                                    with st.expander("🔍 View Raw Data (for debugging)"):
                                        if len(result_text) > 2000:
                                            st.text_area("Raw Recipe Data:", result_text[:2000] + "...", height=300)
                                        else:
                                            st.text_area("Raw Recipe Data:", result_text, height=300)
                                else:
                                    st.write(f"**Unexpected data type:** {type(result_text).__name__}")
                                    st.json(result_text if isinstance(result_text, (dict, list)) else {"data": str(result_text)[:500]})
                        except Exception as e:
                            st.error(f"❌ Error while parsing recipe: {str(e)}")
                            import traceback
                            with st.expander("🔍 Error Details"):
                                st.code(traceback.format_exc())
                            
                            # Show what we have
                            if isinstance(result_text, dict):
                                st.json(result_text)
                            elif isinstance(result_text, str):
                                st.text_area("Raw Recipe Text", result_text[:2000] if len(result_text) > 2000 else result_text, height=300)
                            else:
                                st.write("**Data:**", result_text)
                    else:
                        st.write("❌ No recipe result found.")
    except Exception as e:
        st.error(f"❌ Error loading recipes: {e}")

# ============================================================================
# CSV STATUS PAGE
# ============================================================================
# This page shows the status of data loading:
# - Nutrients database (nw_nutrients.csv)
# - Ingredients directory (JSON files)
# - Enhanced features status
# ============================================================================
elif page == "📊 CSV Status":
    st.title("📊 CSV Data Status")
    
    try:
        crew_instance = create_recipe_crew()
        csv_info = crew_instance.get_csv_info()
        
        st.subheader("🗄️ Database Status")
        
        # Nutrients CSV
        if csv_info['nutrients_loaded']:
            st.success(f"✅ **Nutrients Database Loaded**")
            st.metric("Available Nutrients", csv_info['nutrients_count'])
            st.info("All nutrition analysis will use approved NW-prefixed nutrient codes from this database.")
        else:
            st.error("❌ **Nutrients Database Missing**")
            st.warning("Place 'nw_nutrients.csv' in the data/ directory for proper nutrition analysis.")
        
        # Ingredients CSV
        if csv_info['ingredients_loaded']:
            st.success(f"✅ **Ingredients Database Loaded**")
            st.metric("Available Ingredients", csv_info['ingredients_count'])
        else:
            st.info("ℹ️ **Ingredients Database Optional**")
            st.markdown("Ingredients CSV is optional. The AI will generate ingredient suggestions dynamically.")
        
        st.subheader("📁 Data Path")
        st.code(csv_info['data_path'])
        
        # Enhanced System Information
        st.markdown("### 🛡️ Enhanced Features Status")
        enhanced_features = csv_info.get('enhanced_features', {})
        if enhanced_features:
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 8px; padding: 1rem; margin-bottom: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1);'>
                    <strong style='color: #06A77D;'>✅ Allergen Safety:</strong> <span style='color: #718096;'>{enhanced_features.get('allergen_safety', 'Active')}</span>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 8px; padding: 1rem; margin-bottom: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1);'>
                    <strong style='color: #06A77D;'>✅ Cross-Contamination Analysis:</strong> <span style='color: #718096;'>{enhanced_features.get('cross_contamination', 'Active')}</span>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 8px; padding: 1rem; margin-bottom: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1);'>
                    <strong style='color: #06A77D;'>✅ Precautionary Labeling:</strong> <span style='color: #718096;'>{enhanced_features.get('precautionary_labeling', 'Active')}</span>
                </div>
                """, unsafe_allow_html=True)
            with col2:
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 8px; padding: 1rem; margin-bottom: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1);'>
                    <strong style='color: #06A77D;'>✅ Composite Nutrition:</strong> <span style='color: #718096;'>{enhanced_features.get('nutrition_database', 'Active')}</span>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 8px; padding: 1rem; margin-bottom: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1);'>
                    <strong style='color: #06A77D;'>✅ Hidden Allergen Detection:</strong> <span style='color: #718096;'>{enhanced_features.get('hidden_allergen_detection', 'Active')}</span>
                </div>
                """, unsafe_allow_html=True)
                st.markdown(f"""
                <div style='background: #1A1F3A; border-radius: 8px; padding: 1rem; margin-bottom: 0.5rem; box-shadow: 0 2px 4px rgba(0,0,0,0.1);'>
                    <strong style='color: #06A77D;'>✅ Validation Modes:</strong> <span style='color: #718096;'>{enhanced_features.get('validation_modes', 'All 3 Active')}</span>
                </div>
                """, unsafe_allow_html=True)
        
        # Show sample data if available
        if csv_info['nutrients_loaded']:
            st.subheader("📊 Sample Nutrient Data")
            try:
                # Get a few sample nutrients
                sample_nutrients = crew_instance.csv_manager.get_allowed_nutrients()[:10]
                for nutrient in sample_nutrients:
                    st.write(f"• **{nutrient['code']}**: {nutrient['description']}")
                if len(crew_instance.csv_manager.get_allowed_nutrients()) > 10:
                    st.caption(f"... and {len(crew_instance.csv_manager.get_allowed_nutrients()) - 10} more nutrients")
            except Exception as e:
                st.error(f"Error displaying sample data: {e}")
        
    except Exception as e:
        st.error(f"Error loading CSV status: {str(e)}")

# ============================================================================
# ABOUT PAGE
# ============================================================================
# This page provides information about the application:
# - Key features
# - Validation modes explanation
# - Technology stack
# - How it works
# - Quick start guide
# ============================================================================
elif page == "ℹ️ About":
    st.markdown("""
    <div style='text-align: center; padding: 2rem 0; background: linear-gradient(135deg, rgba(255,107,53,0.1) 0%, rgba(26,101,158,0.1) 100%); border-radius: 16px; margin-bottom: 2rem;'>
        <h1 style='margin: 0; color: #FF6B35;'>ℹ️ About NutriWell Kitchen</h1>
        <p style='font-size: 1.1rem; color: #718096; margin: 0.5rem 0 0 0;'>Learn more about our AI-powered recipe generation platform</p>
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("""
    ## 🍳 NutriWell Kitchen - AI Recipe Generator
    
    Transform your ingredients into delicious, healthy recipes using advanced AI agents!
    
    ### 🎯 Key Features
    
    - **🤖 Pure AI Validation**: CrewAI agents validate ingredient combinations
    - **📊 CSV-Constrained Nutrition**: Accurate nutrition data using approved nutrient codes
    - **🔒 Three Validation Modes**: Strict, Flexible, and Fusion approaches
    - **🌍 Multi-Cuisine Support**: Generate recipes from various global cuisines
    - **💾 Auto-Save**: All generated recipes are automatically saved
    - **🛡️ Enhanced Allergen Safety**: Advanced allergen detection and cross-contamination analysis
    
    ### 🎨 Validation Modes
    
    1. **🔒 STRICT Mode**: Traditional cuisine authenticity
       - Validates ingredients specifically for your selected cuisine
       - Maintains cultural and traditional accuracy
    
    2. **🔄 FLEXIBLE Mode**: AI picks the best cuisine
       - Focuses on ingredient safety and compatibility
       - Automatically selects the optimal cuisine for your ingredients
    
    3. **🌍 FUSION Mode**: Creative cross-cuisine combinations
       - Encourages innovative fusion concepts
       - Blends different culinary traditions harmoniously
    
    ### 🧠 AI Technology Stack
    
    - **CrewAI Framework**: Multi-agent collaboration
    - **OpenAI GPT-4**: Advanced recipe generation
    - **Streamlit**: Interactive web interface
    - **CSV Database**: Nutrition and ingredient constraints
    - **Enhanced Allergen Detection**: FDA + EU standards
    
    ### 📚 How It Works
    
    1. **Setup**: Choose your validation mode and cuisine (if strict)
    2. **Ingredients**: Select or input your available ingredients
    3. **AI Validation**: CrewAI agents validate your ingredient combination
    4. **Recipe Generation**: AI creates a detailed, professional recipe
    
    ### 🔧 Technical Details
    
    - **Nutrition Analysis**: Uses NW-prefixed nutrient codes for accuracy
    - **Allergen Detection**: Comprehensive allergen identification with cross-contamination analysis
    - **Recipe Storage**: Enhanced JSON format with full metadata
    - **Image Handling**: Placeholder system for recipe images
    - **Composite Database**: Multiple nutrition database cross-validation
    
    ### 🛡️ Enhanced Safety Features
    
    - **Hidden Allergen Detection**: Identifies allergens in processed ingredients
    - **Cross-Contamination Analysis**: Shared equipment and facility risk assessment
    - **Precautionary Labeling**: "May contain" warnings for cross-contamination risks
    - **Allergen-Free Verification**: Rigorous ingredient-by-ingredient verification
    
    ### 🌟 Perfect For
    
    - Home cooks wanting professional recipes
    - Food enthusiasts exploring new cuisines
    - Health-conscious cooking with nutrition tracking
    - Creative fusion cuisine experimentation
    - People with food allergies and dietary restrictions
    
    ---
    
    **Made with ❤️ by the NutriWell Kitchen AI Team**
    """)
    
    # Enhanced System Status
    st.subheader("🔧 System Status")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        if os.getenv("OPENAI_API_KEY"):
            st.success("✅ OpenAI API Configured")
        else:
            st.error("❌ OpenAI API Key Missing")
    
    with col2:
        try:
            crew_instance = create_recipe_crew()
            st.success("✅ CrewAI System Ready")
        except Exception as e:
            st.error(f"❌ CrewAI Error: {str(e)}")
    
    with col3:
        try:
            # Test enhanced JSON extraction
            test_json = '{"title": "Test Recipe"}'
            parsed = extract_json_from_text(test_json)
            if parsed:
                st.success("✅ JSON Parsing Enhanced")
            else:
                st.warning("⚠️ JSON Parsing Issue")
        except:
            st.error("❌ JSON Parsing Error")
    
    # Enhanced Quick Start Guide
    with st.expander("🚀 Quick Start Guide"):
        st.markdown("""
        ### Getting Started in 4 Easy Steps:
        
        1. **🎯 Choose Mode**: 
           - **STRICT** for traditional recipes that honor cuisine authenticity
           - **FLEXIBLE** to let AI choose the perfect cuisine for your ingredients
           - **FUSION** for creative combinations that blend different cultures
        
        2. **🥕 Add Ingredients**: 
           - Use the suggested ingredients from your chosen cuisine
           - Add your own custom ingredients in the Custom tab
           - Or describe a recipe name and let AI extract ingredients
        
        3. **🤖 AI Validation**: 
           - Let the AI chef analyze your combination for safety and compatibility
           - Get instant feedback with suggestions if ingredients don't work
           - Enhanced allergen safety checks for food allergies
        
        4. **🍳 Generate & Enjoy**: 
           - AI creates a professional recipe with detailed instructions
           - Get comprehensive nutrition data with NW-prefixed codes
           - Automatic allergen analysis and cross-contamination warnings
           - Download your recipe as JSON or save for later
        
        ### 💡 Pro Tips:
        - **Start with FLEXIBLE mode** for best results if you're unsure
        - **Mix familiar ingredients** for reliable, delicious outcomes
        - **Try FUSION mode** for creative cooking adventures
        - **Check saved recipes** for inspiration and past successes
        - **Pay attention to allergen warnings** for food safety
        
        ### 🛡️ Safety Features:
        - **Enhanced allergen detection** including hidden sources
        - **Cross-contamination warnings** for shared equipment risks
        - **Precautionary labeling** with "May contain" statements
        - **Composite nutrition database** for accurate nutritional information
        """)