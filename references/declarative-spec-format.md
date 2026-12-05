# Declarative Geometry & Function Specification (`make_declarative_diagram.py`)

`scripts/make_declarative_diagram.py` 读取声明式 UTF-8 JSON 规格文件，自动求解方程与平面刚体变换，直接生成**零脱线、零畸变、渲染器安全**的 SVG 与 PNG。

## 1. 一条命令生成 SVG + PNG + 门禁回执

```powershell
python "<skill-dir>/scripts/make_declarative_diagram.py" spec.json out.svg --png out.png --report report.json
```

退出码非 `0`（输出 `REJECTED: ...`）代表几何不变量、点线贴合度、纸面最小点距或标签避障未过门禁，严禁交付。

---

## 2. 核心铁律（防点漂移、防翻折变形）

1. **严禁手算从属点坐标**：只有自由基点（如矩形已知顶点 `A(0,3), B(0,0)`）或题面直接给出的独立坐标允许写 `"xy"`。凡是落在函数曲线上的点、两线交点、垂足、中点、翻折点、旋转点、圆上点，**一律必须用算子声明**，严禁心算小数后填入 `"xy"`！
2. **曲线与特征点同源焊死**：通过 `on_curve`、`from_vertex`、`from_curve_x_intercept`、`from_curve_y_intercept`、`from_parabola_mirror`、`from_curve_intersect` 声明的点，引擎自动把其横坐标并入曲线采样网格，且曲线 `<path>` 与点 `<circle>` 共享同一个四位小数像素坐标节点（脱线误差恒等于 `0.000 px`）。若某个独立点本身也在某条曲线上，务必加 `"also_on_curves": ["f"]`。
3. **刚体变换锁死等比例**：默认 `"equal_scale": true`。一旦包含翻折、旋转、垂足、直角、已知角度或圆，引擎强制要求横纵坐标 `1:1` 等比例，否则直接拒绝出图。

---

## 3. 顶层结构速查

```json
{
  "title": "题目简述（写入验收报告，不画入学生图面）",
  "paper_width_cm": 6.2,
  "font_pt": 11.5,
  "equal_scale": true,
  "min_point_separation_mm": 2.0,
  "axes": {
    "x": [-2.5, 4.5],
    "y": [-1.2, 5.2],
    "symmetry_axis_x": 1.0,
    "show_origin": true
  },
  "curves": [],
  "circles": [],
  "named_points": [],
  "polygons": [],
  "lines": [],
  "right_angles": [],
  "given_angles": []
}
```

- **普通平面几何图**（无坐标系）：省略 `"axes"` 与 `"curves"` 即可，点默认不画实心黑圆点（`"show_marker": false`）；折叠前的虚影原顶点可加 `"ghost": true`。若为正方形网格题（如 $6\times 6$ 格点题），可声明 `"grid": {"x": [0, 6], "y": [0, 6]}` 自动生成等距细实线网格。
- **函数与解析几何图**：必填 `"axes"`（默认遵守极简坐标系合同：只画 $x$ 轴、$y$ 轴、正方向箭头与原点 $O$，不画网格和逐单位刻度；确需定量读数时才加 `"ticks": {"x": [-1, 3], "y": [3]}`）。命名点默认显示实心圆点（可用 `"show_marker": false` 局部关闭）。

---

## 4. 函数曲线（`curves`）与曲线点算子

### 4.1 定义曲线
支持一次函数、二次函数、反比例函数（双分支）、根式与三角函数表达式（支持 `sqrt, sin, cos, tan, abs, pi`）：

```json
"curves": [
  { "id": "f", "expr": "-0.5*x**2 + x + 4", "domain": [-2.2, 4.2] },
  { "id": "g", "expr": "4/x", "branches": [[-4.5, -0.8], [0.8, 4.5]], "label": "y=4/x" }
]
```
> 反比例函数 $y=k/x$ 必须用 `"branches"` 分成左右两支，避免跨 $x=0$ 连线。

### 4.2 曲线专属点算子（自动注册到曲线节点）

| 算子写法 | 数学含义 |
| :--- | :--- |
| `{"id": "D", "from_vertex": "f"}` | 二次函数抛物线 `f` 的精确顶点 $(-b/2a, f(-b/2a))$ |
| `{"id": "A", "from_curve_x_intercept": {"curve": "f", "branch": "left"}}` | 曲线与 $x$ 轴交点（`"left"` 左根 / `"right"` 右根） |
| `{"id": "C", "from_curve_y_intercept": "f"}` | 曲线与 $y$ 轴交点 $(0, f(0))$ |
| `{"id": "P", "on_curve": {"curve": "f", "x": 2.4}}` | 按给定横坐标 `x`（或纵坐标 `"y"` + `"branch"`）精确代入曲线方程求点 |
| `{"id": "Q", "from_parabola_mirror": {"point": "P", "curve": "f"}}` | 点 `P` 关于抛物线 `f` 对称轴的对称点 |
| `{"id": "M", "from_curve_intersect": {"curve1": "f", "curve2": "g", "branch": "left"}}` | 两条曲线（如直线与抛物线、直线与双曲线）的精确交点，**同时焊入两条曲线路径**（可用 `"exclude_x"` 排除已知交点求另一交点） |

---

## 5. 平面几何与刚体变换算子（`named_points` & `circles`）

### 5.1 折叠、旋转、垂足、平分线与交点

| 算子写法 | 数学含义与自动门禁 |
| :--- | :--- |
| `{"id": "C'", "from_reflect": {"point": "C", "line": ["E", "F"]}}` | **折叠/轴对称**：点 `C` 沿直线 `EF`（或 `"x_axis"` / `"y_axis"`）精确镜像反射；自动检验等距、垂直、中点在折痕上 |
| `{"id": "B'", "from_rotate": {"point": "B", "center": "A", "deg": 90}}` | **旋转**：点 `B` 绕中心 `A` 逆时针旋转 `deg` 度（顺时针填负数）；自动检验等半径与旋转角 |
| `{"id": "R", "from_angle_ray": {"vertex": "C", "from_ray": "P", "toward_ray": "D", "deg": 30, "r": 5}, "hidden": true}` | **角内部定向射线**（盲画神器）：从射线 `CP` 出发，自动朝射线 `CD` 所在内侧旋转 `deg` 度（自动判别顺/逆时针并校验 `0 < deg < ∠PCD`），配合 `from_intersect` 求与对边/对角线交点 |
| `{"id": "Q", "from_foot": {"point": "P", "line": ["B", "C"]}}` | **垂足**：过 `P` 向直线 `BC`（或 `"x_axis"` / `"y_axis"`）作垂线的垂足；自动检验垂直余弦为 `0` |
| `{"id": "D", "from_angle_bisector_intersect": {"vertex": "A", "ray1": "C", "ray2": "B", "line": ["B", "C"]}}` | **角平分线交点**：$\angle CAB$ 的平分线与直线 `BC` 的交点（如折叠使直角边落在斜边上求折痕端点） |
| `{"id": "M", "from_perp_bisector_intersect": {"points": ["A", "B"], "line": ["B", "C"]}}` | **垂直平分线交点**：线段 `AB` 的中垂线与直线 `BC` 的交点；自动检验 $|MA|=|MB|$ |
| `{"id": "N", "from_intersect": {"line1": ["A", "B"], "line2": ["C", "D"]}}` | 两条直线的精确交点 |
| `{"id": "M", "from_midpoint": ["A", "B"]}` | 线段 `AB` 中点 |
| `{"id": "E", "from_ratio": {"from": "A", "to": "B", "t": "1/3"}}` | 定比分点 $A + t(B-A)$ |
| `{"id": "D", "from_translate": {"point": "A", "by": ["B", "C"]}}` | 平移点 $A + \overrightarrow{BC}$（常用于平行四边形顶点）或按数值向量 `[dx, dy]` 平移 |
| `{"id": "F_dir", "from_polar": {"origin": "F", "r": 4, "deg": 65}, "hidden": true}` | 极坐标辅助方向点（配合 `"hidden": true` 与 `from_intersect` 构造指定倾角的折痕/射线） |

### 5.2 圆与弦切算子

```json
"circles": [
  { "id": "cO", "diameter": ["A", "B"] }
]
```
（也支持 `{"id": "cO", "center": "O", "radius": 3}` 或 `{"id": "cO", "center": "O", "through": "A"}`）

- 圆心导出：`{"id": "O", "from_circle_center": "cO"}`
- 圆周取点：`{"id": "C", "on_circle": {"circle": "cO", "deg": 125}}`
- 切线算子（两种模式）：
  - 过圆上已知点 `C` 作切线方向辅助点：`{"id": "T_dir", "from_circle_tangent": {"circle": "cO", "at": "C", "step": 4.0}, "hidden": true}`（直线 `["C", "T_dir"]` 即精确切线，自动检验垂直半径）；
  - 过圆外已知点 `P` 向圆引切线求切点：`{"id": "A", "from_circle_tangent": {"circle": "cO", "point": "P", "branch": "top"}}`（可选 `"top" | "bottom" | "left" | "right"`）。
- 直线与圆交点：`{"id": "E", "from_line_circle_intersect": {"line": ["A", "D"], "circle": "cO", "exclude": "A"}}`（`"exclude": "A"` 直接求过圆上点 `A` 的割线与圆的**第二个交点**，也可用 `"branch": "left" | "right" | "top" | "bottom"`）。

---

## 6. 线条、多边形、直角与角度标记

- **线段 `lines`**：
  - 实线：`{"from": "A", "to": "B"}`
  - 折叠前原边虚线：`{"from": "E", "to": "D", "dashed": true, "role": "original"}`（浅灰显式墨迹虚线）
  - 折痕或辅助虚线：`{"from": "E", "to": "F", "dashed": true, "role": "crease"}`（深色显式墨迹虚线）
- **浅色折片填充 `polygons`**：
  - `{"points": ["E", "F", "C'", "D'"], "fill": "#f3f4f6"}`（用于纸片折叠后的重叠层，增强层次感）
- **直角标记 `right_angles`**：
  - `{"vertex": "Q", "ray1": "P", "ray2": "B"}`（仅标题目已知直角，非 $90^\circ$ 自动报错拒绝）
- **已知角/角标 `given_angles`**：
  - `{"vertex": "F", "ray1": "B", "ray2": "C'", "text": "1", "expect_deg": 50.0, "show_arc": true}`（`expect_deg` 会对真实几何夹角做强校验，防止标错角域或画错折痕倾角）
- **标签局部微调**：引擎自带 24 方向避障与最近邻归属门禁；若视觉验收希望将某点字母指定到特定方位，可在该点添加 `"label_offset_deg": 135, "label_dist_scale": 1.0`，无需改动点坐标。
