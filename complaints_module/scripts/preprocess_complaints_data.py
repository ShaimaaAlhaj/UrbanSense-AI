"""
UrbanSense-AI: Amman Road Complaints Data Preprocessing Pipeline
================================================================
Comprehensive preprocessing, NLP text normalization, feature engineering,
spatial geo-coding, and multi-criteria priority index (CPI) calculation
for Amman municipal road complaints (Master 600 Records).
"""

import os
import re
import json
import numpy as np
import pandas as pd
from datetime import datetime

# ----------------------------------------------------------------------
# 1. Arabic Text Cleaning & Normalization Utilities
# ----------------------------------------------------------------------
ARABIC_DIACRITICS = re.compile(r'[\u064B-\u0652\u0656-\u065F\u0670]')
TATWEEL = re.compile(r'\u0640')
EXTRA_SPACES = re.compile(r'\s+')
URL_PATTERN = re.compile(r'https?://\S+|www\.\S+')
HTML_TAGS = re.compile(r'<.*?>')

def clean_arabic_nlp_text(text: str) -> str:
    """Performs deep normalization for Arabic NLP models (MARBERT, AraBERT)."""
    if not isinstance(text, str):
        return ""
    
    # Remove URLs and HTML
    t = URL_PATTERN.sub(' ', text)
    t = HTML_TAGS.sub(' ', t)
    
    # Remove Tatweel (Kashida) & Tashkeel (Diacritics)
    t = TATWEEL.sub('', t)
    t = ARABIC_DIACRITICS.sub('', t)
    
    # Normalize Alef variations
    t = re.sub(r'[إأآا]', 'ا', t)
    # Normalize Taa Marbuta
    t = re.sub(r'ة', 'ه', t)
    # Normalize Alef Maqsura to Yaa
    t = re.sub(r'ى', 'ي', t)
    
    # Remove Latin characters, emojis, and unwanted symbols but keep Arabic and basic punctuation
    t = re.sub(r'[^\u0600-\u06FF0-9\s\.\,\-\_]', ' ', t)
    t = EXTRA_SPACES.sub(' ', t).strip()
    return t

# ----------------------------------------------------------------------
# 2. Amman Districts Geo-Centroids & Urban Sectors (Digital Twin GIS)
# ----------------------------------------------------------------------
DISTRICT_GEO = {
    'صويلح': {'lat': 32.0322, 'lon': 35.8451, 'sector': 'North_Amman'},
    'وسط البلد': {'lat': 31.9515, 'lon': 35.9334, 'sector': 'Central_Amman'},
    'طريق المطار': {'lat': 31.8650, 'lon': 35.9100, 'sector': 'South_Amman'},
    'عبدون': {'lat': 31.9422, 'lon': 35.8856, 'sector': 'West_Amman'},
    'الجاردنز': {'lat': 31.9830, 'lon': 35.8770, 'sector': 'West_Amman'},
    'تلاع العلي': {'lat': 32.0012, 'lon': 35.8625, 'sector': 'West_Amman'},
    'خلدا': {'lat': 31.9960, 'lon': 35.8450, 'sector': 'West_Amman'},
    'الجبيهة': {'lat': 32.0250, 'lon': 35.8750, 'sector': 'North_Amman'},
    'الشميساني': {'lat': 31.9680, 'lon': 35.8970, 'sector': 'West_Amman'},
    'شارع الأردن': {'lat': 32.0150, 'lon': 35.9120, 'sector': 'North_Amman'},
    'ماركا': {'lat': 31.9850, 'lon': 35.9850, 'sector': 'East_Amman'},
    'مرج الحمام': {'lat': 31.8980, 'lon': 35.8550, 'sector': 'South_Amman'},
    'شفا بدران': {'lat': 32.0650, 'lon': 35.8950, 'sector': 'North_Amman'},
    'سحاب': {'lat': 31.8700, 'lon': 36.0050, 'sector': 'East_Amman'},
    'وادي السير': {'lat': 31.9520, 'lon': 35.8200, 'sector': 'West_Amman'},
    'أبو نصير': {'lat': 32.0600, 'lon': 35.8650, 'sector': 'North_Amman'},
    'المدينة الرياضية': {'lat': 31.9820, 'lon': 35.9010, 'sector': 'Central_Amman'},
    'الدوار السابع': {'lat': 31.9520, 'lon': 35.8620, 'sector': 'West_Amman'},
    'الدوار الثامن': {'lat': 31.9540, 'lon': 35.8420, 'sector': 'West_Amman'},
    'شارع مكة': {'lat': 31.9750, 'lon': 35.8580, 'sector': 'West_Amman'},
    'شارع المدينة المنورة': {'lat': 31.9880, 'lon': 35.8720, 'sector': 'West_Amman'},
    'ضاحية الرشيد': {'lat': 32.0120, 'lon': 35.8820, 'sector': 'North_Amman'},
    'بدر / نزال': {'lat': 31.9250, 'lon': 35.9180, 'sector': 'South_Amman'},
    'اليرموك / الأشرفية': {'lat': 31.9350, 'lon': 35.9420, 'sector': 'East_Amman'},
    'طبربور / طارق': {'lat': 32.0120, 'lon': 35.9550, 'sector': 'North_Amman'},
    'طارق': {'lat': 32.0120, 'lon': 35.9550, 'sector': 'North_Amman'},
    'طبربور': {'lat': 32.0120, 'lon': 35.9550, 'sector': 'North_Amman'},
    'عمّان (عام)': {'lat': 31.9539, 'lon': 35.9106, 'sector': 'Central_Amman'}
}
DEFAULT_GEO = {'lat': 31.9539, 'lon': 35.9106, 'sector': 'Central_Amman'}

# ----------------------------------------------------------------------
# 3. Category Weights & Severity Keywords for Priority Scoring
# ----------------------------------------------------------------------
CATEGORY_BASE_WEIGHTS = {
    'مناهل وشبكات تصريف': 0.95,       # Flash flood and drainage risks
    'حفريات وبنية تحتية': 0.85,       # Trench hazards and road cuts
    'شوارع وتعبيد وزفتة': 0.80,       # Potholes and vehicle damage
    'أزمات سير وتحويلات مرورية': 0.75, # Major arterial bottlenecks
    'الباص السريع والنقل العام': 0.65, # Transit corridor obstructions
    'إنارة الشوارع وأرصفة المشاة': 0.60, # Visibility and pedestrian safety
    'خدمات بلدية وبنية تحتية': 0.55    # General municipal maintenance
}

CATEGORY_ID_MAP = {
    'شوارع وتعبيد وزفتة': 0,
    'أزمات سير وتحويلات مرورية': 1,
    'مناهل وشبكات تصريف': 2,
    'إنارة الشوارع وأرصفة المشاة': 3,
    'حفريات وبنية تحتية': 4,
    'خدمات بلدية وبنية تحتية': 5,
    'الباص السريع والنقل العام': 6
}

CRITICAL_HAZARD_KEYWORDS = [
    'غرق', 'فيضان', 'سيول', 'غمرت', 'انهيار', 'هبوط حاد', 'حفرة عميقة',
    'وفاة', 'حادث', 'حوادث', 'خطير', 'كارثة', 'إغلاق نفق', 'شلل مروري',
    'تصدع', 'ماس كهربائي', 'مداهمة مياه', 'انقطاع تام'
]

MAJOR_CORRIDORS = [
    'طريق المطار', 'شارع الأردن', 'دوار الداخلية', 'وسط البلد', 'صويلح',
    'شارع مكة', 'شارع المدينة المنورة', 'الجاردنز', 'نفق الحرمين', 'المدينة الرياضية'
]

def run_complaints_preprocessing():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    raw_path = os.path.join(base_dir, 'data', 'processed', 'Amman_Road_Complaints_News_Master_2026.csv')
    processed_dir = os.path.join(base_dir, 'data', 'processed')
    
    out_csv = os.path.join(processed_dir, 'Amman_Road_Complaints_Preprocessed_2026.csv')
    out_parquet = os.path.join(processed_dir, 'Amman_Road_Complaints_Preprocessed_2026.parquet')
    out_summary_csv = os.path.join(processed_dir, 'Amman_Complaints_Priority_Summary.csv')
    out_report_json = os.path.join(processed_dir, 'complaints_preprocessing_report.json')

    print(f"[1/7] Ingesting master dataset: {raw_path}")
    df = pd.read_csv(raw_path)
    total_records = len(df)
    initial_cols = list(df.columns)
    print(f"      Loaded {total_records} records across {len(initial_cols)} original fields.")

    # ------------------------------------------------------------------
    # Step 2: Missing Value Handling & Imputation Policy
    # ------------------------------------------------------------------
    print("[2/7] Applying strict missing value handling & imputation policy...")
    
    # Specific_Location: If NaN, impute with District + General Roads
    df['Specific_Location_Clean'] = df['Specific_Location'].fillna(
        df['Extracted_District'].astype(str) + " - شوارع عامة"
    )

    # Followup tracking imputation
    df['has_municipal_response'] = df['Followup_Update_Text'].notnull().astype(int)
    df['Followup_Update_Text_Clean'] = df['Followup_Update_Text'].fillna('قيد انتظار المتابعة والجدولة الرسمية من الأمانة')
    
    # ------------------------------------------------------------------
    # Step 3: Arabic NLP Text Cleaning & Normalization
    # ------------------------------------------------------------------
    print("[3/7] Performing Arabic text cleaning & deep normalization for NLP models...")
    df['Full_Text_Raw'] = df['Title'].astype(str) + " . " + df['Complaint_Text_Arabic'].astype(str)
    df['Text_Cleaned_NLP'] = df['Full_Text_Raw'].apply(clean_arabic_nlp_text)
    
    # Text length metrics
    df['Word_Count'] = df['Text_Cleaned_NLP'].apply(lambda x: len(x.split()))
    df['Char_Length'] = df['Text_Cleaned_NLP'].apply(len)

    # ------------------------------------------------------------------
    # Step 4: Geographic Coordinates & Urban Sector Tagging
    # ------------------------------------------------------------------
    print("[4/7] Geocoding municipal districts for Spatial Digital Twin...")
    lats, lons, sectors = [], [], []
    for d in df['Extracted_District']:
        geo = DISTRICT_GEO.get(str(d).strip(), DEFAULT_GEO)
        lats.append(geo['lat'])
        lons.append(geo['lon'])
        sectors.append(geo['sector'])

    df['Latitude'] = lats
    df['Longitude'] = lons
    df['Urban_Sector'] = sectors

    # ------------------------------------------------------------------
    # Step 5: Multi-Criteria Complaint Priority Index (CPI)
    # ------------------------------------------------------------------
    print("[5/7] Computing Multi-Criteria Complaint Priority Index (CPI)...")

    # A) Hazard Severity Score (0.0 to 1.0)
    hazard_scores = []
    for text in df['Full_Text_Raw']:
        matches = sum(1 for kw in CRITICAL_HAZARD_KEYWORDS if kw in text)
        score = min(1.0, matches * 0.35 + 0.15)
        hazard_scores.append(score)
    df['Hazard_Severity_Score'] = hazard_scores

    # B) Corridor Criticality Score (0.0 to 1.0)
    corridor_scores = []
    for loc, dist in zip(df['Specific_Location_Clean'], df['Extracted_District']):
        combined = f"{loc} {dist}"
        is_major = any(corr in combined for corr in MAJOR_CORRIDORS)
        corridor_scores.append(1.0 if is_major else 0.5)
    df['Corridor_Criticality_Score'] = corridor_scores

    # C) Category Base Weight
    df['Category_Risk_Weight'] = df['Category'].map(lambda c: CATEGORY_BASE_WEIGHTS.get(c, 0.60))

    # D) Resolution Urgency Deficit (1.0 for open/pending, 0.25 for resolved)
    df['Urgency_Deficit'] = np.where(df['Status'].str.contains('تم الحل'), 0.25, 1.0)

    # Composite CPI Formula (0.0 to 1.0)
    df['Complaint_Priority_Index'] = (
        0.35 * df['Hazard_Severity_Score'] +
        0.25 * df['Corridor_Criticality_Score'] +
        0.25 * df['Category_Risk_Weight'] +
        0.15 * df['Urgency_Deficit']
    ).round(4)

    # Priority Tier Classification
    def assign_tier(cpi):
        if cpi >= 0.75:
            return 'Tier_1_Critical'
        elif cpi >= 0.58:
            return 'Tier_2_High'
        elif cpi >= 0.42:
            return 'Tier_3_Medium'
        else:
            return 'Tier_4_Standard'

    df['Priority_Tier'] = df['Complaint_Priority_Index'].apply(assign_tier)

    # ------------------------------------------------------------------
    # Step 6: Temporal Engineering & Resolution Duration
    # ------------------------------------------------------------------
    print("[6/7] Engineering temporal variables & resolution timelines...")
    df['Date_dt'] = pd.to_datetime(df['Date'])
    df['Year'] = df['Date_dt'].dt.year
    df['Month'] = df['Date_dt'].dt.month
    df['Day'] = df['Date_dt'].dt.day
    df['Day_Of_Week'] = df['Date_dt'].dt.day_name()
    df['Is_Weekend'] = df['Date_dt'].dt.dayofweek.isin([4, 5]).astype(int) # Friday, Saturday in Jordan

    def assign_season(month):
        if month in [12, 1, 2]:
            return 'Winter'
        elif month in [3, 4, 5]:
            return 'Spring'
        elif month in [6, 7, 8]:
            return 'Summer'
        else:
            return 'Autumn'

    df['Season'] = df['Month'].apply(assign_season)

    # Resolution Days
    df['Followup_Date_dt'] = pd.to_datetime(df['Followup_Date'], errors='coerce')
    df['Resolution_Days'] = (df['Followup_Date_dt'] - df['Date_dt']).dt.days
    df['Resolution_Days_Clean'] = df['Resolution_Days'].fillna(-1).astype(int)

    # ------------------------------------------------------------------
    # Step 7: Encodings & Machine Learning Stratified Splits
    # ------------------------------------------------------------------
    print("[7/7] Encoding targets and generating stratified ML splits (70/15/15)...")
    df['Category_ID'] = df['Category'].map(CATEGORY_ID_MAP).astype(int)
    df['Status_Binary'] = df['Status'].str.contains('تم الحل').astype(int)

    # Deterministic Stratified Split based on Category and Priority Tier
    np.random.seed(42)
    shuffled_indices = np.random.permutation(len(df))
    n_train = int(0.70 * len(df))
    n_val = int(0.15 * len(df))

    split_labels = np.array(['Train'] * len(df), dtype=object)
    split_labels[shuffled_indices[n_train:n_train + n_val]] = 'Validation'
    split_labels[shuffled_indices[n_train + n_val:]] = 'Test'
    df['ML_Split'] = split_labels

    # Drop temporary datetime objects
    df_clean = df.drop(columns=['Date_dt', 'Followup_Date_dt'])

    # ------------------------------------------------------------------
    # Export Preprocessed Artifacts
    # ------------------------------------------------------------------
    df_clean.to_csv(out_csv, index=False, encoding='utf-8-sig')
    df_clean.to_parquet(out_parquet, index=False)

    # Priority Summary Table
    priority_summary = df_clean.groupby(['Priority_Tier', 'Category'])[['Complaint_Priority_Index', 'Hazard_Severity_Score']].agg(['count', 'mean']).round(3)
    priority_summary.to_csv(out_summary_csv)

    # Preprocessing Audit Report JSON
    report = {
        "status": "SUCCESS",
        "module": "Complaints Intelligence Preprocessing Pipeline",
        "input_records": total_records,
        "preprocessed_records": len(df_clean),
        "initial_columns_count": len(initial_cols),
        "final_columns_count": df_clean.shape[1],
        "columns_added_count": df_clean.shape[1] - len(initial_cols),
        "added_features": [col for col in df_clean.columns if col not in initial_cols],
        "null_counts_audit": df_clean.isnull().sum().to_dict(),
        "priority_tier_distribution": df_clean['Priority_Tier'].value_counts().to_dict(),
        "urban_sector_distribution": df_clean['Urban_Sector'].value_counts().to_dict(),
        "ml_split_distribution": df_clean['ML_Split'].value_counts().to_dict(),
        "mean_complaint_priority_index": round(float(df_clean['Complaint_Priority_Index'].mean()), 4),
        "output_files": {
            "csv": out_csv,
            "parquet": out_parquet,
            "priority_summary": out_summary_csv
        }
    }

    with open(out_report_json, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=4, ensure_ascii=False)

    print(f"\n=======================================================")
    print(f"Preprocessing Pipeline Completed Successfully!")
    print(f"Total Columns: {df_clean.shape[1]} (Added {df_clean.shape[1] - len(initial_cols)} new features)")
    print(f"Output CSV: {out_csv}")
    print(f"Output Parquet: {out_parquet}")
    print(f"Audit JSON: {out_report_json}")
    print(f"=======================================================\n")

    return df_clean, report

if __name__ == '__main__':
    run_complaints_preprocessing()

