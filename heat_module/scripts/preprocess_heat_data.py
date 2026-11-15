
#UrbanSense-AI: Urban Heat Preprocessing Pipeline


import os
import json
import numpy as np
import pandas as pd

def run_preprocessing():
    # File paths
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    raw_path = os.path.join(base_dir, 'data', 'Amman_Heat_Master_Dataset_2026.csv')
    processed_dir = os.path.join(base_dir, 'data', 'processed')
    os.makedirs(processed_dir, exist_ok=True)

    full_parquet_path = os.path.join(processed_dir, 'Amman_Heat_Preprocessed_2026.parquet')
    full_csv_path = os.path.join(processed_dir, 'Amman_Heat_Preprocessed_2026.csv')
    summary_csv_path = os.path.join(processed_dir, 'Amman_Heat_Priority_Summary.csv')
    report_json_path = os.path.join(processed_dir, 'preprocessing_report.json')

    print(f"[1/6] Loading raw data from: {raw_path}")
    df = pd.read_csv(raw_path)
    total_cells = len(df)
    print(f"      Loaded {total_cells:,} rows and {df.shape[1]} columns.")

    # Step 2: Population Cleaning & Imputation Policy
    print("[2/6] Cleaning population and handling 585 NoData cells...")
    
    # 585 cells have NoData in WorldPop (confirmed uninhabited open lands, wadis, desert edges)
    # We create a clear boolean flag and fill numeric columns with 0.0 to prevent NaN propagation
    df['is_residential_populated'] = df['population_count_2025_whole_cell'].notnull() & (df['population_count_2025_whole_cell'] > 0)
    
    # Clean population count and density
    df['population_count_clean'] = df['population_count_2025_study_area_approx'].fillna(0.0)
    df['population_density_clean'] = df['population_density_2025_per_km2_whole_cell'].fillna(0.0)

    # Simplified status label for practical use
    def categorize_pop_status(row):
        if row['worldpop_data_status_2025'] == 'NO_DATA':
            return 'Uninhabited_Open_Land'
        elif row['population_count_clean'] == 0:
            return 'Zero_Population_Mapped'
        else:
            return 'Inhabited_Residential'

    df['settlement_category'] = df.apply(categorize_pop_status, axis=1)

    # ----------------------------------------------------
    # Step 3: Surface Fraction Consistency Normalization
    # ----------------------------------------------------
    print("[3/6] Normalizing surface cover fractions...")
    # Fix the 109 cells where independent satellite products sum to > 1.0
    surface_sum = df['built_up_fraction'] + df['tree_fraction'] + df['bare_fraction']
    overlap_mask = surface_sum > 1.0
    overlap_count = int(overlap_mask.sum())
    
    # Proportional scaling for overlapping cells
    df['built_up_fraction_normalized'] = df['built_up_fraction'].copy()
    df['tree_fraction_normalized'] = df['tree_fraction'].copy()
    df['bare_fraction_normalized'] = df['bare_fraction'].copy()

    df.loc[overlap_mask, 'built_up_fraction_normalized'] = (
        df.loc[overlap_mask, 'built_up_fraction'] / surface_sum[overlap_mask]
    )
    df.loc[overlap_mask, 'tree_fraction_normalized'] = (
        df.loc[overlap_mask, 'tree_fraction'] / surface_sum[overlap_mask]
    )
    df.loc[overlap_mask, 'bare_fraction_normalized'] = (
        df.loc[overlap_mask, 'bare_fraction'] / surface_sum[overlap_mask]
    )

    # ----------------------------------------------------
    # Step 4: Multi-Criteria Heat Priority Index (HPI)
    # ----------------------------------------------------
    print("[4/6] Computing Heat Priority Index (HPI)...")

    # A) Hazard Component (H): Land Surface Temperature (LST)
    # Scaled 0 to 1
    lst_min = df['lst_c'].min()
    lst_max = df['lst_c'].max()
    df['hazard_score'] = (df['lst_c'] - lst_min) / (lst_max - lst_min)

    # B) Exposure Component (E): Log-scaled Population Density
    # Log10 transformation prevents dense downtown cells from distorting the distribution
    log_pop = np.log10(1.0 + df['population_density_clean'])
    max_log_pop = log_pop.max()
    df['exposure_score'] = log_pop / (max_log_pop if max_log_pop > 0 else 1.0)

    # C) Sensitivity Component (S): Vulnerable Facilities (Schools & Healthcare)
    # Weight schools and clinics equally
    raw_sensitivity = (
        0.5 * df['osm_school_records_count_2026'] +
        0.5 * df['osm_health_facility_records_count_2026']
    )
    max_sens = raw_sensitivity.max()
    df['sensitivity_score'] = raw_sensitivity / (max_sens if max_sens > 0 else 1.0)

    # D) Adaptive Capacity Deficit (V): Lack of Tree Canopy / Greenery
    # Cells with 0 trees get deficit = 1.0; cells with 100% trees get deficit = 0.0
    df['tree_deficit_score'] = 1.0 - df['tree_fraction_normalized']

    # Weights:
    # 35% Heat Hazard + 30% Population Exposure + 20% Sensitive Facilities + 15% Tree Canopy Deficit
    w_h, w_e, w_s, w_v = 0.35, 0.30, 0.20, 0.15

    raw_hpi = (
        w_h * df['hazard_score'] +
        w_e * df['exposure_score'] +
        w_s * df['sensitivity_score'] +
        w_v * df['tree_deficit_score']
    )
    # Scale to 0-100
    df['heat_priority_score'] = (raw_hpi * 100.0).round(2)

    # Priority Tier Classification (Percentile based on populated cells)
    populated_scores = df.loc[df['is_residential_populated'], 'heat_priority_score']
    p90 = populated_scores.quantile(0.90)
    p70 = populated_scores.quantile(0.70)
    p40 = populated_scores.quantile(0.40)
    p15 = populated_scores.quantile(0.15)

    def assign_priority_tier(row):
        if not row['is_residential_populated']:
            return 'Uninhabited_Open_Land'
        score = row['heat_priority_score']
        if score >= p90:
            return 'Critical'
        elif score >= p70:
            return 'High'
        elif score >= p40:
            return 'Moderate'
        elif score >= p15:
            return 'Low'
        else:
            return 'Very_Low'

    df['priority_tier'] = df.apply(assign_priority_tier, axis=1)

    # Arabic label for display
    arabic_tier_map = {
        'Critical': 'أولوية قصوى (حرج)',
        'High': 'أولوية مرتفعة',
        'Moderate': 'أولوية متوسطة',
        'Low': 'أولوية منخفضة',
        'Very_Low': 'أولوية منخفضة جداً',
        'Uninhabited_Open_Land': 'أراضٍ مفتوحة غير مأهولة'
    }
    df['priority_tier_ar'] = df['priority_tier'].map(arabic_tier_map)

    # ----------------------------------------------------
    # Step 5: Export Full and Optimized Datasets
    # ----------------------------------------------------
    print("[5/6] Exporting preprocessed datasets...")
    # 1. Parquet (high-speed, compact)
    df.to_parquet(full_parquet_path, index=False)
    parquet_size_mb = os.path.getsize(full_parquet_path) / (1024 * 1024)
    print(f"      Saved full Parquet: {full_parquet_path} ({parquet_size_mb:.2f} MB)")

    # 2. Full CSV
    df.to_csv(full_csv_path, index=False)
    csv_size_mb = os.path.getsize(full_csv_path) / (1024 * 1024)
    print(f"      Saved full CSV: {full_csv_path} ({csv_size_mb:.2f} MB)")

    # 3. Lightweight Summary CSV for Web Dashboard
    summary_cols = [
        'cell_id', 'latitude', 'longitude', 'x_utm', 'y_utm',
        'lst_c', 'elevation_m',
        'population_count_clean', 'population_density_clean',
        'tree_fraction_normalized', 'built_up_fraction_normalized',
        'osm_school_records_count_2026', 'osm_health_facility_records_count_2026',
        'hazard_score', 'exposure_score', 'sensitivity_score', 'tree_deficit_score',
        'heat_priority_score', 'priority_tier', 'priority_tier_ar', 'settlement_category'
    ]
    df_summary = df[summary_cols].copy()
    # Round float columns for smaller payload size
    for col in ['hazard_score', 'exposure_score', 'sensitivity_score', 'tree_deficit_score']:
        df_summary[col] = df_summary[col].round(4)
    for col in ['tree_fraction_normalized', 'built_up_fraction_normalized']:
        df_summary[col] = df_summary[col].round(3)
    df_summary['population_count_clean'] = df_summary['population_count_clean'].round(1)
    df_summary['population_density_clean'] = df_summary['population_density_clean'].round(1)
    df_summary['lst_c'] = df_summary['lst_c'].round(2)
    df_summary['elevation_m'] = df_summary['elevation_m'].round(1)

    df_summary.to_csv(summary_csv_path, index=False)
    summary_size_mb = os.path.getsize(summary_csv_path) / (1024 * 1024)
    print(f"      Saved Dashboard Summary CSV: {summary_csv_path} ({summary_size_mb:.2f} MB)")

    # ----------------------------------------------------
    # Step 6: Generate QA Report
    # ----------------------------------------------------
    print("[6/6] Generating Preprocessing QA Report...")
    tier_counts = df['priority_tier'].value_counts().to_dict()
    report = {
        "status": "SUCCESS",
        "dataset_name": "Amman_Heat_Preprocessed_2026",
        "total_cells": total_cells,
        "original_file_intact": True,
        "original_file_path": raw_path,
        "processed_files": {
            "full_parquet": full_parquet_path,
            "full_csv": full_csv_path,
            "dashboard_summary_csv": summary_csv_path
        },
        "file_sizes_mb": {
            "full_parquet": round(parquet_size_mb, 2),
            "full_csv": round(csv_size_mb, 2),
            "dashboard_summary_csv": round(summary_size_mb, 2)
        },
        "population_handling": {
            "total_uninhabited_nodata_cells": int((~df['is_residential_populated']).sum()),
            "imputed_value": 0.0,
            "settlement_breakdown": df['settlement_category'].value_counts().to_dict()
        },
        "surface_overlap_fixes": {
            "cells_adjusted": overlap_count
        },
        "heat_priority_tiers": tier_counts,
        "priority_thresholds": {
            "p90_critical": round(float(p90), 2),
            "p70_high": round(float(p70), 2),
            "p40_moderate": round(float(p40), 2),
            "p15_low": round(float(p15), 2)
        },
        "hpi_weights": {
            "heat_hazard": w_h,
            "population_exposure": w_e,
            "facility_sensitivity": w_s,
            "tree_deficit": w_v
        }
    }

    with open(report_json_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=4, ensure_ascii=False)
    print(f"      Saved QA Report: {report_json_path}")
    print("\n[SUCCESS] Preprocessing completed successfully!")

if __name__ == '__main__':
    run_preprocessing()

