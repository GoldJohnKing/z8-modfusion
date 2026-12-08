# r17 合成固件 z8-qemu 引导冒烟（P2 Task 16）

日期：2026-12-09。被测产物：`build/aio/main.main`
（SHA-256 `3674d014…`，见 freeze-r17.md）。

## 一、引导冒烟（自主，已通过）

调用 `z8-qemu/tools/run_native.py`（只调用不修改）头 less 运行
（无 `--port`，无 Web 控制台，无任何 UI 交互；符合本仓 AGENTS.md
的自主冒烟边界）：

```
run_native.py --firmware build/aio/main.main \
  --experimental-main-sha256 3674d014…（钉内容） \
  --mcu .local/firmware/EX.bi --qemu .local/build/qemu-system-aarch64 \
  --raw .local/sensor-14bit.raw --output <fresh> --seconds 120
```

门禁（`src/z8aio/smoke.py::boot_smoke`，测试
`tests/test_smoke.py::test_boot_smoke_final_package`）与结果：

| 门禁 | 结果 |
|---|---|
| 引导检查全过 | ✅ 208 项全过（与 Nikon_Z8_RE 记录的 208 一致；门禁下限 200） |
| 干净退出 | ✅ error=None、owned_qemu_stopped、无 unexpected stop |
| 零 panic | ✅ stderr 与 6 路 EX 串口日志零命中 |
| 零 Z8_UNKNOWN | ✅（「no unmodeled MMIO」检查项通过） |
| 拍摄就绪 | ✅ 末采样 raw pipeline 100 帧、scanout 32 帧、switch 2 帧、未掉电 |

变长 MAIN（81,856,277 B = 81,807,709 + card-wav 追加 48,568）经
z8-qemu 钉版 ac94090 的 grown-main 加载路径（loader 置于 0x40160000）
完整引导，A53 四核 + EX MCU 全部到场。这正是变长容器的格式门禁。

## 二、拍摄/录像功能冒烟（待用户确认按键序列）

按本仓 AGENTS.md 的 z8-qemu 交互规则，菜单导航、按键与快门类验证
必须先向用户报告方案并获确认才能执行。以下为拟定步骤（Task 17
人工核验清单的机器侧部分）：

1. **HE 拍照（/capture 路线）**：`run_native.py --port <web端口>
   --card <新虚拟卡> --native-controls --contact-replay
   tools/native-he-capture-contacts.json --experimental-he-still
   --experimental-preparation-profile --experimental-capture-selector5
   --experimental-timed-single --experimental-shared221
   --experimental-boundary-inputs --experimental-sensor-source-clock
   --experimental-yuv-channels --experimental-movie-selector16`
   （z8-qemu 文档 native-he-stills.md 的「reproduce original EX
   capture」既有固定序列）。注意：合成固件的照片菜单在 a16 后插入了
   spaf 行（行 17），若接触序列里含 a17 之后的菜单下移，需用户在
   Web 控制台人工微调或确认调整后的序列。
2. **短录像**：Web 控制台（`--port`）由用户以原生 Movie 模式触发
   Record/停止，或用户提供确认的固定 /button 序列后代跑。
3. 上述两项通过后，才进入真机分阶段刷写讨论。

## 三、结论

引导冒烟（208/208、零 panic、零 Z8_UNKNOWN、干净退出、拍摄就绪）
通过；本合成变长固件获得 z8-qemu 侧的第一道完整门禁。拍照与录像
级验证按上节方案待用户确认后执行。
