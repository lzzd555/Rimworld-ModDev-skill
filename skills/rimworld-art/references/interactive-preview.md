# 本地交互试穿

用于多装备、多发型或多图层的离线对照。简单任务可直接看静态合成。先按 [Apparel 对位](apparel-alignment.md) 取得真实图层和方向变换，脚本不会推断游戏渲染参数。

在技能目录运行 Python 3.9+，输入与输出都放在加载与发行目录外。

```bash
python3 scripts/preview.py /path/review.json --allow-root /path/mod/Textures --out /path/review.html
```

下例只演示一面。数值为虚构样例，实际要填齐所需方向（含实际镜像显示）和变体。

```json
{
  "size": [512, 512],
  "directions": ["South"],
  "variants": [{
    "name": "短发 · 轻甲",
    "evidence": "内部试稿 · 对位记录 A，待核实",
    "views": {
      "South": [
        {"name":"身体","png":"body.png","matrix":[1,0,0,1,0,0]},
        {"name":"前发","png":"hair.png","matrix":[1,0,0,1,0,-5]},
        {"name":"头盔","group":"old","png":"old.png","matrix":[1,0,0,1,0,-5]},
        {"name":"头盔","group":"gray","png":"gray.png","matrix":[1,0,0,1,0,-5]},
        {"name":"头盔","group":"new","png":"new.png","matrix":[1,0,0,1,0,-5]}
      ]
    },
    "orbit": ["front.png", "side.png", "back.png", "other-side.png"]
  }]
}
```

- 每个变体代表一组身型、装备与发型。按方向从后往前列层。`matrix` 将源像素映射到预览画布左上角坐标，顺序为 `[a,b,c,d,e,f]`，即 `x'=ax+cy+e, y'=bx+dy+f`。绕锚点旋转、缩放、镜像需要先折算为矩阵。记录版本、图层顺序、变换来源及换算，`evidence` 填可追溯记录或明确标注未验证。
- PNG 相对清单目录定位。外部贴图使用绝对路径并重复指定必要的 `--allow-root`。可逐层填写 `sha256` 核对成品。页面内嵌所有输入，请私下查看，切勿上传或发行。输出必须是新文件。
- 同组同名层联动显隐与不透明度。默认显示 `common`（省略组名）和 `new`，可另开 `old` 和 `gray`。对照时开关同一部件或降低上层不透明度，单独检查时关闭其他版本。可选 `orbit` 为同尺寸预渲染 PNG 帧，拖动角度查看，独立于图层切换。
- 实际打开页面，逐方向、逐组合检查解码、合成、遮挡及小尺寸效果。页面使用最近邻采样和普通透明叠加，无法模拟特殊 shader 或动态节点。清单完整不证明变换正确，灰模和离线结果不能代替游戏截图。
