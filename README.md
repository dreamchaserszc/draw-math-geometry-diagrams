# Draw Math Geometry Diagrams

面向中文初中数学试题与讲义的确定性声明式几何 / 函数 / 立体三视图作图 Agent Skill（当前版本：`2.3.0-unified`）。

## 核心特性

- **零漂移函数点绑定**：抛物线、双曲线、一次函数上的顶点、截距、交点与动点全部通过声明式算子求解，与曲线路径共享节点，彻底消灭点线脱线。
- **精确欧氏刚体变换**：翻折（轴对称）、旋转、垂足、角平分线、中垂线与圆的几何关系均由精确向量算子计算，强制锁定 `equal_scale: true`。
- **教学合规与视觉统一**：极简坐标系合同、不泄露待求结论、按纸面物理宽度自动换算字号与线宽，支持 SVG 与 PNG 双出及自动化门禁校验。
- **多后端覆盖**：
  - `scripts/make_declarative_diagram.py`：声明式平面几何（折叠/旋转/圆）与函数综合图主引擎
  - `scripts/make_diagram.py`：纯点线相交与多射线角图（带 `angle_vertices` 全角口述覆盖校验）
  - `function-gate-v2/`：教师核验双面板高精度函数图
  - `scripts/make_solid_views.py` 等：简单立体直观图与三视图投影脚本

## 目录结构

```text
draw-math-geometry-diagrams/
├── SKILL.md                  # Skill 主规范与工作流说明
├── VERSION                   # 版本号（2.3.0-unified）
├── package.json              # 可选 Node sharp 渲染依赖配置
├── agents/                   # Agent 配置元数据（openai.yaml）
├── assets/                   # 声明式几何/函数与基础 JSON 模板
├── function-gate/            # 函数图校验引擎 v1
├── function-gate-v2/         # 函数图高精度校验引擎 v2
├── references/               # 盲画审题、函数作图、立体三视图与规格文档
└── scripts/                  # 核心作图、SVG→PNG 渲染与单元测试脚本
```

## 快速开始

### 安装为 Agent Skill

将本仓库克隆到你的 Agent skills 目录即可使用，例如：

```bash
# Antigravity / Gemini
git clone https://github.com/dreamchaserszc/draw-math-geometry-diagrams.git ~/.gemini/config/skills/draw-math-geometry-diagrams

# 或 Codex / 通用 .agents 目录
git clone https://github.com/dreamchaserszc/draw-math-geometry-diagrams.git ~/.agents/skills/draw-math-geometry-diagrams
```

### 命令行运行示例

```bash
# 声明式几何 / 函数主引擎（一步生成 SVG + PNG + 校验报告）
python scripts/make_declarative_diagram.py assets/declarative-folding-template.json out.svg --png out.png --report report.json

# 单独将 SVG 渲染为 PNG（需安装 PyMuPDF / fitz）
python scripts/render_svg_png.py out.svg out.png
```

详细作图规范、JSON Schema 与视觉验收 SOP 请参阅 [SKILL.md](SKILL.md) 及 `references/` 目录下的参考文档。
