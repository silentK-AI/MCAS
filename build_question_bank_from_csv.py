import csv
import json
from pathlib import Path
import sys

# ---------- IRT 参数自动估算 ----------

DIFF_RAW_MIN = 1.0
DIFF_RAW_MAX = 5.5


def normalize_difficulty(raw_b: float) -> float:
    """将原始难度 [1, 5.5] 归一化到 IRT 标准 [-3, 3]"""
    return (raw_b - DIFF_RAW_MIN) / (DIFF_RAW_MAX - DIFF_RAW_MIN) * 6 - 3


def estimate_discrimination(q: dict) -> float:
    """
    基于题目特征预设区分度 a（无真实作答数据时的启发式方法）
    - 错因标注丰富 → 区分度高（好题）
    - 跨标签题 → 综合性强，区分度较高
    - 难度极端 → 区分度通常较低
    """
    base_a = 1.0

    # 有效错因数
    n_diag = sum(1 for v in q.get("diag", {}).values() if v)
    if n_diag >= 3:
        base_a += 0.5
    elif n_diag >= 2:
        base_a += 0.3

    # 标签数（跨能力综合题）
    if len(q.get("tags", [])) >= 2:
        base_a += 0.2

    # 难度极端惩罚
    raw_diff = q.get("difficulty", 3.0)
    if raw_diff <= 1.0 or raw_diff >= 5.5:
        base_a -= 0.2

    return round(max(0.4, min(2.5, base_a)), 2)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CSV_FILE = BASE_DIR / "questions_master.csv"
OVERRIDE_F = BASE_DIR / "questions_override.json"
OUTPUT_BANK = DATA_DIR / "question_bank.json"

MODULE_LABELS = {
    "algebra": "代数",
    "geometry": "几何",
    "functions": "函数",
    "statistics": "统计与概率"
}

def load_overrides() -> dict:
    if not OVERRIDE_F.exists():
        return {}
    try:
        data = json.loads(OVERRIDE_F.read_text(encoding="utf-8"))
        if data and isinstance(next(iter(data.values())), str):
            return {}
        return data if isinstance(data, dict) else {}
    except Exception as e:
        print(f"Warning: Failed to load overrides from {OVERRIDE_F}: {e}")
        return {}

def build_from_csv():
    if not CSV_FILE.exists():
        print(f"Error: 找不到题目主表 {CSV_FILE}")
        sys.exit(1)
        
    overrides = load_overrides()
    questions = []
    
    with open(CSV_FILE, mode='r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            qid = row.get("id", "").strip()
            if not qid:
                continue
                
            mod_key = row.get("module_key", "algebra").strip()
            module_label = MODULE_LABELS.get(mod_key, mod_key)
            
            # 解析选项和错因
            options_dict = {}
            diag_dict = {}
            for opt in ["A", "B", "C", "D"]:
                opt_text = row.get(f"option_{opt}", "").strip()
                opt_diag = row.get(f"diag_{opt}", "").strip()
                if opt_text:
                    options_dict[opt] = opt_text
                if opt_diag:
                    diag_dict[opt] = opt_diag
                    
            # 解析答案，支持逗号分隔或无分隔符的字母，转为列表
            ans_raw = row.get("answer", "").strip().upper()
            ans_list = [c for c in ans_raw if c in "ABCD"]
            
            # 解析标签
            tags_raw = row.get("tags", "").strip()
            tags_list = [t.strip() for t in tags_raw.replace(";", ",").split(",") if t.strip()]
            
            # 基础数据
            question = {
                "id": qid,
                "module_key": mod_key,
                "module": module_label,
                "text": row.get("text", "").strip(),
                "options": options_dict,
                "answer": sorted(set(ans_list)),
                "difficulty": float(row.get("difficulty", 1.0) or 1.0),
                "tags": tags_list,
                "diag": diag_dict,
                "solution": row.get("solution", "").strip(),
            }

            # 计算 IRT 参数
            question["irt_b"] = round(normalize_difficulty(question["difficulty"]), 3)
            question["irt_a"] = estimate_discrimination(question)
            
            # 应用 override 补丁
            fix = overrides.get(qid, {})
            if isinstance(fix, dict):
                if isinstance(fix.get("text"), str):
                    question["text"] = fix["text"]
                if isinstance(fix.get("options"), list) and len(fix["options"]) >= 2:
                    question["options"] = {chr(65 + i): txt for i, txt in enumerate(fix["options"])}
                if isinstance(fix.get("options"), dict):
                    question["options"].update(fix["options"])
                if isinstance(fix.get("answer"), list):
                    question["answer"] = sorted(fix["answer"])
                if "difficulty" in fix:
                    try:
                        question["difficulty"] = float(fix["difficulty"])
                    except Exception:
                        pass
                if isinstance(fix.get("tags"), list):
                    question["tags"] = fix["tags"]
                if isinstance(fix.get("diag"), dict):
                    question["diag"] = fix["diag"]
                    
            questions.append(question)
            
    payload = {
        "meta": {
            "version": 3,
            "question_count": len(questions),
            "source": [str(CSV_FILE.name), str(OVERRIDE_F.name)],
            "note": "CSV workflow activated — IRT params auto-generated",
            "irt_config": {
                "diff_raw_range": [DIFF_RAW_MIN, DIFF_RAW_MAX],
                "irt_b_range": [-3, 3],
                "model": "2PL",
            },
        },
        "questions": questions,
    }
    
    DATA_DIR.mkdir(exist_ok=True)
    OUTPUT_BANK.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ 成功从 CSV 生成了终极题库：{OUTPUT_BANK}")
    print(f"📊 本次共录入 {len(questions)} 道题")

if __name__ == "__main__":
    build_from_csv()
