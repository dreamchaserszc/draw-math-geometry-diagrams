# 函数图：精确计算、点线对齐与可读性验收

用于函数坐标题图（一次函数、二次函数、反比例函数及“函数+几何翻折/垂足/旋转”综合题），以及极端参数近邻点的教师核验图。普通平面几何与立体图按主 Skill 路由。

## 1. 先按用途和构造选后端

| 任务场景 | 首选后端与边界 |
|---|---|
| **学生题图 / 试卷作业讲义配图**（一次函数、二次函数、反比例函数、两函数交点、抛物线动点、函数+垂足/翻折/旋转/圆综合压轴题） | **首选** `scripts/make_declarative_diagram.py`（规格见 [declarative-spec-format.md](declarative-spec-format.md)，模板见 `assets/declarative-function-template.json`）。所有曲线特征点由方程直接求值并焊入 `<path>` 实际序列化节点（脱线误差严格 `0.000 px`），刚体变换锁死 `equal_scale: true`，默认极简黑白学生卷版式（宽 `6–7 cm`、字号 `11.5–12 pt`），支持直出 PNG 与门禁回执 |
| **教师核验图**（顶点式二次函数与水平线双交点 + 极端大平移或过密点群需自动双面板局部放大） | 使用 [v2](../function-gate-v2/README.md) 的 `gate.py`。支持 `f(x)=a(x-h)^2+k`、`l:y=k+a*d^2`（`a≠0, d>0`），执行 100/160 位 Decimal 收敛复算与 `<3mm` 强制局部图；采用教师核验版式（默认整图 `270 mm`），**不得直接当作学生卷成品** |
| **历史 v1 规格兼容** | 阅读 [v1](../function-gate/README.md)，仅用于维护旧规格；新建学生函数图一律改用 `make_declarative_diagram.py` |

> **严禁裸写函数 SVG**：任何情况下都不得手写 `<path d="M ... Q ...">` 贝塞尔控制点拟合抛物线/双曲线，也不得手算曲线上点的像素坐标后另画 `<circle>`！

## 2. 从原题冻结数学输入

- 从属点必须由程序按方程、交点、镜像、垂足或反射关系计算，**严禁模型心算坐标后填入 `"xy"`**。
- 二次函数顶点用 `"from_vertex"`，$x/y$ 轴交点用 `"from_curve_x_intercept"` / `"from_curve_y_intercept"`，抛物线上动点用 `"on_curve"`，对称点用 `"from_parabola_mirror"`，两函数交点用 `"from_curve_intersect"`（自动同时焊入两条曲线路径）。
- 反比例函数 $y=k/x$ 必须用 `"branches"` 分成负半轴与正半轴两支，严禁跨 $x=0$ 连成折线。
- 若遇到极端大平移或两点纸面间距 `< 2.0 mm` 触发 `make_declarative_diagram.py` 可读性门禁拒绝：教师核验改走 `function-gate-v2` 双面板局部图；学生示意图若参数为自由动点，调整至清晰可辨的合法位置，若参数由原题锁死则必须显式补充局部放大图并注明尺度。

## 3. 实际调用程序与门禁核验

### 3.1 学生函数图与函数几何综合题（常规主路径）

```powershell
python "<skill-dir>/scripts/make_declarative_diagram.py" "<spec.json>" "<out.svg>" --png "<out.png>" --report "<report.json>"
```

程序内置三重硬门禁（任一失败直接 `REJECTED` 退出非 0）：
1. `max_curve_incidence_error_px <= 1e-6`（曲线特征点与 `<path>` 顶点完全同源，零脱线）；
2. `max_invariant_residual <= 1e-4`（垂足垂直、翻折等距垂直平分、旋转等径、已知角与直角精确成立，且强制 `equal_scale: true`）；
3. `min_point_separation_mm >= 2.0` 且 `label_collision_fallbacks == 0`（关键点不糊成一团，字母不压线、不越界、不误归属到邻点）。

### 3.2 极端参数教师双面板核验图（`function-gate-v2`）

```powershell
& $pythonExe '<skill-dir>/function-gate-v2/gate.py' build --spec '<specs.json>' --contracts '<contracts-dir>' --out '<output-dir>' --node $nodeExe --node-modules $nodeModules
& $pythonExe '<skill-dir>/function-gate-v2/gate.py' verify --run '<accepted-run>'
```

## 4. 分开记录机器检查与视觉终审

1. **数学与门禁回执**：核对 `report.json`（或 `delivery.json`）中的函数解析式、定义域分支、点坐标与 `0.000 px` 贴合误差；严禁生成后手工拖动 SVG 中的点或曲线再沿用旧回执。
2. **真实 PNG 视觉验收**：必须用读图工具实际打开生成的 `.png` 检查：
   - 点是否稳稳骑在抛物线/双曲线/直线上；
   - 坐标轴正方向箭头、原点 $O$、虚线对称轴或折痕是否清晰；
   - 字母斜体/数字正体、下标或撇号（如 $B', C_1$）是否清晰无重叠；
   - 是否遵守学生卷信息克制原则（默认无网格、无多余刻度、不泄露待求坐标与答案数值）。
