import os, glob, json
import pandas as pd

# البحث في المجلد الحالي وجميع المجلدات الفرعية داخله
matches = glob.glob("**/Urban_Pilot_Examples.csv", recursive=True)

if not matches:
    print("❌ لم يتم العثور على الملف في:", os.getcwd())
    exit()

target_file = matches[0]
print(f"📂 تم العثور على الملف في: {target_file}")

df = pd.read_csv(target_file, encoding="utf-8-sig")
errors = []

for idx, row in df.iterrows():
    rid = row["record_id"]
    query = str(row["user_query"])
    
    try:
        json.loads(str(row["expected_tool_arguments"]))
    except Exception as e:
        errors.append(f"{rid}: خطأ في JSON الخاص بـ expected_tool_arguments -> {e}")
        
    try:
        ents = json.loads(str(row["entities"]))
        for ent in ents:
            s, e = ent["start"], ent["end"]
            extracted = query[s:e]
            if extracted != ent["text"]:
                errors.append(
                    f"{rid}: عدم تطابق في الكيان '{ent['text']}'! النص الفعلي عند [{s}:{e}] هو '{extracted}'"
                )
    except Exception as e:
        errors.append(f"{rid}: خطأ في entities -> {e}")

if errors:
    print("⚠️ تم اكتشاف ملاحظات تحتاج تصحيح:")
    for err in errors:
        print(" -", err)
else:
    print("✅ جميع الـ 28 مثالاً سليمة من ناحية JSON ومواقع الكيانات!")
    df["annotation_status"] = "verified"
    df.to_csv(target_file, index=False, encoding="utf-8-sig")
    print("✅ تم تحديث الملف وحفظ الحالة كـ verified.")