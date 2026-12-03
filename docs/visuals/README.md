# 首页视觉资源

本目录的展示图独立于 `skills/` 教学内容，不包含真实学习者数据。

| 文件 | 用途 |
| --- | --- |
| `hero.svg` | 1440 × 580 原创矢量主视觉；深海蓝、冰青色与书页轨道图形。 |
| `learning-loop.gif` | 1200 × 440、60 帧、6 秒循环的概念动效；固定文字、单个连续移动光点。 |
| `learning-loop-still.png` | 同一动效的静态版本，README 提供直接入口。 |
| `source/generate-learning-loop.py` | 动效及静态图的可重复生成脚本；仅维护视觉资源时使用 Pillow。 |

所有图形与动效在本仓保存，无外部图片服务、追踪脚本或网页运行时。SVG 不含脚本、外部字体或外部资源。GIF 不代表实时成绩、达标比例或当前学员进度。

重新生成动效：

```text
python docs/visuals/source/generate-learning-loop.py
```

默认读取系统 DejaVu 字体目录。其他环境可将包含 `DejaVuSans.ttf`、`DejaVuSans-Bold.ttf`、`DejaVuSansMono.ttf` 的目录作为第一个参数。Pillow 仅用于这份视觉维护脚本，不是英语教学技能依赖。

早期封面和状态图保留供历史文档引用；当前 README 使用上表的新视觉资源。
