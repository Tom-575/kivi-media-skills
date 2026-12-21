# 引擎：doudou-whiteboard（Remotion 手绘组件库）

不是独立出片引擎，是 Remotion 的手绘白板组件库：真实运笔跟随（铅笔/真人手）、手绘几何与箭头、素描排线与十字排线、手写文本逐字显现、纸雕与蓝图/黑板材质。

- **类型**：component
- **上游**：`engines/doudou-whiteboard/upstream`（`python scripts/engines.py install doudou-whiteboard --source <本地仓库目录>`）
- **提供**：`component.whiteboard`、`motion.hand-drawn`、`texture.paper`
- **用法**：作为 `remotion-sticker` 引擎的组件层，或在 Remotion 工程里直接 import 组件。

## 组件清单

- `BrushFollower` / `PencilFollower` / `RealHandFollower`：笔刷/人手跟随运笔，带抬笔高度与投影扩散
- `HandDrawnShapes`：手绘矩形/圆/多边形/箭头/折线/圈选/下划线/涂抹
- `CrossHatchFill`：单向/双向排线填充
- `HandwrittenText`：手写文本逐字显现
- `WhiteboardCanvas`：素描纸 / 蓝图 / 黑板 / 牛皮纸 / 纯白底

## 工程铁律

- 人手图片必须显式固定宽高并设 `maxWidth: 'none'`，避免被 CSS reset 拉伸变形。
- 手部刚体不跟着高频抖动；直线运笔保持平稳。
- 禁用 CSS transition，所有位移/旋转/滤镜用 `useCurrentFrame()` + `interpolate`/`spring` 纯数学计算。
