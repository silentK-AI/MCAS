import html
import json
import math
import random
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple
import xml.etree.ElementTree as ET

BASE_DIR = Path(__file__).resolve().parent
QUESTIONS_DOCX = BASE_DIR / "题目.docx"
PROPS_DOCX = BASE_DIR / "题目性质.docx"
OUTPUT_DIR = BASE_DIR / "output"

W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}


def read_docx_paragraphs(docx_path: Path) -> List[str]:
    with zipfile.ZipFile(docx_path) as zf:
        xml_data = zf.read("word/document.xml")
    root = ET.fromstring(xml_data)

    paragraphs: List[str] = []
    for p in root.findall(".//w:p", W_NS):
        texts = [t.text for t in p.findall(".//w:t", W_NS) if t.text]
        para = "".join(texts).strip()
        if para:
            para = re.sub(r"\s+", " ", para)
            paragraphs.append(para)
    return paragraphs


def parse_questions(docx_path: Path) -> Dict[str, Dict]:
    paragraphs = read_docx_paragraphs(docx_path)
    q_pattern = re.compile(r"^([A-Z]\d{2})\s*[：:]?\s*(.*)$")
    questions: Dict[str, Dict] = {}
    current_id = None

    for para in paragraphs:
        m = q_pattern.match(para)
        if m:
            qid, content = m.group(1), m.group(2).strip()
            current_id = qid
            questions[current_id] = {
                "id": current_id,
                "text": content,
                "source_paragraphs": [para],
            }
            continue

        if current_id is None:
            continue

        if para.startswith("模块 ") or "题目文本" in para:
            continue

        questions[current_id]["source_paragraphs"].append(para)

    for q in questions.values():
        merged = " ".join(q["source_paragraphs"])
        merged = re.sub(r"\s+", " ", merged)
        merged = re.sub(r"^[A-Z]\d{2}\s*[：:]\s*", "", merged)
        q["text"] = merged.strip()
        q.pop("source_paragraphs", None)

    return questions


def parse_properties(docx_path: Path) -> Dict[str, Dict]:
    paragraphs = read_docx_paragraphs(docx_path)
    raw = "\n".join(paragraphs)
    raw = html.unescape(raw)

    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("未能在题目性质文档中找到 JSON 数组")

    json_blob = raw[start : end + 1]

    try:
        data = json.loads(json_blob)
    except json.JSONDecodeError:
        repaired = re.sub(r"}\s*{", "},{", json_blob)
        repaired = re.sub(r",\s*]", "]", repaired)
        data = json.loads(repaired)

    mapping: Dict[str, Dict] = {}
    for item in data:
        qid = item["id"]
        mapping[qid] = {
            "answer": sorted(item.get("ans", [])),
            "difficulty": float(item.get("b", 1)),
            "tags": item.get("tags", []),
            "diag": item.get("diag", {}),
        }
    return mapping


def bind_question_bank(questions: Dict[str, Dict], props: Dict[str, Dict]) -> Dict[str, Dict]:
    merged = {}
    all_ids = sorted(set(questions.keys()) | set(props.keys()))
    for qid in all_ids:
        if qid not in questions:
            continue
        if qid not in props:
            continue
        merged[qid] = {
            "id": qid,
            "text": questions[qid]["text"],
            "answer": props[qid]["answer"],
            "difficulty": props[qid]["difficulty"],
            "tags": props[qid]["tags"],
            "diag": props[qid]["diag"],
        }
    return merged


def partial_credit(correct: Set[str], selected: Set[str]) -> float:
    if not correct:
        return 0.0
    tp = len(correct & selected)
    fp = len(selected - correct)
    score = (tp - fp) / len(correct)
    return max(0.0, min(1.0, score))


def sigmoid_map(theta_raw: float, k: float = 8.0, center: float = 0.5) -> float:
    s = 1 / (1 + math.exp(-k * (theta_raw - center)))
    return round(120 * s, 2)


def score_exam(question_bank: Dict[str, Dict], responses: Dict[str, List[str]]) -> Dict:
    total_weight = 0.0
    weighted_score = 0.0
    details = []
    tag_stat = defaultdict(lambda: {"hit": 0.0, "total": 0.0})
    error_counter = Counter()

    for qid, q in sorted(question_bank.items()):
        difficulty = q["difficulty"]
        total_weight += difficulty

        correct = set(q["answer"])
        selected = set(responses.get(qid, []))
        p = partial_credit(correct, selected)
        weighted_score += p * difficulty

        for tag in q["tags"]:
            tag_stat[tag]["hit"] += p * difficulty
            tag_stat[tag]["total"] += difficulty

        for option in (selected - correct):
            if option in q["diag"]:
                error_counter[q["diag"][option]] += 1

        details.append(
            {
                "id": qid,
                "correct": sorted(correct),
                "selected": sorted(selected),
                "partial": round(p, 4),
                "difficulty": difficulty,
            }
        )

    theta_raw = weighted_score / total_weight if total_weight else 0.0
    score_120 = sigmoid_map(theta_raw)

    radar = []
    for tag, stat in sorted(tag_stat.items()):
        rate = (stat["hit"] / stat["total"] * 100) if stat["total"] else 0.0
        radar.append({"tag": tag, "value": round(rate, 2)})

    return {
        "theta_raw": round(theta_raw, 6),
        "score_120": score_120,
        "details": details,
        "radar": radar,
        "error_causes": [{"cause": k, "count": v} for k, v in error_counter.most_common(12)],
    }


def generate_demo_responses(question_bank: Dict[str, Dict]) -> Dict[str, List[str]]:
    letters = ["A", "B", "C", "D"]
    demo = {}
    for qid, q in sorted(question_bank.items()):
        correct = set(q["answer"])
        selected = set()
        for c in correct:
            if random.random() < 0.75:
                selected.add(c)
        for l in letters:
            if l not in correct and random.random() < 0.2:
                selected.add(l)
        demo[qid] = sorted(selected)
    return demo


def render_report(score_result: Dict, out_path: Path) -> None:
    radar_indicators = [{"name": x["tag"], "max": 100} for x in score_result["radar"]]
    radar_values = [x["value"] for x in score_result["radar"]]

    error_items = "".join(
        f"<li><span>{item['cause']}</span><b>{item['count']} 次</b></li>"
        for item in score_result["error_causes"]
    ) or "<li><span>暂无明显错因</span><b>0 次</b></li>"

    html_content = f"""<!doctype html>
<html lang=\"zh-CN\">
<head>
  <meta charset=\"UTF-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\" />
  <title>MME 诊断报告</title>
  <script src=\"https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js\"></script>
  <style>
    :root {{
      --bg: #0f172a;
      --card: #111827cc;
      --line: #334155;
      --text: #e2e8f0;
      --sub: #94a3b8;
      --accent: #22d3ee;
      --accent2: #f59e0b;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--text);
      font-family: "LXGW WenKai", "PingFang SC", sans-serif;
      background: radial-gradient(circle at 20% 20%, #1e293b 0%, #0f172a 35%, #020617 100%);
      min-height: 100vh;
      padding: 28px;
    }}
    .wrap {{ max-width: 1100px; margin: 0 auto; display: grid; gap: 18px; }}
    .hero {{
      border: 1px solid var(--line);
      background: linear-gradient(120deg, #111827cc 0%, #0b1120cc 100%);
      border-radius: 18px;
      padding: 24px;
    }}
    .title {{ font-size: 28px; margin: 0 0 6px; letter-spacing: 1px; }}
    .score {{ font-size: 52px; color: var(--accent); font-weight: 700; margin: 10px 0; }}
    .sub {{ color: var(--sub); }}
    .grid {{ display: grid; grid-template-columns: 1.2fr 1fr; gap: 18px; }}
    .card {{
      border: 1px solid var(--line);
      background: var(--card);
      border-radius: 16px;
      padding: 16px;
      backdrop-filter: blur(6px);
    }}
    #radar {{ width: 100%; height: 420px; }}
    h3 {{ margin: 0 0 12px; color: var(--accent2); }}
    ul {{ margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; }}
    li {{ display: flex; justify-content: space-between; border-bottom: 1px dashed #334155; padding-bottom: 8px; }}
    .footer {{ color: var(--sub); font-size: 13px; }}
  </style>
</head>
<body>
  <div class=\"wrap\">
    <section class=\"hero\">
      <h1 class=\"title\">中学数学精准诊断报告</h1>
      <div class=\"score\">{score_result['score_120']} / 120</div>
      <p class=\"sub\">加权原始分 \(theta_{{raw}}\)：{score_result['theta_raw']}</p>
    </section>

    <section class=\"grid\">
      <div class=\"card\">
        <h3>能力雷达图</h3>
        <div id=\"radar\"></div>
      </div>
      <div class=\"card\">
        <h3>错因分析（高频）</h3>
        <ul>{error_items}</ul>
      </div>
    </section>

    <p class=\"footer\">说明：雷达图为各能力标签加权得分率（%）；错因为选错项触发的诊断逻辑统计。</p>
  </div>

  <script>
    const chart = echarts.init(document.getElementById('radar'));
    chart.setOption({{
      backgroundColor: 'transparent',
      tooltip: {{}},
      radar: {{
        indicator: {json.dumps(radar_indicators, ensure_ascii=False)},
        splitNumber: 5,
        axisName: {{ color: '#cbd5e1' }},
        splitLine: {{ lineStyle: {{ color: 'rgba(148,163,184,.35)' }} }},
        splitArea: {{ areaStyle: {{ color: ['rgba(30,41,59,.2)','rgba(30,41,59,.35)'] }} }},
        axisLine: {{ lineStyle: {{ color: 'rgba(56,189,248,.35)' }} }}
      }},
      series: [{{
        type: 'radar',
        data: [{{
          value: {json.dumps(radar_values, ensure_ascii=False)},
          name: '能力画像',
          areaStyle: {{ color: 'rgba(34,211,238,.28)' }},
          lineStyle: {{ color: '#22d3ee', width: 2 }},
          itemStyle: {{ color: '#f59e0b' }}
        }}]
      }}]
    }});
    window.addEventListener('resize', () => chart.resize());
  </script>
</body>
</html>
"""
    out_path.write_text(html_content, encoding="utf-8")


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)

    questions = parse_questions(QUESTIONS_DOCX)
    props = parse_properties(PROPS_DOCX)
    question_bank = bind_question_bank(questions, props)

    (OUTPUT_DIR / "questions_dict.json").write_text(
        json.dumps(questions, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUTPUT_DIR / "question_bank.json").write_text(
        json.dumps(question_bank, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    demo_responses = generate_demo_responses(question_bank)
    (OUTPUT_DIR / "demo_responses.json").write_text(
        json.dumps(demo_responses, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    result = score_exam(question_bank, demo_responses)
    (OUTPUT_DIR / "score_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    render_report(result, OUTPUT_DIR / "diagnostic_report.html")

    print(f"题目总数: {len(questions)}")
    print(f"绑定属性题目数: {len(question_bank)}")
    print(f"theta_raw: {result['theta_raw']}")
    print(f"120分制: {result['score_120']}")
    print(f"报告文件: {OUTPUT_DIR / 'diagnostic_report.html'}")


if __name__ == "__main__":
    random.seed(2026)
    main()
