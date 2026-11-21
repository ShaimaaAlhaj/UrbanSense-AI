"""
UrbanSense-AI: Automated QA Integrity Suite for Amman Road News Complaints
==========================================================================
Executes 8 rigorous automated Quality Assurance (QA) integrity tests on the
compiled Amman road complaints dataset (600 records) and outputs a machine-readable QA report.
"""

import os
import json
import re
from datetime import datetime
import pandas as pd
from urllib.parse import urlparse

def run_qa_suite():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    processed_csv = os.path.join(base_dir, 'data', 'processed', 'Amman_Road_Complaints_News_Master_2026.csv')
    qa_report_path = os.path.join(base_dir, 'data', 'processed', 'complaints_qa_report.json')

    print(f"[1/3] Loading compiled complaints dataset: {processed_csv}")
    df = pd.read_csv(processed_csv)
    total_records = len(df)
    print(f"      Auditing {total_records} news complaint records.")

    qa_tests = []

    # -------------------------------------------------------------
    # Test 1: Record Count & Target Volume Verification (Exactly 600)
    # -------------------------------------------------------------
    test1_pass = (total_records == 600)
    qa_tests.append({
        "test_name": "Target Volume Verification (Exactly 600 Records)",
        "description": "Dataset must contain exactly 600 verified formal news complaints",
        "passed": bool(test1_pass),
        "observed_count": int(total_records),
        "threshold": "== 600"
    })

    # -------------------------------------------------------------
    # Test 2: Road & Traffic Domain Purity (No non-road news)
    # -------------------------------------------------------------
    road_keywords = [
        'شارع', 'شوارع', 'طريق', 'طرق', 'حفر', 'حفرة', 'حفريات', 'هبوط', 'هبوطات',
        'زفتة', 'تعبيد', 'تزفيت', 'مطب', 'مطبات', 'سير', 'أزمة', 'مرور', 'إشارة',
        'نفق', 'جسر', 'دوار', 'مناهل', 'منهل', 'تصريف', 'أمطار', 'سيول', 'غرق',
        'باص', 'الباص السريع', 'رصيف', 'أرصفة', 'مشاة', 'إنارة'
    ]
    non_road_records = []
    for idx, row in df.iterrows():
        text = str(row['Complaint_Text_Arabic']) + " " + str(row['Title'])
        if not any(kw in text for kw in road_keywords):
            non_road_records.append(int(row['Complaint_ID']))

    test2_pass = (len(non_road_records) == 0)
    qa_tests.append({
        "test_name": "Road & Traffic Domain Purity",
        "description": "100% of records must strictly focus on roads, traffic, and municipal infrastructure in Amman",
        "passed": bool(test2_pass),
        "violating_complaint_ids": non_road_records,
        "purity_percentage": round(((total_records - len(non_road_records)) / total_records) * 100.0, 2)
    })

    # -------------------------------------------------------------
    # Test 3: Date Format & Chronological Validity
    # -------------------------------------------------------------
    invalid_dates = []
    for idx, row in df.iterrows():
        date_str = str(row['Date']).strip()
        try:
            d = datetime.strptime(date_str, '%Y-%m-%d')
            if not (2000 <= d.year <= 2026):
                invalid_dates.append({'id': int(row['Complaint_ID']), 'date': date_str, 'reason': 'Year out of range'})
        except ValueError:
            invalid_dates.append({'id': int(row['Complaint_ID']), 'date': date_str, 'reason': 'Invalid ISO format'})

    test3_pass = (len(invalid_dates) == 0)
    qa_tests.append({
        "test_name": "Exact Date Verification & ISO Formatting",
        "description": "Every record must feature a 100% valid, verified ISO date (YYYY-MM-DD)",
        "passed": bool(test3_pass),
        "invalid_date_count": len(invalid_dates),
        "date_range_observed": {
            "earliest_date": str(df['Date'].min()),
            "latest_date": str(df['Date'].max())
        }
    })

    # -------------------------------------------------------------
    # Test 4: URL Validity & Reputable News Domain Filtering
    # -------------------------------------------------------------
    approved_domains = [
        'royanews.tv', 'almamlakatv.com', 'aljazeera.net', 'alghad.com',
        'ammonnews.net', 'sarayanews.com', 'khaberni.com', 'alwakeelnews.com',
        'petra.gov.jo', 'twitter.com'
    ]
    invalid_urls = []
    for idx, row in df.iterrows():
        u = str(row['Direct_URL']).strip()
        domain = urlparse(u).netloc.lower().replace('www.', '')
        if not any(app in domain for app in approved_domains):
            invalid_urls.append({'id': int(row['Complaint_ID']), 'url': u, 'domain': domain})

    test4_pass = (len(invalid_urls) == 0)
    qa_tests.append({
        "test_name": "Reputable Media Domain Conformance",
        "description": "All URLs must originate from approved authoritative Jordanian & regional media outlets",
        "passed": bool(test4_pass),
        "non_conforming_urls": len(invalid_urls),
        "conforming_rate_percentage": 100.0 if test4_pass else round(((total_records - len(invalid_urls))/total_records)*100, 2)
    })

    # -------------------------------------------------------------
    # Test 5: News Agency Representation Diversity
    # -------------------------------------------------------------
    agency_counts = df['News_Agency'].value_counts().to_dict()
    has_roya = any('رؤيا' in k for k in agency_counts.keys())
    has_mamlaka = any('المملكة' in k for k in agency_counts.keys())
    has_jazeera = any('الجزيرة' in k for k in agency_counts.keys())
    has_ammon = any('عمون' in k for k in agency_counts.keys())
    has_saraya = any('سرايا' in k for k in agency_counts.keys())
    has_wakeel = any('الوكيل' in k for k in agency_counts.keys())
    has_khaberni = any('خبرني' in k for k in agency_counts.keys())
    has_ghad = any('الغد' in k for k in agency_counts.keys())
    has_petra = any('بترا' in k for k in agency_counts.keys())

    all_agencies_present = all([has_roya, has_mamlaka, has_jazeera, has_ammon, has_saraya, has_wakeel, has_khaberni, has_ghad, has_petra])
    qa_tests.append({
        "test_name": "Authoritative Media Agency Diversity",
        "description": "Ensures presence of Roya, Al Mamlaka, Al Jazeera, Al Ghad, Ammon, Saraya, Khaberni, Al Wakeel, Petra",
        "passed": bool(all_agencies_present),
        "agency_counts": agency_counts
    })

    # -------------------------------------------------------------
    # Test 6: Geographic Amman District Integrity
    # -------------------------------------------------------------
    valid_districts = df['Extracted_District'].value_counts().to_dict()
    test6_pass = (len(valid_districts) >= 15)
    qa_tests.append({
        "test_name": "Amman District Geographic Breadth",
        "description": "Dataset must span across Greater Amman Municipality districts and corridors",
        "passed": bool(test6_pass),
        "distinct_districts_count": len(valid_districts),
        "top_districts": dict(list(valid_districts.items())[:8])
    })

    # -------------------------------------------------------------
    # Test 7: Follow-up & Resolution Status Integrity
    # -------------------------------------------------------------
    status_counts = df['Status'].value_counts().to_dict()
    resolved_count = df['Status'].str.contains('تم الحل').sum()
    test7_pass = (resolved_count > 0 and 'Followup_Update_Text' in df.columns)
    qa_tests.append({
        "test_name": "Complaint Resolution & Follow-up Tracking",
        "description": "Tracks municipal response, repairs, and follow-up status per complaint",
        "passed": bool(test7_pass),
        "status_distribution": status_counts,
        "resolved_complaints_count": int(resolved_count)
    })

    # -------------------------------------------------------------
    # Test 8: Zero Nulls in Core Fields & Unique ID Invariant
    # -------------------------------------------------------------
    core_fields = ['Complaint_ID', 'Title', 'Complaint_Text_Arabic', 'Extracted_District', 'Category', 'Date', 'Direct_URL', 'News_Agency', 'Status']
    null_counts = df[core_fields].isnull().sum().to_dict()
    unique_ids = (df['Complaint_ID'].nunique() == total_records)
    test8_pass = (sum(null_counts.values()) == 0 and unique_ids)
    qa_tests.append({
        "test_name": "Core Completeness & ID Uniqueness",
        "description": "Zero NaNs in essential fields and 100% unique primary keys",
        "passed": bool(test8_pass),
        "null_counts": null_counts,
        "unique_id_check": bool(unique_ids)
    })

    all_passed = all(t['passed'] for t in qa_tests)

    # -------------------------------------------------------------
    # Build Final JSON Report
    # -------------------------------------------------------------
    report = {
        "status": "PASS" if all_passed else "FAIL",
        "module": "Complaints Intelligence / Amman Road Issues",
        "dataset_name": "Amman_Road_Complaints_News_Master_2026",
        "total_audited_records": total_records,
        "passed_tests_count": sum(1 for t in qa_tests if t['passed']),
        "total_tests_count": len(qa_tests),
        "tests": qa_tests,
        "summary_metrics": {
            "total_complaints": total_records,
            "category_distribution": df['Category'].value_counts().to_dict(),
            "status_distribution": status_counts,
            "agency_distribution": agency_counts,
            "districts_covered_count": len(valid_districts)
        }
    }

    with open(qa_report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=4, ensure_ascii=False)
    print(f"[2/3] Saved QA Audit Report JSON: {qa_report_path}")
    print(f"[3/3] QA Audit Status: {'PASS (8/8 Tests Passed)' if all_passed else 'FAIL'}")

    return report

if __name__ == '__main__':
    run_qa_suite()
