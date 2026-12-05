---
name: draw-math-geometry-diagrams
description: Create precise SVG and PNG diagrams for Chinese middle-school plane geometry (including folding/reflection, rotation, perpendicular feet, bisectors, circles), function graphs (linear, quadratic parabola, inverse proportional hyperbola, curve-geometry combos), and simple solid geometry / three-view projections. Use for 几何图、折叠翻折、旋转、圆、函数图像、二次函数、反比例函数、立体图、三视图 and exam question figures, with zero-drift declarative curve-point binding, exact Euclidean isometries, and visual QA.
---

# Draw Math Geometry Diagrams

发布版本以 [VERSION](VERSION) 为唯一来源（当前本地增强版：`2.2.0-local`）。

为中学数学题绘制“数学正确、信息克制、视觉统一”的极简示意图。优先通过确定性声明式几何/函数引擎生成可编辑 SVG 并直出 PNG；严禁用生成式图片或手估像素坐标替代确定性几何作图。

> **无参考图纯文字盲画必读**：当任务仅给出题目文字、没有任何原图可供参考时，动笔前**必须先阅读** [纯文字题干盲画审题与几何建模 SOP](references/blind-text-to-diagram-sop.md)，严格执行“审题留白切分 → 标准教材朝向与旋向自洽 → 耦合约束算子反解与反特例选参 → 逐句回读验图”四步流程！

## 核心原则与两条防翻车硬铁律

把质量视为乘法：

`几何正确 × 点线/刚体零漂移 × 角可唯一表达 × 信息克制 × 视觉统一 × 逐图验收`

任何一项不合格都不得交付。在此之上，全流程死守**两条硬铁律**：

1. **铁律一（消灭函数点脱线）**：严禁手写 `<path d="M ... Q ...">` 贝塞尔控制点画抛物线/双曲线，严禁模型心算曲线上点的像素坐标后另画 `<circle>`！所有曲线上的顶点、截距、两函数交点与动点，一律在 `scripts/make_declarative_diagram.py` 中用 `from_vertex`、`from_curve_x_intercept`、`from_curve_y_intercept`、`on_curve`、`from_parabola_mirror`、`from_curve_intersect` 声明，使曲线路径与圆点共享同一个序列化节点（脱线误差严格 `0.000 px`）。
2. **铁律二（消灭折叠/旋转/垂直畸变）**：凡涉及图形翻折（轴对称）、旋转、垂足、角平分线、中垂线、直角或圆，一律锁死 `"equal_scale": true`，并用 `from_reflect`、`from_rotate`、`from_foot`、`from_angle_bisector_intersect` 等精确向量算子求点，严禁凭感觉手填 `C'`、`D'`、`E` 等对应点坐标！

---

## 题图类型路由与后端选择

先判断是否需要配图（纯代数求值默认不配图），再按下表路由到唯一匹配后端：

| 题图类型与典型场景 | 首选程序入口 | 规格与参考文档 |
| :--- | :--- | :--- |
| **学生函数图 & 函数+几何综合压轴题**<br>（一次函数、二次函数、反比例函数、多函数交点、抛物线动点 + 垂足/翻折/旋转） | `python scripts/make_declarative_diagram.py <spec.json> <out.svg> --png <out.png> --report <rep.json>` | [declarative-spec-format.md](references/declarative-spec-format.md)<br>[function-plotting-sop.md](references/function-plotting-sop.md)<br>模板：`assets/declarative-function-template.json` |
| **含折叠、旋转、垂足、平分线、圆的平面几何图**<br>（三角形/矩形折叠、手拉手旋转、圆的直径弦切与割线交点） | `python scripts/make_declarative_diagram.py <spec.json> <out.svg> --png <out.png> --report <rep.json>` | [declarative-spec-format.md](references/declarative-spec-format.md)<br>模板：`assets/declarative-folding-template.json` |
| **纯点线相交与多射线角图**<br>（相交线、平行线同位角/内错角，需强制校验每条入射半射线三字母口述覆盖 `angle_vertices`） | `python scripts/make_diagram.py <spec.json> <out.svg>`<br>再调用 `python scripts/render_svg_png.py <out.svg> <out.png>` | [spec-format.md](references/spec-format.md)<br>模板：`assets/base-spec.json` |
| **教师核验双面板函数图**<br>（顶点式二次函数与水平线双交点 + 极端大平移/过密点群需 100 位高精度与强制局部放大） | `python function-gate-v2/gate.py build ...` | [function-plotting-sop.md](references/function-plotting-sop.md)<br>[function-gate-v2/README.md](function-gate-v2/README.md) |
| **简单立体图与三视图**<br>（长方体、直四棱锥立体直观图及主/左/俯三视图） | `scripts/make_solid_views.py` 等三维投影脚本（严禁用二维平面脚本冒充三维） | [solid-three-view-sop.md](references/solid-three-view-sop.md)<br>[textbook-solid-style.md](references/textbook-solid-style.md) |

**不适合本 Skill 的任务**：未经建模遮挡验证的复杂曲面立体图、统计图表/数据可视化、动态几何动画、写实插画或带大量文字的信息图。

---

## 极简坐标系合同（解析几何 / 函数图必遵）

解析几何与函数题一旦需要配图，必须出现平面直角坐标系：$x$ 轴、$y$ 轴、原点 $O$ 和正方向箭头。

- **默认不画网格、逐单位刻度或逐单位线段**；只有题目要求精确描点、按刻度读数或依赖单位长度判断时，才通过 `"ticks"` 添加必要刻度与数值；
- 已知坐标与曲线必须使用同一坐标变换保持位置严格一致，不得让字母标签位置冒充点坐标；
- **严禁泄露答案**：未知交点坐标、待求顶点坐标或由解答推出的长度度数不得标进学生题图。

---

## 标准工作流

### 1. 冻结题意与数学关系

动笔写 JSON Spec 前先逐项列出：
- 独立自由基点（仅此类点允许写 `"xy"`）与所有从属点（必须映射到 `on_curve`、`from_reflect`、`from_rotate`、`from_foot`、`from_intersect` 等算子）；
- 曲线解析式、定义域或双曲线正负分支（`branches`）；
- 折叠题必须区分：**折前虚影原边**（`dashed: true, role: "original"`，原顶点设 `ghost: true`）、**折痕**（`role: "crease"`）与**折后实线边及浅色折片填充**（`polygons`）；
- 哪些关系是题干明确已知（可画标记），哪些是学生待求/待证结论（严禁提前标出）。

### 2. 区分已知与结论

涉及尺规作图时先读 [作图目的与标记选择](references/construction-purpose.md)：
- **已知垂直**：画直角标记（`right_angles` 绑定真实顶点与两边参考点，非 $90^\circ$ 自动报错）；
- **折叠产生的隐含直角或待证垂直**（例如将直角顶点 $C$ 折到斜边 $E$ 处，学生需自行推出 $\angle AED=90^\circ$）：只标原直角 $\angle C$，**绝不在 $E$ 处提前标直角号**；
- **要求学生作垂线或判断是否垂直**：题图不画垂线与直角标记；
- **明确要求答案解析图**：可补画辅助线与结论，但必须注明为答案图。

### 3. 通过角的口述门（平面点线角图）

- 多射线相交图必须先建立独立于答案角的中性点名骨架：每个角顶点的每条入射半射线上至少有一个可见点名，使任意基本角都能唯一口述为三字母角名（如 `∠BDE`）；
- 纯多射线题使用 `make_diagram.py` 的 `named_points` + `angle_vertices` 强制校验全角覆盖；
- 题干已用三字母角名指认的角，不得擅自添加未定义的数字角标 `1, 2`；**角弧默认不画**，仅在题面确有 `∠1, ∠2` 等编号且需消除角域歧义时按真实顶点与两边射线生成。

### 4. 控制可见元素（信息克制）

题图不是第二份题干。默认把比例式、面积条件、完整运算式和题目要求留在题干正文中：
- 紧跟题干时，点的坐标数值（如 `(-1, 0)`）默认不重复标在图上，只标斜体点名 `A`；
- 普通平面几何交点与多边形顶点默认只标斜体字母，不画黑圆点（`show_marker: false`）；函数坐标图上的关键点、动点或孤立点显式画统一尺寸的清晰圆点（`show_marker: true`）；
- 单条函数紧跟题干时可省略解析式标签；多条函数需区分时保留最短标识。

### 5. 纸面物理尺寸、字号与排版

- **默认纸面图宽**：普通平面几何图宽 `5–6 cm`，函数坐标图与综合压轴图宽 `6–7 cm`（指含留白的整幅画布宽度）；
- **默认纸面字号**：`11.5–12 pt`（`Times New Roman`，点名与数学字母斜体，数字、度数、括号与运算符正体；复合点名如 `E(C′)`、`C_1` 严禁因 `<tspan>` 字距缺陷发生重叠）；
- `make_declarative_diagram.py` 会根据 `"paper_width_cm"` 与 `"font_pt"` 自动按公式 `SVG字号 = font_pt × viewBox宽 × 2.54 ÷ (paper_width_cm × 72)` 换算字号、主线宽、虚线步长、圆点半径与直角号尺寸；若使用 `make_diagram.py`，必须在 `style.font_size` 中按同一公式显式填入换算值（不得沿用旧的 25px）。

### 6. 生成 SVG、PNG 与机器门禁回执

- **声明式几何 / 函数主路径**（一步生成 SVG + PNG + 校验报告）：
  ```powershell
  python "<skill-dir>/scripts/make_declarative_diagram.py" "<spec.json>" "<output.svg>" --png "<output.png>" --report "<report.json>"
  ```
  必须确认命令输出 `PASS | ... | curve_err=0.000000px` 且退出码为 `0`。

- **传统多射线几何 / 立体三视图单独转 PNG**（本地 Python PyMuPDF 直出，无需依赖外部 Node `sharp` 路径）：
  ```powershell
  python "<skill-dir>/scripts/render_svg_png.py" "<input.svg>" "<output.png>"
  ```
  （若当前环境已配置 `sharp`，也可兼容调用 `node scripts/render_svg_png.js <input.svg> <output.png>`。）

同时保留 `.svg`（无损编辑与矢量嵌入）与 `.png`（视觉验收与文档预览）。

### 7. 逐图视觉验收（必做！严禁跳过）

**脚本退出码 `0` 绝不代替看图！必须用文件读取工具实际打开渲染后的 `.png` 逐项目视检查：**

1. **函数贴合度**：所有声明在抛物线、双曲线、直线上的点是否肉眼稳稳穿过曲线中心，绝无半像素悬空或偏离；
2. **折叠与刚体直觉**：翻折前后的三角形/四边形是否肉眼严格全等，对应点连线是否肉眼垂直于折痕，直角标记是否真正呈 $90^\circ$ 正方形且紧贴两边；
3. **线条与符号渲染**：虚线（折前原边、对称轴、辅助线）是否清晰分明、两端有墨（未退化成浅灰实线），撇号 `C′`、复合标注 `E(C′)`、下标 `A_1` 是否清晰无缺字、无重叠；
4. **避障与归属**：字母是否压线、是否撞上直角号或圆弧、是否离邻点太近造成指代歧义、四周留白是否均衡且无裁切；
5. **教学合规**：未泄露待求结论，无多余网格刻度与题干废话。

一旦看图发现标签拥挤或归属不清，在规格中调整画布范围或设置 `label_offset_deg` 后**重新运行脚本出图并再次打开 PNG 复检**，严禁直接手改最终 SVG 坐标绕过门禁。

### 8. 交付说明

最终交付保存在目标项目目录（不留在临时目录），并简要汇报：
- 题号及 `.svg` / `.png` 保存路径、建议纸面插入宽度（cm）；
- 关键点采用的几何/函数算子与门禁实测误差（如 `curve_err = 0.000 px`、反射不变量残差）；
- 哪些结论为避免泄题未作标记，以及视觉终审确认结果。
