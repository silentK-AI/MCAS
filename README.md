# 中学数学评估系统 MME

## 1) 命令行流程（离线生成文件）

```bash
python3 run_mme_pipeline.py
```

脚本会：
1. 从 `题目.docx` 解析 75 道题，生成题目字典；
2. 从 `题目性质.docx` 读取答案/能力标签/难度/错因并绑定题号；
3. 计算部分得分、`theta_raw` 与 Sigmoid 120 分制映射；
4. 生成报告页面 `output/diagnostic_report.html`。

## 2) 网页作答流程（推荐）

安装依赖：

```bash
pip3 install -r requirements.txt
```

启动服务：

```bash
python3 app.py
```

浏览器访问：

```text
http://127.0.0.1:5000
```

在页面中完成作答并提交后，将直接进入诊断报告页（含雷达图与错因分析）。
