# Diagram specification

`scripts/make_diagram.py` 读取一个 UTF-8 JSON 文件并生成 SVG。

## 适用范围与坐标图分流

本规格只服务普通平面几何图，不定义坐标轴、刻度、网格或函数曲线字段。

- 不含坐标的点线角、垂直、平行、共线和角平分题可使用本规格；
- 出现点坐标、象限、斜率、截距、函数图像或图像交点且需要配图时，改用确定性 SVG 或函数绘图工具；
- 解析几何／函数坐标图必须画x轴、y轴、原点O和正方向箭头，默认不画网格或逐单位刻度；
- 只有精确描点、读数或比例判断依赖尺度时才添加必要刻度和数值；
- 不得把含坐标的共线题改画成无坐标系的普通共线图来套用本规格。

坐标图仍遵守主 Skill 的信息克制规则：题图不复述整段题干，只保留辨认对象和关系所必需的信息。

## 顶层字段

```json
{
  "title": "图的可选标题",
  "canvas": {"width": 920, "height": 540},
  "style": {},
  "lines": [],
  "points": [],
  "labels": [],
  "named_points": [],
  "require_full_angle_naming": true,
  "angle_vertices": [],
  "angle_labels": [],
  "right_angles": [],
  "checks": []
}
```

这些字段均可省略；未提供的数组按空数组处理。

## 线

```json
{
  "id": "AB",
  "from": [95, 315],
  "to": [825, 315]
}
```

线段、直线和射线在极简静态图中都用有限长度的线表示。默认不画箭头；通过题面、端点和标签表达对象类型。

## 点

只为孤立点或题目明确强调的点画圆点：

```json
{
  "at": [460, 155],
  "radius": 3.8
}
```

普通交点默认不画圆点。

## 命名点与全角覆盖

新建或重构题图使用 `named_points` 表达点的几何位置和文字位置：

```json
{
  "id": "P",
  "at": [312.5, 140],
  "label_at": [291, 168],
  "role": "intersection",
  "show_marker": false,
  "font_size": 23
}
```

- `id` 必须是唯一的大写拉丁字母；
- `at` 是真实几何位置，`label_at` 只是文字位置；不得用文字坐标冒充点坐标；
- `role` 可为 `intersection`、`reference` 或 `endpoint`；
- 所有命名点默认只渲染斜体字母，不渲染圆点；只有确实需要强调点的位置时才显式设置 `show_marker: true`；
- 不要用极小半径制造“肉眼几乎看不见”的点：无需标记时完全不画，需要标记时使用清晰、统一的尺寸；生成器默认拒绝半径小于 `minimum_visible_point_radius` 的可见点；
- 非交点但承担角顶点的点设置 `requires_angle_coverage: true`，生成器会要求它出现在 `angle_vertices` 中。

用 `angle_vertices` 声明每个角顶点及其全部入射半射线：

```json
{
  "require_full_angle_naming": true,
  "angle_vertices": [
    {"vertex_id": "P", "ray_point_ids": ["A", "G", "B", "Q"]}
  ]
}
```

生成器会根据穿过P的实际线段找出全部入射半射线，并验证：

- `ray_point_ids` 中每个点确实位于穿过P的一条绘制直线上；
- 点位于正确半射线，而不是只与直线共线；
- 每条入射半射线恰有一个命名参考点；
- `role=intersection` 的每个角顶点都有覆盖记录。

点名骨架必须在叠加编号角、希腊字母角和度数之前完成，且不得只围绕目标角布置。

## 标签

```json
{
  "text": "A",
  "at": [76, 324],
  "font_size": 25
}
```

`font_size` 可省略。字体家族和斜体样式默认由全局视觉合同提供。

普通 `labels` 只用于点名、线名等自由标签。角编号、希腊字母和角度数值必须使用 `angle_labels`。
只为题面明确出现的编号、希腊字母或度数创建角标；题面已经以三字母角名指认的目标角不得另加编号。

## 角标

当题面确需标注“1、2、α、40°”等角标时使用 `angle_labels`：默认自动绘制贴近顶点的标准小圆弧（`show_arc: true`），并将文字紧贴小弧外侧沿角平分线放置，遇到小锐角会自动紧凑避让；如需隐藏弧线可设 `"show_arc": false`。题干用三字母角名已能唯一指认时保留三字母角名即可，不必额外加编号。圆弧尺规作图痕迹不属于角标，按 `construction-purpose.md` 选择具备该能力的后端。严禁在直线或标签中使用 `>`、`>>` 绘制平行线箭头标记。

```json
{
  "text": "48°",
  "vertex_id": "A",
  "ray1_point_id": "B",
  "ray2_point_id": "C",
  "font_size": 24,
  "min_gap": 7
}
```

- `vertex_id` 是顶点，`ray1_point_id`、`ray2_point_id` 分别位于两条真实半射线上；
- 脚本从三个点 ID 自动生成三字母角名，例如上例得到 `∠BAC`，并自动取得三点坐标；
- 编号、希腊字母和角度值仅写入 `text` 作为题面显示；不得用角标决定点名骨架；
- 点名、线名、拉丁字母和希腊字母默认斜体；纯数字、带度数的数值、运算符和关系符号默认正体；可用局部 `font_style` 明确覆盖；
- 默认沿角平分线自动向外搜索位置，并以文字中心为锚点；
- 只有完整估算文字框的四角都在角域内、距两边不小于 `min_gap` 且不越出射线长度时才允许生成；
- 可用 `radius` 固定距离，或用 `max_radius` 限制自动搜索；放不下时应延长射线、放宽角域或调整字号，不得改回普通 `labels`。

旧规格中的 `spoken_as`、`vertex`、`toward1`、`toward2` 仅为兼容历史文件保留；新建和重构规格不得继续使用。

## 直角标记

```json
{
  "vertex_id": "O",
  "ray1_point_id": "C",
  "ray2_point_id": "E",
  "size": 22,
  "tolerance": 0.02
}
```

- 新规格使用 `named_points` 中的顶点和两边参考点 ID；移动点后从同一组点重建线和标记，坐标与 ID 冲突时拒绝生成；
- 历史 `vertex`、`toward1`、`toward2` 坐标写法仍可读取，但不豁免实际线段贴合检查；
- 脚本计算单位向量并生成贴合真实方向的折线；
- 两向量归一化点积绝对值超过 `tolerance` 时拒绝生成；`tolerance` 仅允许 0～0.02；
- 顶点与直角框两个端点须分别位于实际绘制的连续线段上，几何贴合误差上限为 1e-5 SVG 单位；不能仅有虚构的垂直方向。缺边、错侧、线段不够长、顶点移位都会拒绝生成；
- 当前检查要求从顶点到标记端点由同一条 `lines` 线段覆盖；同一直边若被拆成多段，先合并其几何表示再生成；
- 只为题目明确给出的垂直关系添加。

## 几何检查

### 垂直

```json
{
  "type": "perpendicular",
  "vertex": [460, 315],
  "toward1": [535, 108],
  "toward2": [150, 202],
  "tolerance": 0.02
}
```

### 共线

```json
{
  "type": "collinear",
  "points": [[95, 315], [460, 315], [825, 315]],
  "tolerance_px": 0.5
}
```

### 角平分

```json
{
  "type": "angle_bisector",
  "vertex": [460, 315],
  "side1": [95, 315],
  "bisector": [328, 127],
  "side2": [535, 108],
  "tolerance_degrees": 0.5
}
```

几何检查只验证坐标关系，不会自动把检查结果画成符号。

### 平行

```json
{
  "type": "parallel",
  "line1": [[100, 140], [820, 140]],
  "line2": [[100, 270], [820, 270]],
  "tolerance": 0.002
}
```

### 角度数值

```json
{
  "type": "angle_measure",
  "vertex": [333, 81],
  "toward1": [180, 440],
  "toward2": [500, 440],
  "degrees": 48,
  "tolerance_degrees": 0.2
}
```

### 等角

```json
{
  "type": "equal_angles",
  "angle1": {"vertex": [320, 180], "toward1": [760, 180], "toward2": [570, 50]},
  "angle2": {"vertex": [440, 420], "toward1": [760, 420], "toward2": [690, 290]},
  "tolerance_degrees": 0.5
}
```

## 样式覆盖

### 最终纸面尺寸、线宽与字号（v2.2.0 对齐默认值）

普通平面几何图默认按纸面 **`4.8 cm`**（网页审阅内宽 `300 px`）排入，`920 × 540` 画布默认采用与坐标轴图粗细及五号正文协调的黄金比例：
- `stroke_width: 5.0`（等效纸面约 `0.74 pt`、网页约 `1.63 px`）；
- `font_size: 62`（等效纸面约 `9.2 pt` 小五号、网页约 `20.2 px`，字线比 `12.4 : 1`）；
- `right_angle_size: 26`；`angle_labels` 未显式写局部 `font_size` 时，数字/度数（如 `32°`、`1`）自动按 `0.806 × font_size`（约 `50`）收敛。

换算参考公式：`源SVG值 = 目标pt × viewBox宽度 × 2.54 / (图宽cm × 72)`。前文字段示例中的局部 `font_size` 仅说明语法；新规格推荐省略局部 `font_size` 以直接继承全局对齐值。

```json
{
  "style": {
    "background": "#ffffff",
    "stroke": "#111111",
    "stroke_width": 5.0,
    "font_family": "'Times New Roman', Times, serif",
    "font_size": 62.0,
    "font_style": "italic",
    "point_font_style": "italic",
    "math_symbol_font_style": "italic",
    "value_font_style": "normal",
    "point_radius": 4.2,
    "minimum_visible_point_radius": 2.0,
    "right_angle_size": 26.0,
    "angle_label_min_gap": 6.5,
    "angle_label_width_factor": 0.56,
    "angle_label_height_factor": 0.74,
    "angle_label_arc": true,
    "angle_arc_stroke_scale": 0.78
  }
}
```

没有明确需求时直接使用默认样式（甚至无需手写 `style` 块，生成器在 `920 × 540` 画布下自动应用上述默认值）。普通几何图在试卷中无需额外声明 `figure_widths_cm`（默认即为 `4.8 cm`），仅坐标轴图或双图拼接建议设为 `6.0`～`7.0 cm`。
