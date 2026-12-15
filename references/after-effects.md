# 让时间、曲线和联动留在 AE

## 先定工程结构

1. 旧工程先读层级、依赖、现有表达式、手调关键帧、预合成、素材、变速和同名项。只在有明确制作授权的副本或测试工程试做。脚本生成的内容用文件夹、备注和稳定标识区分。重跑先检查现有绑定与引用，不按名字删合成。改版先并排核验，再按要求替换。
2. 让 Python 输出布局、锚点、可编辑图形描述、事件时间和旁白映射。让 JSX 建 AE 原生文字、形状、组、控制层与表达式。常改的位移、描线、进度和响应由 AE 根据当前时刻求值。逐帧坐标、密集路径顶点和固定采样点只为真正需要的模拟、跟踪、兼容或性能副本保留。
3. 定义时间归属。单层拖动用 `time-inPoint`。一组独立部件共用同一动作层的入点。多场风格共用一个独立控制合成。跟旁白的绝对事件可锁定时长，或用当前合成的命名标记。控制层和合成名称必须唯一，禁止形成循环依赖。
4. 一次改变需要跟随的内容由同一变量驱动。路线、车轮和里程读取相同行程。落印触发纸面压痕，货物下降带动接地影。位置父子关系只处理空间，拖动父层的时间不会自动改变所有子层的时间。检查子层的入出范围足够覆盖动作和尾部。

## 使用库

相对路径以技能目录为准。将所需的 `.jsxinc` 放到构建脚本能解析的位置，或替换成绝对路径。在 JSX 中用单独一行 `#include` 加载。加载只定义函数。只有创建或绑定时才改动 AE。以下示意中的 `c` 是已授权、空白的测试合成，时长至少 5 秒。每段按依赖顺序执行，不在成片上重复运行。

```js
#include "scripts/ae_motion.jsxinc"
#include "scripts/audit_expressions.jsxinc"
#include "scripts/test_retime.jsxinc"
var style = c.layers.addNull();
style.name = "STYLE";
AEMotion.addControls(style);
var cue = c.layers.addNull();
cue.name = "LOAD";
var fx = AEMotion.make({clock:"LOAD", style:"STYLE"});
var independent = AEMotion.make();
function tr(layer, key) {
    return layer.property("ADBE Transform Group").property("ADBE "+key);
}
var title = c.layers.addText("One shipment");
tr(title,"Position").setValue([130,200]);
AEMotion.addWords(title, independent.words(.55,.06,.08), "words");
```

- `AEMotion.addControls` 只接收新的、未锁定且无效果的空对象。`AM Duration %` 默认为 100，120 表示相对时间和时长拉长 20%。`AM Travel %` 缩放位移偏移量、弧高和镜头推拉量，不改变路线目标点或产品尺寸。`AM Ease` 是 `out` 的指数强度，范围 1–12，默认 6。滑块作为静态参数使用，动画化时长会造成进度跳变。
- 要跨场联动，在独立控制合成 `MASTER` 里创建一次 `STYLE`，各场用 `AEMotion.make({clock:"LOAD",styleComp:"MASTER",style:"STYLE"})`。同一控制层可跨帧率。旁白锁定后加 `lockDuration:true` 可忽略时长滑块。要把到站帧锁死，另把事件原点固定在对应标记，不再随意移动 `LOAD`。
- `AEMotion.make()` 默认相对每层自己的入点，不依赖任何控制层。传 `clock` 后改为相对此控制层的入点，移动子层的入点只改变可见区间。跨预合成务必把时刻换到各自合成的时间空间。
- `AEMotion.bind(property, expression)` 只接收本库生成的表达式，拒绝覆盖已有关键帧、表达式或停用的表达式。对象原有静态位置、缩放和透明度可用作 `value`。先放好目标和锚点再绑定。分离维度的位置要按轴专门写，不能直接贴向量公式。
- 表达式彼此隔离。每段字符串都带所需的函数和变量。改滑块可即时影响绑定处，改 JSX 的函数源码只影响此后生成的字符串。更新旧绑定时先比对归属和人工修改，只写拟更新的属性，再查错。改源代码后无需重新生成所有插画。

## 把落点钉在重音上

确认合成内有唯一的 `Contact` 标记，留足预备时间。以下是给 JSX 构建脚本用的代码。时间控制来自 AE 的标记，改变时长滑块会倒推起点。

```js
var hit = AEMotion.make({style:"STYLE", marker:"Contact", lead:.50});
AEMotion.bind(tr(parcel,"Position"),hit.move([0,-145],.50,0,"hit"));
AEMotion.bind(tr(lock,"Scale"),hit.scale(0,1,.34,.50,"back"));
```

未传 `clock` 时取合成标记。若传 `clock:"LOAD"` 与 `marker:"Contact"`，就取 LOAD 层上的同名标记，此时拖层和拖标记都能调重音。`lead` 是提前量，动作延迟加上到接触所需时间应等于它。弹簧首次越过终点的时刻早于其完整持续时间，应单独设计。标记缺失会报错，先核对名称与时间。

以下是可直接贴到新测试层「位置」的独立 AE 表达式。它读取合成的 Contact 标记，保持 Z，位置初值为最终落点。已有手调的层另行处理。

```js
var hit = thisComp.marker.key("Contact").time;
var span = 0.5;
var u = Math.max(0, Math.min(1, (time-hit+span)/span));
var y = value[1]-145*(1-u*u);
value.length>2 ? [value[0],y,value[2]] : [value[0],y];
```

整场存在多个联动节点时，可建立单独的动作控制层，把有名字的标记映射成一个连续的「动作秒数」Slider Control。给 `make` 传 `{clock:"ACTION",secondsControl:"Cycle seconds",style:"STYLE"}`，各部件就能共用这条时间曲线。此模式由控制层表达式负责换算秒数，含义与帧数分开，不再叠加 `marker` 或 `lead`。用 `AM Duration %` 时只换算一次。固定留读或退场优先传 `alpha` 的显式结束时刻，确保可见范围足够。下面是放在 ACTION 的 Cycle seconds 滑块上的 AE 表达式。先在 ACTION 层加名为 Contact 和 Release 的两个标记，保持依次排开。原动作第 1.5 秒接触、第 3 秒放行。

```js
var t = time - inPoint;
var a = thisLayer.marker.key("Contact").time - inPoint;
var b = thisLayer.marker.key("Release").time - inPoint;
if (!(0 < a && a < b)) throw new Error("Check the action markers");
var phase = t < 0 ? t : t <= a ? 1.5*t/a :
            t <= b ? 1.5+1.5*(t-a)/(b-a) : 3+t-b;
phase;
```

这条表达式锁定实际标记位置。需要全局倍率时，把 `t` 改为 `(time-inPoint)/Math.max(.01,thisComp.layer("STYLE").effect("AM Duration %")(1).value/100)`，同时说明此时只有 100% 时标记与绝对落点一致。分段映射在转折点可能改变速度，最好把节点放在停靠或速度接近零处，连续运动要检查速度衔接。

## 常用动作

生产时把例子中的图层名换成已创建的可编辑对象。所有动作参数用秒。曲线可选 `out` 指数缓出、`fast` 三次缓出、`smooth` 平滑起停、`hit` 加速接触、`steady` 匀速、`back` 轻微越过和 `spring` 衰减振荡。接口保证归一化起止值。匀速适合稳定传送带等有物理理由的情况。重物和精确接触避开穿地回弹，优先让支撑物、锁扣或影子回应。

| 表达式生成器 | 目标与注意事项 |
|---|---|
| `fx.move([0,80],.7,.1,"out")` | 位置从终点下方 80 px 上浮。相对原始位置，支持二维和三维 |
| `fx.move([400,0],.85,.2,"smooth",60)` | 从右侧靠近，中点抬升 60 px。受地面约束的货品平推时去掉抬升 |
| `fx.move([0,-180],.55,0,"hit")` | 下降至接触点，随后独立做影子压实或卡扣 |
| `fx.scale(0,1,.4,.55,"spring")` | 以原缩放为基准的倍数，勾或徽章短促弹出。印章可从 1.5 压到 1 |
| `fx.scale(0,1,.5,.1,"out","x")` | 锚在左端的横向生长，不动 Y 和 Z。底条别带着文字变形 |
| `fx.trim(.8,.2)` | 修剪路径的 End，0 到 100，默认缓出（线条"射出去"）。只有两端都连着静止物体的连线才用 `"smooth"`。圆头残点另给描线层 `fx.alpha(.05,0,.23)` |
| `fx.alpha(.12,.3,.1)` | 同一表达式合并短显现和退出，保留原透明度。默认按本层出点前一帧清空 |
| `fx.scale(0,4,.8,.6,"out")` 配 `fx.alpha(.03,.75,.6,1.4)` | 独立圆环涟漪。第四个参数是相对动作原点的消失时刻，适合随整组改时 |
| `fx.words(.55,.06,.1)` | 只用在文本表达式选择器的 Amount 上。`addWords` 为全新文字创建位移和不透明度动画器。按 `words`、`characters` 或 `lines` 选单位。中文按语义短语可分层，避免用空格猜分词 |
| `fx.camera(4,3,1.2,0)` | 用于独立二维景物总控空对象的 Scale。先 104% → 100%，随后慢推。用原始锚点确定注视中心，背景和固定文字另管 |

文字揭示用字号约 0.55 倍的偏移和选择器，检查词间距、换行、标点、上下伸部和最后一个词的留读时间。AE 增加索引式属性后重新取得对象引用。若已有文字动画器，不在原层强加第二套。已有入场表达式时，在可控的父级预合成、独立 Transform 效果或原表达式中合并退场，避免互相覆盖。

圆、圆角矩形优先用原生 Ellipse、Rect。弧线保留贝塞尔切线。重复件用 Repeater，描线用 Trim Paths，轮廓扩张试 Offset Paths。预先决定组内操作次序和路径方向。运动模糊只开在受益的层，检查小字和高对比细线。背景周期漂移要求无缝拼接和足够出血，非周期图案不要直接取模。

## 同一行程驱动三个属性

```js
// 路线点已转换到车的父级 XY 坐标，线和车共用同一局部空间。
var journey = fx.route([[200,510],[630,510],[1080,510]],[.25,1.5,3.0],"smooth");
AEMotion.bind(tr(truck,"Position"),journey.position);
AEMotion.bind(tr(wheel,"Rotate Z"),journey.wheel(20,1));
AEMotion.bind(trimEnd,journey.trim);
AEMotion.bind(tr(arrival,"Scale"),fx.scale(0,1,.38,1.5,"back"));
```

`truck` 是车身控制层，轮子随它走且锚点在轮心。`trimEnd` 是同一条折线的修剪结束属性。`arrival` 在第一个停靠点回应。每个点给一个严格递增的到达秒数可分段停靠。只给首尾两个时刻则按累计弧长连续走过中间拐点。零长度段不会除零。匀速转弯要单独处理朝向和平滑半径。轮角按距离除以同空间半径换算，方向为 1 或 −1，镜头缩放和透视不能重复计入。曲线地图使用实际贝塞尔路径的弧长与坐标变换。

## 检查、改时、再检查

```js
var report = auditAEMotion(c,{times:[.2,1.45,1.5,1.55,3.0],nested:true,expected:5});
if (report.issues.length) throw new Error(report.issues.join("\n"));
```

`expected` 指当前检查范围内本库的表达式数量。上例假设一个文字选择器加四个绑定。递归开启时，子合成按自身时间抽样，额外局部秒数可传 `byId`，键为合成 ID。检查 `paths` 和计划绑定表，逐个确认必要属性。脚本覆盖常用命名组与索引组，抽样求值后看 `expressionEnabled` 与 `expressionError`，他人手动停用的无错表达式另列 `disabledOther`。漏绑、特殊插件、字形裁切和非采样时刻仍要单独查。选择器要在实际渲染文本上验。

只在隔离副本主动测试改时。挑运动中段的数值属性，每个 `t` 是对应合成的局部秒数。`fixed` 要选本来就不应受影响的属性。脚本会改动测试对象并恢复数值，仍可能产生撤销记录。不要在用户当前工程执行这个测试。

```js
var moving = [{p:tr(truck,"Position"),t:1.0},{p:tr(wheel,"Rotate Z"),t:1.0},{p:trimEnd,t:1.0}];
var result = testAERetime({
    draft:true, clock:cue,
    slider:style.property("ADBE Effect Parade").property("AM Duration %").property(1),
    changeTo:120, follows:moving, shared:moving, fixed:[{p:tr(title,"Position"),t:1}]
});
if(result.issues.length) throw new Error(result.issues.join("\n"));
```

它检查控制层后移 3 帧后相同动作的值、旧时刻是否可测地改变、共用滑块依赖、独立属性和恢复结果。锁定旁白时长的层不能同时列入时长滑块的 `shared`。若样本在静止段，换时刻核对。最后保存副本并重开，按 [审片流程](review.md) 看真实渲染。
