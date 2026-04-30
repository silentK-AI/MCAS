import json
import csv
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BANK_FILE = BASE_DIR / "data" / "question_bank.json"
CSV_FILE = BASE_DIR / "questions_master.csv"

def export_to_csv():
    # Load original merged bank
    data = json.loads(BANK_FILE.read_text(encoding="utf-8"))
    questions = data.get("questions", [])
    
    headers = [
        "id", "module_key", "tags", "difficulty", "text",
        "option_A", "diag_A", "option_B", "diag_B",
        "option_C", "diag_C", "option_D", "diag_D",
        "answer", "solution"
    ]
    
    with open(CSV_FILE, mode='w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=headers)
        writer.writeheader()
        
        for q in questions:
            opts = q.get("options", {})
            diags = q.get("diag", {})
            
            row = {
                "id": q.get("id", ""),
                "module_key": q.get("module_key", ""),
                "tags": ";".join(q.get("tags", [])),
                "difficulty": q.get("difficulty", 1.0),
                "text": q.get("text", ""),
                "option_A": opts.get("A", ""),
                "diag_A": diags.get("A", ""),
                "option_B": opts.get("B", ""),
                "diag_B": diags.get("B", ""),
                "option_C": opts.get("C", ""),
                "diag_C": diags.get("C", ""),
                "option_D": opts.get("D", ""),
                "diag_D": diags.get("D", ""),
                "answer": "".join(q.get("answer", [])),
                "solution": q.get("solution", "")
            }
            writer.writerow(row)
            
    print(f"成功将 {len(questions)} 道旧题目导出至 {CSV_FILE} ！")

if __name__ == "__main__":
    export_to_csv()
