import json
from pathlib import Path
import webbrowser

BASE_DIR = Path(__file__).resolve().parent
BANK_FILE = BASE_DIR / "data" / "question_bank.json"
PREVIEW_FILE = BASE_DIR / "preview.html"

def generate_preview():
    if not BANK_FILE.exists():
        print(f"Error: 找不到题库文件 {BANK_FILE}。请先运行 build_question_bank_from_csv.py")
        return

    data = json.loads(BANK_FILE.read_text(encoding="utf-8"))
    questions = data.get("questions", [])

    html_parts = [
        "<!DOCTYPE html>",
        "<html lang='zh-CN'>",
        "<head>",
        "<meta charset='UTF-8'>",
        "<title>题库前端查验 (预览)</title>",
        "<script>window.MathJax = { tex: { inlineMath: [['$', '$'], ['\\\\(', '\\\\)']] } };</script>",
        "<script id='MathJax-script' async src='https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js'></script>",
        "<style>",
        "body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: #f4f4f5; color: #3f3f46; margin: 0; padding: 20px; }",
        ".header { text-align: center; margin-bottom: 30px; }",
        ".header span { color: #10b981; font-weight: bold; }",
        ".card { background: #fff; border-radius: 8px; padding: 20px; margin-bottom: 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); border-left: 4px solid #3b82f6; }",
        ".q-header { display: flex; justify-content: space-between; margin-bottom: 12px; font-size: 0.9em; color: #6b7280; border-bottom: 1px solid #e5e7eb; padding-bottom: 8px; }",
        ".q-text { font-size: 1.1em; font-weight: 600; margin-bottom: 16px; color: #18181b; }",
        ".options { list-style: none; padding: 0; margin: 0 0 16px 0; }",
        ".opt-item { background: #f9fafb; padding: 8px 12px; border-radius: 4px; margin-bottom: 8px; border: 1px solid #e5e7eb; }",
        ".ans-box { background: #ecfdf5; border: 1px solid #a7f3d0; padding: 12px; border-radius: 4px; font-size: 0.95em; color: #065f46; display: flex; flex-direction: column; gap: 6px; }",
        ".ans-box .solution { color: #0f766e; border-top: 1px dashed #6ee7b7; padding-top: 8px; margin-top: 4px; }",
        ".tags { display: inline-block; background: #e0e7ff; color: #3730a3; padding: 2px 8px; border-radius: 12px; font-size: 0.85em; margin-left: 8px; }",
        "</style>",
        "</head>",
        "<body>",
        "<div class='header'>",
        f"<h2>题库数据查验预览</h2>",
        f"<p>当前题库共加载了 <span>{len(questions)}</span> 道题</p>",
        "</div>"
    ]

    for idx, q in enumerate(questions):
        q_id = q.get("id", f"N/A")
        mod = q.get("module", "")
        diff = q.get("difficulty", "")
        text = q.get("text", "")
        ans = ", ".join(q.get("answer", []))
        sol = q.get("solution", "无解析")
        tags = " ".join([f"<span class='tags'>{t}</span>" for t in q.get("tags", [])])

        html_parts.append("<div class='card'>")
        html_parts.append(f"<div class='q-header'>")
        html_parts.append(f"<div><strong>{idx + 1}. 题号：{q_id}</strong> | 模块：{mod} | 难度：{diff} </div>")
        html_parts.append(f"<div>{tags}</div>")
        html_parts.append("</div>")
        
        html_parts.append(f"<div class='q-text'>{text}</div>")
        
        html_parts.append("<ul class='options'>")
        opts = q.get("options", {})
        diags = q.get("diag", {})
        for letter in sorted(opts.keys()):
            o_text = opts[letter]
            diag_str = f" <span style='font-size: 0.8em; color: #ef4444; margin-left: 10px;'>(错因: {diags[letter]})</span>" if letter in diags and diags[letter] else ""
            if letter in q.get("answer", []):
                # 绿色高亮正确选项
                html_parts.append(f"<li class='opt-item' style='border-color: #34d399; background: #f0fdf4;'><strong>{letter}.</strong> {o_text} {diag_str}</li>")
            else:
                html_parts.append(f"<li class='opt-item'><strong>{letter}.</strong> {o_text} {diag_str}</li>")
        html_parts.append("</ul>")

        html_parts.append("<div class='ans-box'>")
        html_parts.append(f"<div><strong>👉 正确答案：</strong> {ans}</div>")
        if sol:
            html_parts.append(f"<div class='solution'><strong>📝 解析：</strong> <br>{sol}</div>")
        html_parts.append("</div>")

        html_parts.append("</div>")

    html_parts.append("</body></html>")

    PREVIEW_FILE.write_text("\n".join(html_parts), encoding="utf-8")
    print(f"✅ 查验页面已生成：{PREVIEW_FILE}")
    print("正在尝试为您在浏览器中打开...")
    webbrowser.open(f"file://{PREVIEW_FILE}")

if __name__ == "__main__":
    generate_preview()
