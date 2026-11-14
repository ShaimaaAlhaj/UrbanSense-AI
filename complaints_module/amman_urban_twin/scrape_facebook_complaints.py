import urllib.request
from bs4 import BeautifulSoup
import re
import pandas as pd

headers = {'User-Agent': 'Mozilla/5.0'}

amman_areas = [
    'عمان', 'عمّان', 'الأمانة', 'صويلح', 'الجبيهة', 'طبربور', 'تلاع العلي', 
    'خلدا', 'عبدون', 'الشميساني', 'ماركا', 'المقابلين', 'القويسمة', 'سحاب', 
    'شفا بدران', 'أبو نصير', 'مرج الحمام', 'وادي السير', 'وسط البلد', 'الجاردنز', 
    'الاستقلال', 'شارع الأردن', 'الباص السريع', 'الصويفية', 'طريق المطار'
]

road_topics = [
    'حفر', 'حفريات', 'شارع', 'شوارع', 'أزمة', 'سير', 'مناهل', 'تصريف', 'أمطار', 
    'الباص السريع', 'زفتة', 'تعبيد', 'مطبات', 'هبوطات', 'تحويلات', 'إنارة', 'طريق'
]

def clean_text(text):
    text = re.sub(r'⏹\s*⏵\s*https?://\S+', '', str(text))
    text = re.sub(r'اضافة اعلان', '', text)
    return re.sub(r'\s+', ' ', text).strip()

def categorize(text):
    t = text.lower()
    if 'باص سريع' in t or 'الباص السريع' in t or 'نقل عام' in t:
        return 'الباص السريع والنقل العام'
    elif 'حفر' in t or 'حفريات' in t or 'انهيار' in t:
        return 'حفريات وبنية تحتية'
    elif 'زفتة' in t or 'تعبيد' in t or 'مطبات' in t:
        return 'شوارع وتعبيد وزفتة'
    elif 'أزمة' in t or 'سير' in t or 'تحويلات' in t or 'اشارة' in t:
        return 'أزمات سير وتحويلات مرورية'
    elif 'منهل' in t or 'مناهل' in t or 'تصريف' in t:
        return 'مناهل وشبكات تصريف'
    elif 'حر' in t or 'انقطاع المياه' in t or 'مياهنا' in t:
        return 'موجات الحر وتأثيرها على الخدمات الحضرية'
    return 'خدمات بلدية وبنية تحتية'

# Verify facebook complaints dataset
df = pd.read_csv('facebook_complaints.csv')
cat_col = 'Road_Issue_Category' if 'Road_Issue_Category' in df.columns else 'Category'
print(f"Loaded {len(df)} citizen Facebook complaints.")
print(df[cat_col].value_counts())
