# NFP v0.5.1 × fenestra r32 底座等价审计

配方位点总数：1323；已覆盖：1312；NFP 自身未落地：11；真缺口：0。
覆盖内字节分歧：275 处（底座内嵌 NFP 与 v0.5.1 参考字节不同，位覆盖≠字节等价，见下）。

判定规则：位点的 NFP 参考产物字节 ≠ 原厂字节且底座字节 ≠ 原厂字节 → 已覆盖；NFP 参考产物字节 = 原厂字节 → 配方未落地条目（无功能内容，不构成缺口）；NFP 落地而底座仍原厂 → 真缺口。

## 覆盖内的字节分歧

已覆盖的 1312 处中有 275 处底座字节与 NFP v0.5.1 参考字节不同。底座内嵌的就是 NFP v0.5.1（25fefa1）的重定位补丁包（from-stock-v71r7/README.md 对 assets/nfp_v050/ 的说明），不是另一个版本。差异来自重定位（fenestra 把 NFP 的单元放到不同地址，分支目标、取地址的高半部与指向单元的指针随之不同），另有 fenestra 自己加的两个包装函数。本审计只证明位点级覆盖（底座在这些位点有非原厂实现），不证明字节级或功能级等价。将来升级 NFP 时须先恢复底座内嵌 NFP 位点为原厂字节后再叠加新版。

## NFP 自身未落地条目（误报类，判定为无需覆盖）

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

无。全部落地的 NFP v0.5.1 配方位点在底座中均为非原厂字节（位点级覆盖；字节级差异见上节分歧说明）。
