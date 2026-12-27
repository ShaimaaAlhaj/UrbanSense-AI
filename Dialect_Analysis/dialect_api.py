from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MODEL_PATH = r"C:\Users\Aya\UrbanSense-AI\Dialect_Analysis\marbertv2_intent_best"
tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH)
model = AutoModelForSequenceClassification.from_pretrained(MODEL_PATH)
model.eval()

class QueryRequest(BaseModel):
    text: str

@app.post("/predict")
def predict_intent(req: QueryRequest):
    inputs = tokenizer(req.text, return_tensors="pt", truncation=True, max_length=128)
    with torch.no_grad():
        logits = model(**inputs).logits
        probs = torch.softmax(logits, dim=-1)[0]
    pred_id = int(torch.argmax(probs).item())
    return {
        "text": req.text,
        "intent": model.config.id2label[pred_id],
        "confidence": round(float(probs[pred_id].item()), 4),
    }