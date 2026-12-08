# NFP v0.5.1 × fenestra r17 底座等价审计

配方位点总数：1323；已覆盖：1312；NFP 自身未落地：11；真缺口：0。

审计口径：位点的 NFP 参考产物字节 ≠ 原厂字节且底座字节 ≠ 原厂字节 → 已覆盖；NFP 参考产物字节 = 原厂字节 → 配方未落地条目（无功能内容，不构成缺口）；NFP 落地而底座仍原厂 → 真缺口。

## NFP 自身未落地条目（误报类，判定：无需覆盖）

以下 11 条均为 opengate-nraw 的 i-menu reader 指向 active table 的候选改写，在 v0.5.1 四组全选的参考构建里未落地（产物与原厂逐字节相同），NFP 自身即无此内容，底座保持原厂字节为正确状态。

- `0x3799ac` (opengate-nraw: N-RAW i-menu reader -> active table codes_n)
- `0x3799b0` (opengate-nraw: N-RAW i-menu reader -> active table codes_h)
- `0x379adc` (opengate-nraw: N-RAW i-menu reader -> active table rows_n)
- `0x379ae0` (opengate-nraw: N-RAW i-menu reader -> active table rows_h)
- `0x37c2b8` (opengate-nraw: N-RAW i-menu reader -> active table rows_n)
- `0x37c2bc` (opengate-nraw: N-RAW i-menu reader -> active table rows_h)
- `0x3849d8` (opengate-nraw: N-RAW i-menu reader -> active table rows_n)
- `0x3849dc` (opengate-nraw: N-RAW i-menu reader -> active table rows_h)
- `0x3849ec` (opengate-nraw: N-RAW i-menu reader -> active table cond)
- `0x384c28` (opengate-nraw: N-RAW i-menu reader -> active table rows_n)
- `0x384c2c` (opengate-nraw: N-RAW i-menu reader -> active table rows_h)

## 真缺口与判定

无。全部落地的 NFP v0.5.1 配方位点在底座中均为非原厂字节，功能经 fenestra 内嵌层完整进入。
