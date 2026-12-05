# 二次函数题图硬门禁 v0.1

这是一套实际执行的受控生成器，不是提示词。支持二次函数、一次函数、交点、顶点、竖直投影、关于抛物线对称轴的同高点，以及连接已命名点的线段。暂不支持任意SVG、竖直函数、反比例函数或三维图。

## 放行条件

题意关系由经核对的contract固定，候选spec不能删除检查条件。模型提交数学定义与布局，不提交SVG/像素坐标。

1. 校验原题方程、已知点、定义域、所属关系、分支和必要构造。
2. 计算派生点；关键点成为所属曲线的实际序列化节点；采样按纸面误差预算确定。
3. 最终SVG只允许固定结构，拒绝额外transform、clip-path、mask、style等；实际圆心、路径节点、开闭标记、曲线误差读回核验。
4. 标签自动避让；渲染后再次检查文字/线条和文字/文字的暗像素重叠。
5. 每次尝试写入新run目录及attempts.jsonl。任一题失败，CLI返回2，该run不产生delivery.json。模型的自述PASS无效。
6. 全部通过才产生delivery.json；verify可重新核验几何及文件指纹。文件或引擎版本变动后，旧验收失效。

这不是操作系统安全沙箱；同一账户仍可能人为修改文件。验收只承认冻结引擎与contract生成、且verify通过的交付清单。自然语言到contract的题意转写仍需独立核对，不宣称模型理解绝不出错。

## 输入schema

输入JSON顶层为数组，每个元素：

```json
{
  "id": "E01",
  "curves": {
    "f": {"coefficients": [1, 0, 0]},
    "l": {"coefficients": [0, 0, 1]}
  },
  "points": {
    "A": {"kind": "intersection", "curves": ["f", "l"], "branch": "left"},
    "B": {"kind": "intersection", "curves": ["f", "l"], "branch": "right"}
  },
  "segments": [],
  "layout": {
    "bounds": [-2, 2, -0.6, 3],
    "width_mm": 90,
    "height": 850,
    "equal_scale": true
  }
}
```

本例仅说明schema，不是本轮十题答案。真实曲线、点和线段ID必须与相应contract一致。

曲线：`coefficients:[a,b,c]`表示y=ax²+bx+c；或用`through:[[x1,y1],[x2,y2],[x3,y3]]`让程序解出唯一二次式。两者只能选一。有限定义域用`domain:{min:0,max:5,left_closed:false,right_closed:true}`；无限边界写null。没有限制时省略domain，不自创绘图区间充当数学定义域。

点构造：

| kind | 字段 | 含义 |
|---|---|---|
| fixed | xy:[x,y] | 给定点，仍接受题意关系校验；禁止用于contract要求派生的动点 |
| on_curve | curve, x | 程序计算y；可选assert_y仅作断言，写错会拒绝，绝不改变计算结果 |
| intersection | curves:[f,g], branch | branch为left/right/unique；可选exclude:[A]排除重合点，且检查定义域 |
| vertex | curve | 自动计算顶点 |
| projection | of, onto | 与源点同横坐标，投影到x_axis或给定函数 |
| mirror | of, curve | 关于该二次函数对称轴取同高点 |

segments为两个点ID组成的数组列表，须与contract的题设构造一致。

layout.bounds为[xmin,xmax,ymin,ymax]，必须容纳原点两侧及全部关键点。纸面宽度70–90mm，画布宽1000单位，height取600–1200；字体按12pt纸面字号计算。equal_scale=false可为一般函数图分别配置轴尺度；题目要求保真正方形时会强制等比例。

标签默认自动放置。如确需改位置，layout.label_offsets可用`{"P":[dx,dy]}`，单位为SVG画布单位，表示标签框中心相对点的偏移；仍须通过碰撞检查。重合点键以`B|T`等组合，原点别名可能为`A|O`；曲线名键为`curve-f`；只允许程序已经定义的标签ID，不能新增文字、答案或隐藏对象。

## 执行

先使用工作区依赖工具定位Python、Node、sharp的node_modules。以下在PowerShell运行，路径改为真实路径：

```powershell
& $pythonExe gate.py build --spec specs.json --contracts contracts --out output --node $nodeExe --node-modules $nodeModules
if ($LASTEXITCODE -ne 0) { Write-Output '未放行，读取 output/latest.json 中的错误后修改 spec' }
```

全部PASS时，输出中的run路径含delivery.json；不要把REJECTED run里的诊断图当作交付。重新运行会保留所有失败记录。运行成功后仍须实际打开PNG做专业视觉检查。

```powershell
& $pythonExe gate.py verify --run 'output/run-...'
if ($LASTEXITCODE -ne 0) { throw '最终交付核验失败' }
```

## 主要错误码

- E_INCIDENCE / E_POINT_ASSERT：点与方程冲突。
- E_DERIVED_REQUIRED：从属点不能独立手填。
- E_FORMULA / E_DOMAIN / E_BRANCH / E_RELATION：题意关系不满足。
- E_LABEL_COLLISION / E_RASTER：标签位置冲突。
- E_SVG_STRUCTURE / E_FINAL_TAMPER / E_ARTIFACT_DRIFT：最终文件包含不支持结构或被修改。

本轮题意contract见工作区trial/2026-10-12-gated-rerun/public/contracts；已知错图注入与验收测试见同级audit。contract是按原题校核的关系约束，不是任意新题的自动语义理解器。
