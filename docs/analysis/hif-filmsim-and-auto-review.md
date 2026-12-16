# HIF 静照胶片颗粒与 HDF 不生效、拍后自动回看无效果及 XM6 工具链分析

日期：2026-12-13。分析对象为本项目底座 `build/base-r17/main.main`（SHA-256 `9be010ef…`，上游 `YCX81/fenestra-z8` v71.7-r17）、最终合成镜像 `build/aio/main.main`（SHA-256 `9df464f8…`，版本 05.00.p1）、原厂 C 3.11 镜像 `build/inputs/stock_main.bi`（加载基址 `0x40160000`），以及上游 `YCX81/fenestra-z8` 分支 `z8-c311`（含 v71.7-r31 提交链至最新提交 `ee81d18`）。本文记录现象、归属核查、原厂固件反编译根因、上游核实结果、本地补丁可行性、CEVA-XM6 工具链本地部署调研以及未验证项。本文不改动任何固件产物。

术语：

- NV16 指 8 位半平面 4:2:2 YUV 像素格式，亮度平面 Y 独立存放，色度平面 CbCr 交错存放，色度高度与亮度相同。
- NV12 指 8 位半平面 4:2:0 YUV 像素格式，色度高度为亮度的一半。
- 3-in-4 打包指每 4 字节（32 位字）顺序存放 3 个 10 位像素采样并留 2 位填充，行跨度按 `align64(ceil(width * 4 / 3))` 对齐。
- HEVC Still 指相机内部专用于静态 HIF 照片编码的硬件 HEVC 服务（`BHevcStillService`，驱动名 `AHevcStillDriver`）。
- Layer 0 指相机取景时的底层直通显示层，位于图形叠加层之下。
- Class 0x24 指 Z8 固件内存管理器中用于照片大块缓冲分配的 0x24 号分区。
- D-cache 指 ARM CPU 的数据缓存，CPU 写入后必须清理到主内存，硬件 DMA 才能读到新数据。
- XM6 DSP 指 EXPEED 7 处理器内置的 CEVA-XM6 视觉矢量数字信号处理器。
- IDM 指 CEVA-XM6 片内高速数据内存（容量 256 KiB，零等待访问）。
- CEVA-ToolBox 指 CEVA 公司提供的闭源商业开发套件，包含 XM6 编译器、链接器与仿真器。
- EULA 指最终用户许可协议。

## 一、现象来源

两项现象均来自 05.00.p1 实机拍摄观察。

1. 拍摄 JPEG 照片时，胶片颗粒与高光柔焦 HDF 均正常生效。启用 NikonFirmwarePatch 的 SDR HEIF 功能或原厂 HLG 模式拍摄 `.HIF` 照片时，胶片颗粒与 HDF 仅在实时取景预览中生效，保存得到的 `.HIF` 文件没有这些效果。
2. 预览效果在实时取景中生效，在拍摄完成后立即自动触发的图像查看（拍后自动回看）中不生效。用户必须手动按下 Playback 按钮切入回看界面，才能看到已写入 JPEG 文件的颗粒、HDF 或 3D LUT 效果。

## 二、归属核查

结论是两项现象均源于上游 `YCX81/fenestra-z8` 的既有设计范围，本仓库整合没有引入回归。依据如下。

1. 逐字节比对 `build/base-r17/main.main` 与 `build/aio/main.main`，共有 624 处差异区间，全部落在 PCNNP 模型权重、`spaf` 单点主体侦测、`z8-card-wav` 及其追加区、三方调用链和身份标识区。
2. 扫描 `build/aio/report.json` 的全部写入区间，与以下关键区间全部零交集：
   - fenestra 的 14 个静照钩子位点（`0x40ea44d0` 到 `0x40eb02dc`）与 `.filmsim` 代码区（`0x409b0000` 到 `0x409d8000`）。
   - 6 个实时取景 Layer 0 钩子位点（`0x40e9a540`、`0x40cd862c`、`0x40cd72a4`、`0x40cd72d4`、`0x40d67328`、`0x40d67340`）。
   - 自动回看钩子位点 `0x40407f84`。
   - 内嵌 NikonFirmwarePatch v0.5.1 的 SDR HEIF 代码区（`0x40af8000` 到 `0x40afa000`）及其拍照和回放位点（`0x40ec8d24`、`0x40c98dd4`、`0x40ea7ed0`、`0x40cb9d8c`、`0x4063d468` 等）。
3. 解码 `build/aio/main.main` 中的分支目标指令，确认 Job 1 主 JPEG 钩子（`0x40eaeb8c` 指向 `0x409ce07c`）、缩放与清理钩子（`0x40eaafc0` 指向 `0x409cda68`，`0x40ea44d0` 指向 `0x409cdcbc`）、Layer 0 钩子（指向 `0x409e7c24` 一带）、自动回看钩子（`0x40407f84` 指向 `0x401e2738`）及 SDR HEIF 钩子（指向 `0x40af8xxx`）均完整保留且与底座一致。

## 三、现象一成因：HIF 保存文件无颗粒与 HDF

两个相互独立的机制共同导致 HIF 保存文件没有颗粒和 HDF。

### 3.1 编码路径分流，HEVC Still 链路未挂钩

fenestra 在 `work/filmsim/patch_photo_v69.py` 中安装的 14 个静照钩子里，所有 6 个编码调用点（`0x40eaeb8c` 主 JPEG、`0x40eaf554` Job 2 NEF Basic 预览、`0x40eaf7d4` 次预览、`0x40eafe58` 中尺寸 JPEG、`0x40eb00ec` 小尺寸 JPEG、`0x40eb02dc` 160x120 缩略图）都指向 JPEG 硬件编码入口 `FUN_40e82090`（内部调用 `FUN_40c9b648`，出错码 `0x55` 即 Err 85）。

反编译原厂 C 3.11 镜像证实，启用原厂 HLG 或 NFP SDR HEIF 时，元数据容器标志 `M + 0x2fc` 为 1（NFP 的 `f2_snap` 在 `0x40ec8d24` 把 SDR 模式的 0 改为 1）。三个判定函数 `FUN_41059014`、`FUN_4105903c`（JPEG 主图）和 `FUN_41059068`（HEIF 主图）据此分流。HIF 拍摄依然执行 `0x40eaafc0`（硬件缩放）、`0x40eab768`（160x120 缩略图）和 `0x40ea44d0`（清理），但主图与预览图编码跳过 `0x40e82090`，转入同模块中的 HEVC Still 入口 `FUN_40e81dcc`（`BHevcStillService`，服务号 `0x422b0001`，调用 `FUN_40c96e58` 与硬件寄存器 `0x16020000`，打包出错码 `0x53` 即 Err 83）。

全镜像扫描确认 `FUN_40e81dcc` 在静照拍摄管线中共有 4 个调用点，fenestra 在这些位置均无挂钩。

| 调用点 | 所在函数 | 源描述符地址 | 用途与输出槽（`output = *(R + 0x6a8)`） |
|---|---|---|---|
| `0x40eaf0b0` | `FUN_40eaef20` | `*(R + 0x688) + 0x30` | 主 HIF（L/M/S），编码进 64 MiB 暂存区，随后由 `FUN_40eb0844(ctx, 0)` 打包至 `output + 0x1b8` |
| `0x40eb0618` | `FUN_40eb04c8` | `*(R + 0x690) + 0x30` 或 `*(R + 0x688) + 0x30` | 卡槽 2 主 HIF，同时把前一张 320x212 缩略图打包至 `output + 0x578` |
| `0x40eb0aa8` | `FUN_40eb0844` | `*(R + 0x6a0) + 0x48` | 1080p 预览图 HEVC（3:2 为 1620x1080），`mode=0/1/2` 分别对应主 HIF、NEF 内嵌 HEVC 预览与卡槽 2 HIF |
| `0x40eb0f2c` | `FUN_40eb0c5c` | `*(R + 0x6a0) + 0x20` | 320x212 缩略图 HEVC（3:2），`mode=0/1/2` 同上，其中 `mode=1` 通过 `FUN_40e81f88` 输出 Annex-B 码流 |

注：HIF 文件中的 160x120 EXIF 缩略图仍在 `FUN_40eafb9c` 第 243 行（`0x40eb02dc`）由 JPEG 引擎从 `*(R + 0x6a0) + 0x70`（8 位 NV16）编码，同函数的中、小尺寸 JPEG 循环在 `M + 0x2fc == 1` 时跳过。另外 `FUN_40e81b60` 为同步 HEVC 编码入口，供 `FUN_40eb3600`（机内 RAW 处理或润饰保存）使用。

### 3.2 像素格式门控拒绝 10 位 4:2:0 描述符

HIF 与 JPEG 共用完全相同的 0x28 字节图像描述符结构（对应 fenestra 的 `struct z8_photo_descriptor`）和 `*(R + 0x688)`、`*(R + 0x690)`、`*(R + 0x6a0)` 槽位。但在 `work/filmsim/src/photo/z8_photo_source.c` 第 33 行，`z8_photo_nv16_spans()` 写死了格式检查：

```c
if (d->format != 1 || d->layout != 0 || d->origin_x || d->origin_y)
    return Z8_PHOTO_LAYOUT_UNSUPPORTED;
```

反编译原厂生产侧（`FUN_4105f738`、`FUN_4105f864`、`FUN_4105f990`）与消费侧（`FUN_40e81c08`、`FUN_40c98b24`、`FUN_40c98da4`、`FUN_40c5c884`）证实，HIF 缩放输出的描述符与 JPEG 不同，见下表。

| 偏移 | 字段 | JPEG（`M + 0x2fc == 0`） | HEIF（`M + 0x2fc == 1`） |
|---|---|---|---|
| `+0x00` | `format` | `1`（4:2:2 半平面） | `2`（4:2:0 半平面） |
| `+0x04` | `layout` | `0`（8 位） | `1`（10 位，缩放前 `*(R + 0x688)` 为 `3` 即 12 位 4:2:2） |
| `+0x08` | `y_stride` | `align64(width)` | `align64(((width << 2) | 2) / 3)`（3-in-4 打包） |
| `+0x0a` | `uv_stride` | 等于 `y_stride` | 等于 `y_stride`（`FUN_40c98b24` 强制校验） |
| `+0x0c..0x12` | 宽高 | 有效宽高与存储宽高 | 主图 L 为 8256x5504，预览为 1620x1080，`thmb` 为 320x212 |
| `+0x18` | `y_address` | 36 位物理 DMA 地址，512 字节对齐 | 36 位物理 DMA 地址，512 字节对齐 |
| `+0x20` | `uv_address` | `align32(y + y_stride * h)` | `align32(y + y_stride * h)`，色度平面高度为 `h >> 1` |

以 L 尺寸 8256x5504 为例，`y_stride = uv_stride = 11008` 字节，总帧大小 `11008 * 5504 * 1.5 = 90,882,048` 字节（约 86.67 MiB），与 `FUN_410483cc` 分配的池大小 `0x56ac000` 逐字节吻合。该描述符一进入 `plan_group()` 就会被 `z8_photo_nv16_spans()` 拒绝并以 `Z8_NFSP_SOURCE_SPAN` 整张旁路。

### 3.3 实时取景预览为何仍有效

实时取景预览由 `work/lut_preview/layer0_provider.c` 挂钩 Layer 0 的 6 个显示位点实现，直接处理 ISP 输出的 8 位 NV12 取景帧（LCD 1024x682、EVF 1280x852），不读取静照容器标志 `M + 0x2fc`。因此切到 SDR HEIF 或 HLG 后，取景画面依然会叠加颗粒和 HDF。

## 四、现象二成因：拍后自动回看无效果、手动按 Playback 有效果

### 4.1 自动回看走图形层，且 fenestra 回看钩子不改画面

反编译 `FUN_40407b80`（`0x40407f84`）证实，拍摄完成后事件 `0x4080021` 写入邮箱槽 `0x1c`。当相机设置「图像查看」（属性 `0x2000408`）为开或仅显示屏开启时，`FUN_40407b80` 调用 `FUN_403878f8(0xa0282dab8, 0x40001)` 切入回放视图（View ID 2，模式 5，手动按 Playback 的切换码为 `0x40000` 或 `0x40002`），并调用 `FUN_403968cc` 停止实时取景。

自动回看与手动回放共用同一套渲染函数 `FUN_407ce018` -> `FUN_407d2ea8` -> `FUN_4031d058` -> `FUN_402ea024`，把画面绘制到 YYUV+A 图形层（`*desc = 1`），不经过实时取景的 Layer 0（`*desc = 0`）。fenestra 的 `layer0_provider.c` 在 `visible()` 和 `worker_layout()` 中也明确要求当前视图等于取景视图且不处于静照拍摄期。

fenestra 在 `0x40407f84` 挂钩的 `live_review_pop()`（`work/src-fix37/runtime.c` 第 182 到 196 行）只做一件事：当实况短片后卷尚未写完时返回 0 延迟回看弹出，防止黑屏死机。其余情况原样调用原厂 `FUN_403deca8`，不对回看图像做任何处理。

### 4.2 `FUN_407ce018` 的四级取图优先级决定是否显示效果

反编译 `FUN_407ce018` 和 `FUN_40e9cfac` 证实，回放渲染器先调 `FUN_407d1b38` -> `FUN_40e9cfac`，用 `FUN_40ea106c` 在内存拍摄队列（`0xa03b83610`、`0xa03b836d0`、`0xa03b83710`）中查找刚拍下的照片对象 `R`，按以下四级顺序取图。

1. 优先级 1（`0x40e9d2ac` 到 `0x40e9d2e8`）：若内存里未编码的 YUV 缓冲 `*(R + 0x688)` 或 `*(R + 0x690)` 尚未释放，直接交由 `FUN_40eae640` 或 `FUN_40eade18` 调硬件缩放器上屏，不经过任何编码器。
2. 优先级 2（`0x40e9d2ec` 到 `0x40e9d308`）：若原 YUV 已释放但 `R` 仍在写卡队列，改由 `FUN_40ead948` 解码内存中的已编码缓冲 `*(R + 0x6a8)`（JPEG 调 `0x40e822a0`，HEVC 调 `0x40e81e48`）。
3. 优先级 3（`0x40e9d318` 到 `0x40e9d338`）：从内存 RAW 缓冲 `*(R + 0x3a0)` 重显影。
4. 优先级 4（`FUN_407ce018` 第 290 到 365 行）：当 `FUN_40ea44d0` 已把 `R` 清理出内存队列后，`FUN_40ea106c` 返回空，渲染器回退到 `FUN_407d282c` 与 `FUN_407d1950` 读取并解码存储卡上的最终文件。

fenestra 的照片调度器（`z8_native_filmsim_photo.c`）坚持对原厂显影缓冲零修改：它把像素拷入 Class 0x24 私有副本完成调色，只在 JPEG 编码器 `0x40e82090` 被调用时临时替换描述符指针。由此产生三条路径的差异：

| 路径 | 实际图像源 | 显示结果 |
|---|---|---|
| 实时取景 | ISP 实时 8 位 NV12 帧经 Layer 0 渲染 | 有 LUT、HDF 与颗粒 |
| 拍后自动回看 | 命中优先级 1，读取未编码内存原缓冲 `*(R + 0x688)` / `*(R + 0x690)` | 无效果（原缓冲始终未调色，拍摄 JPEG 时同样无效果） |
| 手动按 Playback | 内存队列已清空，命中优先级 4，解码存储卡上已保存的文件 | JPEG 有效果（已编入文件）。HIF 无效果（编码链未挂钩）。RAW+JPEG 若解码到因开启颗粒而旁路的 Job 2 NEF Basic 预览也可能无颗粒 |

## 五、上游 v71.7-r31 核实结果

检查 `https://github.com/YCX81/fenestra-z8` 截至 2026-12-13 的分支、提交记录、文档和 issue 列表，结论是上游新版本 v71.7-r31 未解决上述两个问题，也没有解决倾向。

1. 版本与分支状态：仓库仅在 `v71.7-r7` 和 `v71.7-r17` 打过 git tag，r25 和 r31 为 `z8-c311` 分支上的提交状态。r31 对应 2026-12-04 提交链 `75c68bd` 到 `a2bd99b`，之后仅有 `ee81d18`（2026-12-08）修改英文 README 截图。
2. 代码对比：`patch_photo_v69.py` 在 r17 与 r31 之间逐字节相同，仍是完全一致的 14 个 JPEG 钩子。`z8_photo_nv16_spans()` 仍只放行 `format=1, layout=0`。`live_review_pop`（`0x40407f84`）未变化。r26 与 r27 的改动集中在 Live 中大颗粒核和三风格 HDF，整个运行时源码树中没有任何 HEIF、HIF 或 HLG 静照调色代码。
3. 文档与 issue：r31 的 `docs/features-and-usage.zh-CN.md` 第 182 行仍只覆盖 JPEG、取景和实况，实况代码 `work/src-fix37/runtime.c` 在收到 `.HIF` 票据时仍以 `EV_MUX_ABORT`（`0x484946`）中止。仓库公开 issue 仅有 #2（LUT 页面黑色露边），PR 仅有已关闭的 #1，没有任何针对 HIF 颗粒/HDF 或自动回看的计划与 TODO。

## 六、本仓库打补丁的解决方法与可行性评估

在本仓库以独立静态叠层实现修复具有技术可行性，不需要修改 `refs/fenestra-z8` 子模块，也不破坏已冻结的 `BASE_MAIN_SHA`。

### 6.1 已有有利条件

- 管线与结构体共享度高：HIF 同样走 `0x40eaafc0`（缩放）、`0x40eab768`（缩略图）和 `0x40ea44d0`（清理），且与 JPEG 共用相同的 `*(R + 0x688)`、`*(R + 0x690)`、`*(R + 0x6a0)` 0x28 字节描述符槽位。HEVC Still 静照编码调用点仅有 4 处，挂钩面清晰。
- 具备充足的代码空间与参数复用入口：`build/aio/main.main` 在 `0x408b0000` 到 `0x40c00000` 区间还有多段 30 到 58 KiB 的全零空闲代码区（例如 `0x40a4168c` 到 `0x40a50000` 约 58.4 KiB）。`build/base-r17/stage1/stage1-ranges.json` 已固定导出 `filmsim_runtime_photo_config`、`filmsim_runtime_photo_slot`、`z8_fs_plat_*` 等函数地址，独立叠层可直接读取 `filmsim.wlm` 的当前参数和卡上已加载的 `ZF_GRAIN.BIN`，无需另做菜单。

### 6.2 针对现象二（JPEG 拍后自动回看）的解决方法

有两种低成本实现，均可优先在 `z8-qemu` 中验证：

1. 挂钩 `FUN_40eae640` 和 `FUN_40eade18` 替换描述符（推荐）：正常拍摄序列中，`0x40eab768`（`z8_np_hook_thumbnail`）已同步阻塞等待 `z8_nfsp_worker` 达到 `Z8_NFSP_READY`，而通知事件 `0x40eae9c8` 在其之后发出。因此在自动回看调用 `FUN_40eae640` 或 `FUN_40eade18` 时，把传给硬件缩放器的源描述符指向 fenestra 已渲染好的 Class 0x24 私有副本即可。该方法零额外像素计算，且继续保持原缓冲零写入。
2. 挂钩 `FUN_40e9cfac`（`0x40e9d2ac`）跳过优先级 1：当颗粒、HDF 或 3D LUT 启用时，直接跳过内存未编码 YUV 路径，让自动回看走优先级 2（内存已编码结果）或优先级 4（存储卡文件）。实现更简单，代价是回看弹出稍慢。

### 6.3 针对现象一（HIF 接入颗粒与 HDF）的解决方法

有两种挂钩窗口可选：

1. 原地处理窗口（推荐）：在 `0x40eaafc0` 硬件缩放完成后、`0x40eab768` 开始前，对 `M + 0x2fc == 1` 的 10 位 4:2:0 缓冲做单次原地处理。访问方式是通过原厂映射关系 `cpu_va = dma_pa + 0x400000000`（`FUN_41186718` 证实）读之前调用 `FUN_40d2b940` 失效 D-cache，写完后调用 `FUN_40d2b9c8` 按小于 `0x88000` 字节分块清理 D-cache 加 `dsb sy`，并对每张照片打已处理标记防止二次处理。这样做几乎不额外占用约 90 MiB 的 Class 0x24 内存池（仅需约 600 KiB 运算工作区），不触碰独立的 NEF RAW 缓冲 `*(R + 0x3a0)`，同时让主 HIF、卡槽 2 HIF、1080p 预览、320x212 缩略图、160x120 EXIF JPEG 缩略图和拍后自动回看一次全部生效。风险在于若中途断电或强制取消，原缓冲会残留半幅已写数据。
2. 编码前私有副本替换窗口（备选）：仿照 JPEG 方案，在 `FUN_40e81dcc` 的 4 个调用点替换为 Class 0x24 私有副本。中止时原缓冲完好，但额外占用约 90 MiB 内存池，且需配合 6.2 节的回看挂钩才能让自动回看显示效果。

### 6.4 主要工程难点与风险

1. 10 位 3-in-4 位序必须靠真机单次采样确认：反编译确认了线性双平面 10 位 4:2:0 与 3-in-4 打包，但固件中没有任何 CPU 函数直接拆包 `layout == 1` 像素（缩放器 DMA 直通 HEVC 硬件 DMA）。32 位字内 3 个 10 位采样的比特顺序（低位起 `s0 | s1<<10 | s2<<20` 还是高位起 `s0<<22 | s1<<12 | s2<<2`）以及色度平面 Cb/Cr 顺序无法纯静态确定。`z8-qemu` 在 `nikon-z8-lab.c` 第 20864 行只桩掉了 `0x160207f8/7fc` 的启动初始化字，没有仿真活跃 HEVC Still 编码器，因此必须用一次真机只读探针导出数行像素确认。
2. ARM A53 10 位内核开发与色彩空间差异：无 XM6 商业编译器时，10 位算法需在 ARM Cortex-A53 上用 NEON 实现。胶片颗粒仅作用于 Y 平面（约 60.6 MB），建议优先使用 Sharp 差值模糊模式以保留底图 10 位灰阶精度。HDF 作用于 Y 和 UV（约 90.9 MB），NFP SDR HEIF 使用 BT.601 矩阵与 sRGB 传递曲线，只需把 8 位查找表扩展到 10 位。原厂 HLG 模式使用 BT.2020 矩阵与 ARIB STD-B67（HLG）传递曲线，必须按色调模式切换逆光电转换与色彩矩阵，否则高光扩散阈值和色彩会偏移。
3. 写入耗时增加：4540 万像素的 10 位帧在 A53 上纯 CPU 处理（尤其同时开启 HDF 与颗粒）比 XM6 慢，单张写入耗时可能增加数百毫秒到 1 至 2 秒以上，需参考 fenestra 的 `smp.c` 做多核分片，并在高速连拍时评估是否降级旁路。
4. HEVC 码流容量上限与 `Err 83` 风险：高强度颗粒会显著拉高高频噪点与编码体积。`FUN_40c96eb4` 在把 HEVC 输出拷入最终输出槽 `*(R + 0x6a8)` 时检查容量，超限返回错误 5 并触发 `Err 83`（`FUN_40eb5aec(0x53, ...)`，对应 JPEG 的 `Err 85`）。因此必须在真机上用高细节画面加最高颗粒档位压测，必要时像 JPEG Job 2 那样对 `mode=1` 的 NEF 内嵌 HEVC 预览加颗粒旁路保护。

### 6.5 建议的分阶段实施顺序

1. 第一阶段：单独修复 JPEG 拍后自动回看（挂钩 `FUN_40eae640`/`FUN_40eade18` 或 `FUN_40e9cfac`），先在 `z8-qemu` 验证。
2. 第二阶段：构建只读内存探针，在真机拍摄一张 HIF 并导出 `*(R + 0x688)` 前几行数据，确认 3-in-4 位序和 Cb/Cr 排列。
3. 第三阶段：实现 HIF 10 位胶片颗粒（仅 Y 平面，不涉及色彩矩阵），完成真机画质、耗时与 `Err 83` 压测。
4. 第四阶段：补齐 HIF 10 位 HDF（先完成 NFP SDR 的 BT.601/sRGB，再补齐原厂 HLG 的 BT.2020/STD-B67）。

## 七、CEVA-XM6 工具链本地部署调研与替代路线

### 7.1 工具链获取现状

本地无法通过公开或开源渠道部署 CEVA-XM6 工具链，只有持有 CEVA 公司正式商业授权与安装包时才能部署。

| 维度 | 调研事实 |
|---|---|
| 官方工具链 | CEVA-ToolBox 是唯一能编译 CEVA-XM6 代码的套件，包含私有 LLVM/Clang 编译器、链接器、静态检查器 `rcheck` 和仿真器 `dcli`。产品说明注明支持 Windows 与 Linux，但采用单机或网络许可的纯商业授权，无公开下载，无免费评估版。 |
| 许可声明 | `refs/fenestra-z8/.../work/xm6_coexist_src/xm6_z8_target.xml` 头部包含 CEVA 完整授权声明，要求获得书面授权并签署 EULA 后方可下载、安装和使用。VS Code 插件 `Ceva-Toolbox-Studio` 也要求本地已安装带授权的 CEVA SDK。 |
| 上游编译环境 | YCX81 在 Windows 主机使用 CEVA-ToolBox V18.0.3（内置私有 `clang++ 7.1.0`，参数 `--target=cevaxm6-unknown-unknown-elf -mcpu=rtlv1.2.0 -mfp=1 -mvfp=0 -mnonlinear=2`，工具在 `C:\CEVA\CEVA-ToolBox_Tools\cevatools\bin`）预编译 Slot 39/40/41，产物由 `patch_xm6_elf0_stage0.py` 按 16 字节块倒序注入 `z8_xm6_elf0.elf`。仓库 `from-stock-v71r7/README.md` 明确写明因无开源 XM6 编译器才提供预编译产物，并提供 `--no-xm6` 开关走纯 ARM NEON。 |
| 开源生态 | 上游 LLVM、GCC、binutils 均无 CEVA-XM6 后端。`AV-Ghidra-SLEIGH-CEVA-TeakLite` 仅面向音频核 TeakLite，`seewa-eks` 仅涵盖老式基带核的原始汇编枚举，`YCX81/z8-qemu` 的 `nikon-expeed-dsp-boot.h` 明确不执行 CEVA 指令。社区没有可用的 XM6 编译器或汇编器。 |

### 7.2 即使持有授权仍存在的原厂 ELF0 约束

若开发者持有合法的 CEVA-ToolBox V18.0.3（或兼容版本），可直接复用 `refs/fenestra-z8` 中的 `z8_elf0_coexist.ld`、`xm6_z8_target.xml` 和 `patch_xm6_elf0_stage0.py`。但在现有 `z8_xm6_elf0.elf` 中扩展 HIF 10 位内核还面临两项硬约束：

1. 空间余量极小：`.text.z8fx`（DRAM `0x418c4580` 到 `0x418eb000`，上限 158,336 字节）已被现有 Slot 39/40/41 占用 147,424 字节，只剩 10,912 字节（约 10.7 KiB）。IDM 中的 `.rodata.z8fx` 已占 1,952 字节，距 `__STACK_SECT`（`0x0003d000`）只剩 3,104 字节硬上限。新增完整的 10 位颗粒与双模式 HDF 很可能超出上限，需要裁剪现有内核。
2. 底座一致性影响：重写 `z8_xm6_elf0.elf` 会改动 Stage 0 底座固件，导致本项目已冻结的底座哈希失效。

### 7.3 无商业工具链时的两条替代路线

1. ARM Cortex-A53 NEON 原生 10 位实现：不依赖 XM6 工具链，可直接支持 10 位 3-in-4 打包、SDR BT.601/sRGB 与 HLG BT.2020/STD-B67，配合原地处理几乎不占额外内存池。缺点是单张写入速度慢于 XM6。
2. 复用底座已编译的 XM6 8 位内核做差值叠加：已编译的 Slot 39 支持 8 位单亮度平面颗粒，Slot 41 的 `STILL_GENERAL` 模式支持最高 4540 万像素的 8 位 NV12（4:2:0）HDF。ARM 侧可把 10 位帧右移拆成临时 8 位拷贝交 XM6 硬件计算，再把有符号变化量 `(out8 - in8) << 2` 加回原 10 位像素，保住底图的 10 位平滑过渡。局限是需多占 45 到 68 MiB Class 0x24 临时内存与额外 D-cache 刷新，且 Slot 41 固定按 BT.601 与 sRGB 计算，无法准确适配原厂 HLG 色彩空间。

## 八、证据等级与未验证项

已证实项：

- 底座与 05.00.p1 合成镜像的逐字节比对与 `report.json` 写入集扫描。
- 原厂 `stock_main.bi` 中 `FUN_40e82090`（JPEG）、`FUN_40e81dcc`（HEVC Still）全部 4 个调用点、`FUN_4105f738` 等 0x28 字节描述符构造、以及 `FUN_407ce018` / `FUN_40e9cfac` 自动回看四级取图优先级的反编译分析。
- 上游 `YCX81/fenestra-z8` `z8-c311`（至 `ee81d18`）的源码比对与 CEVA-ToolBox V18.0.3 商业许可核查。

未验证项：

1. 10 位 3-in-4 打包在 32 位字内的精确比特顺序和色度平面 Cb/Cr 顺序，需真机单次采样确认。
2. 强颗粒（6 级大颗粒）叠加到高细节 HIF 画面时是否触发 `Err 83`，以及 A53 NEON 10 位单张实际耗时，需真机实测。
3. 纯 r17 裸固件的真机对照测试未执行，当前归属依据为镜像逐字节无差异与源码静态分析。

上游 issue 已于 2026-12-13 提交，地址是 <https://github.com/YCX81/fenestra-z8/issues/3>。

## 九、r32 的处理（2026-12-15）

上游 V71.7-r32（tag `v71.7-r32`，提交 `c027a6b`）声称修复了本文的两个现象，本项目已把底座换成 r32。下面是上游源码里的做法与本项目的确认状态。源码路径在 `research/z8-live/build-tools/livediag/feat-onemov/v71r7-nofenestra/work/` 下，行号以 r32 为准。

现象一（10-bit HIF 的颗粒与 HDF）：r32 在 `filmsim/src/photo/photo_hooks.c` 第 465 到 512 行新增 `z8_np_hook_hevc_start`、`z8_np_hook_hevc_finish`、`z8_np_hook_hevc_sync` 三个钩子，挂在 `0x40EAF0B0` 到 `0x40EB3704` 之间的 9 处 HEVC 编码调用上。做法是 HIF 静态编码时临时换入调色后的平面描述符，编码结束后按硬件结果收尾。上游称 10-bit HLG `.HIF` 与 HLG+RAW 的 XM6 处理改成了 SIMD 加异步 DMA，并把 `FILMSIM_PHOTO_TIMEOUT_US` 改成 4,000,000 微秒。超时只影响走 NFSP 的照片（10 位 HIF、RAW 单拍、RAW 预览应用不是关闭的 RAW+JPEG），超过 4 秒的照片取消调色，原片保留。

现象二（拍后自动回看）：r32 在 `photo_hooks.c` 第 437 行新增 `z8_np_hook_review_scaler`，挂在 `0x40EAE0E4` 与 `0x40EAE7BC`。策略是 0 毫秒不阻塞，只认已经就绪的调色副本，没有就显示原厂画面。第 4.2 节的四级取图优先级没有改，改的是回看缩放时能否拿到调色副本。

与本文第六章的关系：第六章评估的本地补丁方案不再实施。用户已于 2026-12-15 决定废弃「JPEG 拍后自动回看」设计，原因是上游 r32 已处理这个问题。

确认状态：以上都是上游源码与上游 README 的说法，上游 r32 的 `physical_camera_verified` 是 `false`。本项目在 z8-qemu 里只做了引导、文本链与读卡的自动化检查，拍照与编码路径没有触发。两个现象在 r32 整合版本上的实际效果归真机阶段 D8，D8 通过前，README 与用户指南把这两条写成「上游声称已修复，待真机确认」。

2026-12-15 真机结果（Build ID `0xF9CAEA98`，用户报告，不是严谨的全覆盖测试）：

- 现象一（HIF 照片没有颗粒与 HDF）没有解决。用户报告胶片颗粒与 HDF 对原厂 HLG 照片和 NFP 的 SDR HEIF 照片不生效，或者时生效时不生效。测试时卡上有没有 `ZF_GRAIN.BIN` 没有记录，所以动态 Zf 颗粒本身在真机上是否生效没有结论。README 与用户指南已把这一条改写为已知问题。
- 现象二（拍后自动回看没有效果）没有单独结论。用户没有单独报告这一项，保持待确认。
- 新观察：连续拍摄 JPEG 时 HDF 时而生效、时而不生效，一组连拍里只有部分照片带 HDF。r31 底座上启用 HDF 后连续拍摄会让相机假死、不响应用户操作，这个问题在本版没有再出现。用户推测原因是处理队列排满后，新照片被直接丢弃、不再处理。这是推测，没有证实。下一步要读 r32 的后台处理代码，核对队列满了以后的分支。
- S&Q 视频无法在机内回放的问题在本版没有再出现。
