# B 组审计报告：补丁冲突与依赖关系

目标提交 SHA：bb910332ce3c1de07455ee95c7489e95f5c188aa（基准提交 0e6bec1d602964cb2bbe11b15273f7b5775fd5b4）
审计时间：2026-12-15
审计组：B 组（补丁整合与内存布局，固件补丁开发工程师角色）
审计范围：fenestra、spaf、cardwav、z8aio/chain、z8aio/nraw、z8aio/spaf_defaults、z8aio/liveguard、z8aio/cwburst、z8aio/pcnnp、z8aio/qdata、z8aio/identity 全部层写入的两两求交；rules/reconciliation.json 逐条核对；skipped 51 条与 idempotent 10 条的处置语义；单写者白名单；应用顺序对结果的影响。

## 1. 结论摘要

1. 全部层的写入两两求交后，层与层之间的字节交集共 14 个位点，其中 11 个位点有且仅有一条对账条目，处置在执行语义上都正确。另有 3 个位点没有对账条目（AUDIT-B-01），都在被剔除的 spaf 直通桩钩子上，处置本身正确。
2. 对账表 25 条条目里，18 条字节区间条目对应真实交集，5 条字节区间条目不对应任何真实交集，2 条是 id 类条目。不对应交集的 5 条是说明性条目，合成器不检查这一方向。
3. skipped 51 条分 6 类，每类的处置都与对账表或剔除逻辑一致。idempotent 10 条里，6 条由同层先写入的 span 产生，3 条由底座同值产生，1 条由 z8aio/chain 先写入的链首字产生。顺序变异实验证明：把 card-wav 就地写入移到链之前，最终字节不变，只是该条从 idempotent 变为 skipped；把 spaf 的 patches 移到 spans 之前，构建在对账器处失败。
4. 单写者白名单 17 个区间逐项核对：11 个 SANCTIONED_MULTI_WRITERS 区间都有真实的多写者，5 个身份区间里 4 个有、1 个没有（0x410129D0 只是断言不写），尾部横幅区间有。按合成器口径重算的多写者字节共 69 个，全部落在白名单内，白名单外为 0。没有发现把真正的冲突放进白名单的情况。
5. 应用顺序有 3 类不变式：结果不变但分桶会变的（链与 card-wav 就地写入）、构建会失败的和会静默产出错误镜像的各 1 组。把身份终写移到镜像增长之前（变异 V3）会得到 Build ID 与尾横幅都错误的镜像，而 compose() 内部断言全部通过（AUDIT-B-03）。
6. 本报告范围内没有 P0 到 P2 问题。问题条目是 AUDIT-B-01（P3）、AUDIT-B-03（P4）、AUDIT-B-04（P4），加上内存布局报告里的 AUDIT-B-02（P3）。

## 2. 层与写入集的定义

| 层 | 写入集来源 | 条数 |
|---|---|---|
| fenestra | 原厂 MAIN 与底座 MAIN 的字节差分（485,917 个游程，2,302,839 字节） | 按字节计 |
| spaf | 合成器登记的 spans、patches、保留的 hook 与两个单元，含 applied、skipped、idempotent | 100 |
| cardwav | 合成器登记的 in_main 与 appended，含三个桶 | 39 |
| z8aio/chain、nraw、spaf_defaults、liveguard、cwburst、qdata、pcnnp、identity | 合成器登记的 applied | 2、2、4、2、8、2、5、5 |

求交方法：fenestra 以字节掩码参与，其它层以写入区间参与；层与层之间两两求交，同一 owner 内部也求交（实验 09）。对账条目通过 rules.py 的 parse_site 换算成文件偏移区间后与交点比对。

## 3. 两两求交总表

下表把同一_site_上的多层交点合并成一行。"处置"一列是最终镜像里的结果，"评价"一列是本审计对执行语义的判断。

| 位点 | 参与方（含分桶） | 对账条目 | 处置 | 评价 |
|---|---|---|---|---|
| 0x401FE060..0x401FE064 | fenestra、z8aio/identity（applied） | range:0x401FE060-0x401FE064，R4 | identity 写新 Build ID 0xF9CAEA98 | 正确。Build ID 按公式对合成镜像复算一致 |
| 0x4032E130..0x4032E134 | fenestra、cardwav（idempotent）、spaf（skipped，span 与 hook 各一条）、z8aio/chain（applied） | va:0x4032E130，R2 | 链首字 b 0x44F6D0F8；spaf 的两条跳过；cardwav 同值幂等 | 正确。链首等于 card-wav 钩字，spaf 入口经链的第二级到达，fenestra 处理器经解栈跳板到达 |
| 0x40D60EC8..0x40D60ECC | fenestra、spaf（skipped，fx_z8_system_dispatch） | 无 | 底座钩字保留 | 处置正确（直通桩只回到原厂续行），条目缺失，见 AUDIT-B-01 |
| 0x40618B84..0x40618B87 | fenestra、spaf（skipped，fx_native_ui_wait_native） | 无 | 同上 | 同上 |
| 0x40618BE0..0x40618BE3 | fenestra、spaf（skipped，fx_native_ui_poll_native） | 无 | 同上 | 同上 |
| 0x40F3D814..0x40F3D818 | spaf（applied，AF blob）、z8aio/nraw（applied） | va:0x40F3D814，R2 | blob 的 str w0, [x19, #0x378] 换成 b 0x40A36000 | 正确。跳板重放存储并跳回 blob 续行 0x40F4101C |
| 0x40F3E78C..0x40F3E790 | fenestra、spaf（applied，AF blob） | va:0x40F3E78C，R7 | blob 字节覆盖底座的 b 0x40951510 | 正确。底座行为经上面的 nraw 跳板恢复；blob 内等价存储点是否唯一由 A 组核对 |
| 0x40F411E8、0x40F413B0、0x40F41468（各 4 字节） | spaf（applied，AF blob）、z8aio/spaf_defaults（applied） | 三条 va 条目，R2 | 三条原指令换成 b 0x40A38000、0x40A38040、0x40A38080 | 正确。跳板末尾重放原指令并回到各自的下一条 |
| 0x40F9D00C..0x40F9D010 | cardwav（applied，hook_cxx_stop）、z8aio/cwburst（applied） | va:0x40F9D00C，R2 | 还原为原厂 movz x9, #0x7009 | 正确。释放逻辑迁到 0x40F9D06C 的跳板 C |
| 0x410129FC..0x41012A08 | fenestra（2 字节）、spaf（skipped，span 与 patch）、cardwav（1 字节 idempotent，1 字节 skipped）、identity（applied） | range:0x410129FC-0x41012A08，R4 | identity 写 05.01 | 正确。cardwav 的 1 个字节是幂等写入而不是跳过，与条目文字"上游全部跳过"不符，见 AUDIT-B-04 |
| 0x4164AA90..0x4164AA99 | 同上 | range:0x4164AA90-0x4164AA99，R4 | identity 写 05.01.p1 | 同上 |
| 0x4327C6B8..0x4327C6C0 | fenestra、spaf（skipped，Language35 目录项） | range:0x4327C6B8-0x4327C6C0，R4 | 保留底座指针 0x40AEB1E4 | 正确且必要。底座把整个目录（0x4327C698 起 5 项）连同数据搬到 0x40ADE6B4 起的副本，副本 0x40AEB1E4 处 5,564 字节与原厂 0x43279498 逐字节相同；spaf 覆写了原址 0x43279498，原厂消费者只能经底座指针读到完整数据 |
| 0x44F64954..0x44F6495D | fenestra、spaf（skipped）、cardwav（1 字节 idempotent，2 字节 skipped）、identity（applied） | range:0x44F64954-0x44F6495D，R4 | identity 写 05.01.p1 | 同 0x410129FC |
| 0x44F6C330..0x44F6C334 | cardwav（applied，appended-unit）、z8aio/liveguard（applied） | va:0x44F6C330，R2 | ldur 换成 b 0x40A37000 | 正确。跳板调用 fenestra 的 runtime() 与 wanted() |
| 0x44F6C3D8、0x44F6C44C、0x44F6C454（各 4 字节） | cardwav（applied）、z8aio/cwburst（applied） | 三条 va 条目，R2 | 两道 cmp x8, #6 换成跳板入口，mov w11, #6 换成 ldr w11, [x0] | 正确。单元与 adapter.bin 逐字比较只差这 10 处预期补丁 |
| 0x44F70708..0x44F70715 | cardwav（applied，单元尾横幅）、identity（applied） | range:0x44F70708-0x44F70715，R4 | Ver.05.01.p1 | 正确 |

pcnnp 与 qdata 的 7 段模型载荷与任何层都没有交集，底座在这些区间没有改动。

## 4. 没有对账条目的交集

共 3 处，都是 fenestra 与 spaf 的交集：0x40D60EC8、0x40618B84、0x40618BE0。这三处是 spaf 的 32 个直通桩钩子中底座已经挂到自己处理函数的 3 个。spaf 的钩子在 drop_passthrough_hooks 里于对账器之前被剔除并记入 skipped，所以对账器与 audit_applied 都看不到它们。变异实验 E（实验 18）把 skipped 写入并入覆盖检查的冲突集后，assert_coverage 立即报错 no reconciliation entry for conflict at 0x40618b84..0x40618b87。处置本身没有问题，问题在于对账表不完整，以及覆盖检查对 skipped 写入是盲区。详见 AUDIT-B-01。

## 5. 没有真实交集的条目

| 条目 | 规则 | parties | 说明 |
|---|---|---|---|
| range:0x401680E8-0x401680F0 | R3 | cardwav | 只有 cardwav 写（BSS 尺寸字段 2 字节），底座未触碰 |
| va:0x410129D0 | R4 | z8aio/identity | identity 只断言不写，没有任何写者 |
| range:0x401A0000-0x401E6000 | R6 | spaf、fenestra | spaf 旧窗已整体搬走，合成镜像里该范围没有 spaf 写入 |
| range:0x40A32000-0x40A40F00 | R6 | spaf、chain、nraw、liveguard、spaf_defaults、cwburst | 六方在窗内落位互不相交，条目是布局说明；上界问题见 AUDIT-B-02 |
| va:0x40F9D06C | R7 | z8aio/cwburst | 只有 cwburst 写，原厂与底座都未触碰 |
| id:3137、id:menu-rows | R6、R5 | id 类 | 不对应字节区间，由 stringids.py 与 menus.py 的构建期检查代替 |

这 5 条字节区间条目作为说明性记录没有害处。但合成器的 assert_coverage 只检查"每个交点恰有一条条目"，不检查"每条字节区间条目至少对应一个交点"，条目过期后不会被发现。

## 6. 同层重叠

spaf 层内部有 8 对写入相交，新值全部相同，所以不构成顺序敏感的冲突。这些重叠来自上游数据文件里 span 与 patch 的重复。

| span | 相交的 patch | 交集 | 新值是否相同 |
|---|---|---|---|
| UI message3137（0x4032E130） | fx_z8_menu_text（hook） | 0x4032E130..34 | 相同，c40f1c14 |
| AF blob（0x40F3911C 起 41,680 字节） | mask_literal_A | 0x40F41208..10 | 相同 |
| AF blob | toggle_hook | 0x40F414DC..E0 | 相同 |
| AF blob | mask_literal_B | 0x40F414F8..500 | 相同 |
| Downstream type-consumer（0x40FDBC7C） | mask_40FDBC7C | 0x40FDBC7C..80 | 相同 |
| Application public version string | public_version | 0x410129FC..A08 | 相同 |
| Application runtime identity text | identity_runtime | 0x4164AA90..98 | 相同 |
| EG application trailing identity text | identity_trailer | 0x44F64954..5C | 相同 |

上游原始数据里这 8 对的 new 字节本来就相同（已直接读 refs/z8-single-point-subject-detection/data 核对）。单写者断言按 owner 名计数，同层重叠对它不可见；这类重叠的顺序安全性由对账器保证（见第 13 节的变异 V2）。

## 7. skipped 51 条的解释

| 类别 | 条数 | 位置 | 处置路径 | 评价 |
|---|---|---|---|---|
| spaf 直通桩钩子 | 32 | 0x403DB694、0x403AF53C、0x402EDE28 等 32 处，清单见 writetable.b.tsv | drop_passthrough_hooks 在对账器之前剔除；derive_menu_dispositions 先核对每个钩子的目标都在 core 的直通桩上且首指令签名相符 | 正确。直通桩只保存寄存器后跳回原厂续行，底座已有自己的实现；29 处底座等于原厂，3 处底座已挂钩 |
| spaf carrier 补丁 | 4 | 0x4400B838 的 storage 与模板字段（文件偏移 0x3EB3790、0x3EB3798），0x44013788 的两字段（0x3EAB840、0x3EAB848） | drop_carrier_repoints 剔除，assert_extbank_integrity 终检两条 DS 条目与原厂逐字节一致 | 正确。剔除后底座与原厂在这些字段上相同 |
| spaf 链位 | 2 | 0x4032E130（span 与 hook 各一条） | 对账器 R2 跳过 | 正确，链首字替代 |
| spaf 身份位 | 6 | 0x410129FC、0x4164AA90、0x44F64954（span 与 patch 各三条） | 对账器 R4 跳过 | 正确 |
| spaf Language35 目录项 | 1 | 0x4327C6B8 | 对账器 R4 跳过 | 正确，理由见第 3 节 |
| cardwav 身份字节 | 6 | 0x41012A01、0x41012A04、0x4164AA93、0x4164AA96、0x44F64957、0x44F6495A | 对账器 R4 跳过。cur 等于 old 的走 R4 身份区分支；cur 与 old、new 都不同的先归因到 fenestra，再按 R4 跳过 | 正确 |

## 8. idempotent 10 条的解释与顺序敏感性

判定规则在 compose.py 的 _Reconciler.decide 里：当前镜像字节等于 new 就判 idempotent，并且仍然执行写入（字节不变）。逐条查明判定时刻镜像里是谁先写入了相同字节。

| # | owner | 偏移 | old 到 new | 判定时先写入相同字节的一方 | 顺序变化后是否仍成立 |
|---|---|---|---|---|---|
| 1 | spaf | 0x405187B0（lane 2） | 1300c0f2 到 1300c0f2 | 底座值就是 new。上游 span 的字节与原厂相同，这条 span 本身是空操作 | 任何顺序都成立 |
| 2 | spaf | 0x405187BC（lane 3） | 1300e0f2 到 1300e0f2 | 同上 | 同上 |
| 3 | spaf | 0x40FDBC7C | 090f8752 到 c90f8752 | 同层 span "Downstream type-consumer mode filter"，同偏移，先写，值相同 | 若 patches 先于 spans，这条会变成 applied，span 变成 idempotent，字节相同 |
| 4 | spaf | 0x40F41208（mask_literal_A） | 001d31110100e0f2 到 049dd4030a000000 | 同层 AF blob span 先写 | 若 patches 先写，AF blob span 在对账器报 UncoveredConflict（变异 V2），构建失败 |
| 5 | spaf | 0x40F414DC（toggle_hook） | c1070014 到 c1c7eb17 | 同层 AF blob span 先写（换窗后同值） | 同上 |
| 6 | spaf | 0x40F414F8（mask_literal_B） | 0100e0f222ea8052 到 049dd4030a000000 | 同层 AF blob span 先写 | 同上 |
| 7 | cardwav | 0x4032E130 | 098995d2 到 f2fb3015 | z8aio/chain 的 chain-head（步骤 3）先写。链首字按 derive_chain 的定义取自 card-wav 钩字，所以必然同值 | 若 cardwav 就地写入先于链（变异 V1），对账器把它判为 R2 跳过，分桶由 idempotent 变 skipped；apply_chain 仍直接写链首，最终 main.main 的 SHA-256 与参考一致 |
| 8 | cardwav | 0x410129FD | 66 到 86 | 底座 04.17 的这个字节与 card-wav 04.23 相同 | 与叠加层顺序无关；随后被 identity 覆盖为 a6 |
| 9 | cardwav | 0x4164AA91 | 33 到 34 | 底座同值 | 同上，覆盖为 35 |
| 10 | cardwav | 0x44F64955 | 33 到 34 | 底座同值 | 同上，覆盖为 35 |

结论：10 条里没有一条是巧合的同值。1 到 3 与 7 到 10 在任何顺序下字节都相同；4 到 6 依赖"spans 先于 patches"这个顺序，但反向顺序会让构建失败而不是产出错误镜像。第 7 条说明 cardwav 在链位的写入在两种顺序下都不进入 applied，这与 SANCTIONED_MULTI_WRITERS 把 0x4032E130 的写者记为 fenestra 与 z8aio/chain（而不是 cardwav）是一致的。

## 9. 单写者白名单逐项核对

按合成器 audit_applied 的口径（applied 写入加 fenestra 字节）独立重算每字节的写者集合（实验 10）。多写者字节共 69 个，分 21 段，全部在白名单内，白名单外为 0。

| 白名单区间 | 实际写者 | 核对结果 |
|---|---|---|
| 0x4032E130（4） | fenestra、z8aio/chain | 真实多写者，理由成立 |
| 0x40F3E78C（4） | fenestra、spaf | 真实多写者，理由成立（R7） |
| 0x40F3D814（4） | spaf、z8aio/nraw | 真实多写者，理由成立（R2） |
| 0x40F411E8、0x40F413B0、0x40F41468（各 4） | spaf、z8aio/spaf_defaults | 真实多写者，理由成立（R2） |
| 0x44F6C330（4） | cardwav、z8aio/liveguard | 真实多写者，理由成立（R2） |
| 0x44F6C3D8、0x44F6C44C、0x44F6C454（各 4） | cardwav、z8aio/cwburst | 真实多写者，理由成立（R2） |
| 0x40F9D00C（4） | cardwav、z8aio/cwburst | 真实多写者，理由成立（还原） |
| 0x410129FC（12） | fenestra（2 字节）、z8aio/identity | 身份区，终写唯一 |
| 0x4164AA90（9） | fenestra（3 字节）、z8aio/identity | 身份区，终写唯一 |
| 0x44F64954（9） | fenestra（3 字节）、z8aio/identity | 身份区，终写唯一 |
| 0x401FE060（4） | fenestra、z8aio/identity | Build ID，终写唯一 |
| 0x410129D0（4） | 无 | 该区间没有任何写者，白名单项是空放行 |
| 末尾 13 字节 0x44F70708（13） | cardwav、z8aio/identity | 尾横幅，终写唯一 |

没有发现把真正的冲突放进白名单的情况。两点说明：第一，白名单放行的是"有对账条目且终写唯一"的双写者，逐项都能对回第 3 节的条目；第二，idempotent 写入不计入写者集合，cardwav 在 0x4032E130 的同值写入因此不出现在多写者名单里，这是设计如此。

## 10. 模块依赖图

下图是构建期的依赖关系。箭头从依赖方指向被依赖方，标签说明依赖的内容。"占用"表示一方的代码或数据落在另一方的写入范围内。

```mermaid
flowchart TD
  ST[原厂 MAIN] --> FEN[FENESTRA r32 底座]
  FEN --> IMG[合成镜像]
  SPAF[spaf 层] --> IMG
  CW[card-wav 层] --> IMG
  CHAIN[z8aio/chain] --> IMG
  NRAW[z8aio/nraw] --> IMG
  SD[z8aio/spaf_defaults] --> IMG
  LG[z8aio/liveguard] --> IMG
  CB[z8aio/cwburst] --> IMG
  MD[z8aio/pcnnp 与 qdata] --> IMG
  ID[z8aio/identity] --> IMG
  CHAIN -- 读底座链位与 0x401EC618 --> FEN
  CHAIN -- 改写 core+0x68 与 card-wav 单元 5 处 id、1 处落空分支 --> SPAF
  CHAIN -- 读 card-wav 钩字 --> CW
  NRAW -- 拷贝 0x40951510 起 10 条指令 --> FEN
  NRAW -- 占用 AF blob 的 0x40F3D814 --> SPAF
  SD -- 读 AF blob 的两条字面量与三处入口指令 --> SPAF
  LG -- 占用单元 0x44F6C330 --> CW
  LG -- 调用 runtime 0x4019F020 与 wanted 0x4019FB10 --> FEN
  CB -- 占用单元三处与 0x40F9D00C --> CW
  ID -- 占用单元尾横幅 --> CW
  ID -- Build ID 公式沿用 --> FEN
  MD -- 要求模型区等于原厂 --> ST
```

运行时的控制流依赖如下。

1. 文本解析链：原厂函数 F 的入口 0x4032E130 先进 card-wav 的 mark2_discovery_label（0x44F6D0F8），id 落在 [0xFAE, 0xFC3) 时处理，否则进 spaf 入口 0x40A32040；spaf 未命中时经解栈跳板 0x40A35000 进 fenestra 处理器 0x401EC618；fenestra 未命中时回到原厂 0x4032E134。四方的先后顺序由分支目标固定，任何一环的字节被别的层改写都会断链。
2. N-RAW：spaf blob 在 0x40F3D814 进 nraw 跳板 0x40A36000，跳板回 blob 续行 0x40F4101C。
3. Live 录音保护：card-wav 的 m2_api 在 0x44F6C330 进 liveguard 跳板，跳板调用 fenestra 的两个函数后决定走 m2_api 的返回 0 出口还是原路径。
4. 连拍修复：m2_api 的两道门进 cwburst 跳板后回到各自的 b.ne；拍摄序列收尾函数入口进跳板 C，跳板读写 card-wav 状态 0xA04B9594 附近后回 0x40F9D070。
5. 默认全开：spaf blob 的三个入口进 spaf_defaults 跳板，跳板读写 DS 存储 Banks 1 的 [0xA03D49D04, 0xA03D49D0C) 后重放原指令。

## 11. 数据依赖与改写关系

| 依赖方 | 被依赖的数据 | 所有者 | 说明 |
|---|---|---|---|
| z8aio/chain | 0x4032E134 的原厂字、0x4032E130 的底座字 | fenestra、原厂 | derive_chain 逐字核对，不符即构建失败 |
| z8aio/chain | spaf core 的序言 8 条指令与落空块首字 | spaf | 同上 |
| z8aio/nraw | 0x40951510 起 10 条指令的形态 | fenestra | 逐条核对 mnemonic 与操作数 |
| z8aio/spaf_defaults | 0x40F41208 与 0x40F414F8 的 64 位字面量等于 0x0A03D49D04 | spaf | 构建期核对 |
| z8aio/spaf_defaults | 0x4327A528 起 10 个开关位、0x4327A92C 起 7 个开关位 | spaf | 按位或必须等于 0x5FF 与 0x6F1 |
| z8aio/liveguard | card-wav 单元的 m2_api 形态（selected 装载、返回 0 出口 5 条指令） | cardwav | 构建期核对 |
| z8aio/cwburst | 单元内三处字、0x40F9D00C 的钩字、0x40F9D06C 的原厂字、收尾函数后三条指令 | cardwav、原厂 | 构建期核对 |
| z8aio/cwburst | card-wav 状态结构偏移（cxx_stops 基准 0xA04B9594） | cardwav | 来自 record-layouts.txt，构建期不复核 |
| z8aio/identity | 0x410129D0 的 CRC16 邻域 | 重封器 | 只断言不写 |
| z8aio/pcnnp、qdata | 模型记录头与载荷等于原厂 | 原厂 | 构建期核对，任何先序层改动都报错 |
| cardwav | 原厂 0xA02AAB050 处记录的形态、0x401680E8 的 BSS 字段 | 原厂 | 上游构建器内核对 |

## 12. 执行顺序约束（构建期）

compose() 的步骤顺序与每一步依赖的前序结果如下。

| 步骤 | 内容 | 依赖的前序结果 | 顺序被破坏时的表现 |
|---|---|---|---|
| 1 | spaf 收取、id 迁移、选窗、换窗、剔除直通桩、剔除 carrier、作废保存桩 | 底座与原厂字节（只读） | 无镜像写入 |
| 2 | 按 spans、patches、hooks 的顺序落地 spaf | 无 | patches 先于 spans 时对账器报错（V2） |
| 3 | 链：链首字、core 落空重编码、card-wav 单元的 id 迁移与落空分支、解栈跳板 | 步骤 2（blob 已在镜像里，供 derive_chain 读底座链位） | 链首与 card-wav 钩字同值，先后只影响分桶（V1） |
| 3b、3c | nraw、spaf_defaults | 步骤 2（blob 字节与字面量） | 形态核对失败则构建失败 |
| 4 | cardwav 就地写入 | 步骤 3（否则 0x4032E130 判为 R2 跳过） | 字节不变（V1） |
| 5 | 镜像增长、放置 core、arena、追加区 | 步骤 3（单元数据已被链改写） | 若先放置后改写，镜像里的 core 缺少落空重编码 |
| 5b | 新 id 审计 | 步骤 5（单元在镜像里） | 读不到 cmp 字则报错 |
| 5c、5c2 | liveguard、cwburst | 步骤 5 与步骤 4 | 单元未放置时越界读，struct.error（V4） |
| 5d | 模型载荷 | 模型区仍等于原厂 | 先序层写过则报错 |
| 6 | 身份终写 | 步骤 5（镜像已增长，末尾 13 字节是 card-wav 横幅）与步骤 5d（Build ID 覆盖模型） | 先于步骤 5 时产出 Build ID 与尾横幅都错误的镜像，compose 不报错（V3） |
| 6b | 对账与拷贝终点 | 全部写入完成 | 无 |

## 13. 应用顺序变异实验

把 src/z8aio 复制到 build/audit-exp-b/ 下，只改 compose() 的步骤顺序，在独立输出目录运行（实验 19）。被跟踪文件没有改动。

| 变体 | 改动 | 结果 | 结论 |
|---|---|---|---|
| V1 | 把步骤 4（cardwav 就地写入）移到链之前 | 构建成功，main.main SHA-256 与参考一致；cardwav 分桶变为 skipped 7、idempotent 3 | 结果不依赖这两步的先后 |
| V2 | spaf 的 patches 先于 spans | 构建失败，UncoveredConflict at 0x40F41208 | 顺序是对账器保护的不变式 |
| V3 | 把步骤 6（身份终写）移到步骤 5 之前 | 构建成功，SHA-256 变为 08c0bd08…，Build ID 0xC9D831FD，末尾仍是 Ver.04.23.w0 | 没有构建期不变式拦截，见 AUDIT-B-03 |
| V4 | 把步骤 5c2（cwburst）移到步骤 4 之前 | 构建失败，struct.error（镜像尚未增长，读 0x44F6C3D4 越界） | 失败是响亮的，但错误信息不说明原因 |

## 14. 语义层交叉（非字节冲突）

下面这些位点没有字节冲突，但两方改的是同一个函数或同一条数据链，列出供 A 组与 C 组核对。

1. 原厂文本解析函数 F（约 0x4032DB6C 到 0x4032E61C）：fenestra 在 [0x4032DC64, 0x4032E710) 改了 32 个字节（含链位 0x4032E130），spaf 把 9 条 movz 改成跳进 AF blob 的 b（例如 0x4032DB6C 跳到 0x40F4123C，0x4032E19C 跳到 0x40F41294），card-wav 与 chain 共用入口 0x4032E130。
2. 声音任务分发函数一带：fenestra 在 0x40E30E3C 挂 live_shutter_dispatch，card-wav 在 0x40E3133C 挂 hook_api，liveguard 跳板把两者连起来。
3. 通知处理函数 0x40E34EB0 到 0x40E355E7：fenestra 改了 32 个字节，card-wav 在 0x40E35420 与 0x40E35590 挂了两个通知收尾钩子。
4. 快门声服务函数群 0x40F9C5CC 到 0x40F9D070：fenestra 改了 0x40F9CB64 起 4 字节，card-wav 挂 6 个钩子，cwburst 新挂 0x40F9D06C 并还原 0x40F9D00C。
5. RAM 初值 0xA028CB040 一带的声音行表：card-wav 改指针与计数，底座未触碰。
6. 内存权限记录 0xA02AAB050 与 0xA02AAB120：只有 card-wav 写，但它的消费方决定追加单元能否执行，属于跨模块依赖。

## 15. 问题条目

### AUDIT-B-01

- 严重程度：P3
- 所属模块：rules/reconciliation.json、src/z8aio/compose.py（audit_applied 的覆盖口径）、src/z8aio/menus.py
- 受影响文件：rules/reconciliation.json、src/z8aio/compose.py、tests/test_compose.py
- 受影响提交：46744a5（refactor(menus,compose,stringids): drop 32 passthrough hooks）、de4eadf（feat: reconciliation table engine with coverage and single-writer assertions）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x40D60EC8 到 0x40D60ECC、0x40618B84 到 0x40618B87、0x40618BE0 到 0x40618BE3
- 问题描述：spaf 的 3 个直通桩钩子（fx_z8_system_dispatch、fx_native_ui_wait_native、fx_native_ui_poll_native）与 fenestra 底座的改动相交，对账表没有这 3 处的条目。合成器末尾的覆盖检查只把 applied 写入与 fenestra 放进冲突集，skipped 写入不参与，所以这 3 个交集永远不会被 assert_coverage 看到。menus.py 的签名核对保证了这 3 条的处置（剔除 spaf 钩子）是对的，但对账表作为"每个交点有且仅有一条处置"的记录是不完整的，而且如果将来某条 skipped 写入其实需要另一种处置，覆盖检查发现不了。
- 独立核验过程：对全部层的 applied、skipped、idempotent 写入与 fenestra 字节差分两两求交（实验 09）；把 skipped 写入并入 assert_coverage 的冲突集重跑（实验 18 的变体 E）。
- 实际代码或机器指令证据：实验 09 输出三行 entry=NO-ENTRY，位点如上；实验 18 变体 E 输出 UncoveredConflict: no reconciliation entry for conflict at 0x40618b84..0x40618b87；compose.py 的 audit_applied 里 sets 只含 fenestra 与 applied（"sets = {fenestra: list(fen_ws)}; for owner, writes in applied.items(): sets[owner] = writes"）。
- 根本原因：剔除直通桩发生在对账器之前，被剔除的写入直接进入 skipped 桶；覆盖检查的设计口径是"落地写入集"，没有把"声明过但被跳过"的写入当作冲突方。
- 触发条件：当前字节下没有功能影响。使用对账表做人工评审、或换钉上游后某条 skipped 写入需要不同处置时，缺口才会显现。
- 实际影响：对账表缺 3 条；覆盖检查存在盲区。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不能。tests/test_rules.py 的 test_coverage_exactly_one_entry_per_conflict 用合成数据；tests/test_compose.py 的 test_compose_audit_single_writer_and_coverage 与合成器同口径。
- 修复建议：在对账表补 3 条 va 条目（R4，parties 为 fenestra 与 spaf，action 写明"spaf 直通桩钩剔除，保留底座钩字"）；在 audit_applied 里把 skipped 写入并入覆盖检查的冲突集，并增加一条一致性检查，要求被 R4 或 R2 跳过的写入确实没有落地。
- 修复后需要增加的测试：用真实的 applied 加 skipped 写入集调用 assert_coverage 并通过；删掉新增 3 条中的任意一条后断言失败。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-B-03

- 严重程度：P4
- 所属模块：src/z8aio/compose.py、src/z8aio/identity.py
- 受影响文件：src/z8aio/compose.py
- 受影响提交：14cccfb（feat: full compose pipeline, variable-length envelope, freeze hashes）、50dd1db（尾部横幅终写）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x401FE060（Build ID）、0x44F70708（尾横幅）
- 问题描述：compose() 没有"身份必须最后写"的构建期不变式。变异实验 V3 把步骤 6 移到步骤 5 之前，构建成功，产出的镜像 Build ID 是 0xC9D831FD（对最终镜像复算应得别的值），末尾 13 字节仍是 card-wav 的 Ver.04.23.w0，而 compose 内部的全部断言都通过。当前代码的顺序是对的，所以现有产物没有这个问题；缺口在于顺序一旦被改动，合成器自己发现不了。
- 独立核验过程：复制 src/z8aio 到 build/audit-exp-b/src-mut-v3_identity_before_growth，改步骤顺序后运行 compose()（实验 19）。
- 实际代码或机器指令证据：实验 19 输出 v3_identity_before_growth 的 sha 为 08c0bd0853e96f1cc5eda611f90ce3c74d89c1c0a5a1b9f222b7b4137f0392ad，build_id 为 0xc9d831fd，ok 为 true。compose.py 在 stamp_identity 之后只有 copy end、audit_applied、extbank、cwburst、RAM 别名四类检查，没有 compute_build_id(image) 与已写入值的比较，也没有尾横幅与版本字符串的比较。
- 根本原因：Build ID 的正确性依赖"最后写"这一顺序约定，没有在末尾用公式反算校验。
- 触发条件：有人调整 compose() 的步骤顺序，或在身份终写之后新增写入步骤。
- 实际影响：当前无。触发后会产出版本与校验都不自洽的镜像，只有 slow 测试 test_compose_identity_and_chain_sites 和 release.verify 能发现。
- 是否可能影响刷机或设备安全：触发后 release.verify 会拒绝发布，刷到设备上的后果未验证。
- 目前测试是否能够发现：能，tests/test_compose.py::test_compose_identity_and_chain_sites 断言 bid == compute_build_id(main) 与 main[-13:] == Ver.05.01.p1；src/z8aio/release.py 第 410 行到第 426 行的校验也能发现。合成器自身不能。
- 修复建议：在 compose() 的步骤 6b 增加两条断言：compute_build_id(image) 等于 0x9E060 处已写入的值；image[-13:] 等于 _tail_banner(version)。
- 修复后需要增加的测试：把变异 V3 作为回归用例，断言 compose() 抛错。
- 验证状态：已验证
- 结论置信度：高

### AUDIT-B-04

- 严重程度：P4
- 所属模块：rules/reconciliation.json、tests/test_compose.py
- 受影响文件：rules/reconciliation.json、tests/test_compose.py、src/z8aio/rules.py
- 受影响提交：33c8252（idempotent 分桶）、afe6c23（test_compose 加入 cwburst 位点但未加入冲突集）、6b58867（注释"总登记数 161"）
- 涉及固件版本及 Build ID：合成 05.01.p1，Build ID 0xF9CAEA98
- 涉及固件地址：0x410129FD、0x4164AA91、0x44F64955
- 问题描述：四处记录与实际不符，都不影响字节。(a) 三条 R4 身份条目的 action 写"上游全部跳过"，但 card-wav 的 3 个身份字节（0x410129FD、0x4164AA91、0x44F64955）是对账器判为 idempotent 并执行了写入，不是跳过；compose.py 的注释说明了这是有意保留的分支，对账表没有同步。(b) identity_whitelist 里的 0x410129D0 区间没有任何写者。(c) tests/test_compose.py 的 test_compose_audit_single_writer_and_coverage 在白名单里列了 cwburst 的 4 个位点，但覆盖检查的 sets 字典没有 z8aio/cwburst，cardwav 与 cwburst 的 4 个交集在该测试里不被检查（合成器自身的 audit_applied 检查了）。(d) test_idempotent_bucket_contents 的注释写"总登记数 161（spaf 100 + card-wav 39 + 自有 15 + pcnnp 5 + qdata 2）"，断言值是 169，自有层实际是 23 条。
- 独立核验过程：读对账表与 compose.py 的 decide；按合成器口径重算白名单（实验 10）；阅读测试代码；运行 pytest tests/test_rules.py tests/test_compose.py -m "not slow"（33 通过）。
- 实际代码或机器指令证据：reconciliation.json 的 range:0x410129FC-0x41012A08 条目 action 为"上游全部跳过"；build/audit-compose/idempotent.tsv 有 cardwav 的 0xeb29fd、0x14eaa91、0x4e04955 三行；tests/test_compose.py 第 165 行到第 176 行的 sets 没有 z8aio/cwburst 键；同文件 test_idempotent_bucket_contents 的注释与 assert total == 169。
- 根本原因：对账表与注释没有随分桶逻辑和 cwburst 的加入同步更新。
- 触发条件：无功能触发条件。
- 实际影响：文档准确性；测试覆盖比合成器自检略窄。
- 是否可能影响刷机或设备安全：否。
- 目前测试是否能够发现：不适用。
- 修复建议：改对账表三条 action 为"上游跳过，card-wav 与底座同值的 3 个字节按幂等写入，最终由 identity 覆盖"；删除或说明 0x410129D0 的白名单项；测试的 sets 加入 z8aio/cwburst；改注释为 169 与自有 23 条。
- 修复后需要增加的测试：无新测试，修正现有测试的覆盖集。
- 验证状态：已验证
- 结论置信度：高

## 16. 未验证事项

- 0x40F3D814 是否是 AF blob 内唯一的 N-RAW 单项更新等价存储点，以及 fenestra 处理器 0x40951510 在 blob 里是否还有别的入口能到达，属于 A 组范围，本报告只核对了字节与分支目标。
- cwburst 使用的 card-wav 状态结构偏移（cxx_stops 基准 0xA04B9594、cxx_enabled 在减 0x18、cxx_release 在加 0x3C）来自上游构建产物 record-layouts.txt，本报告没有从单元反汇编逐条复核这些偏移。
- 语义层交叉清单第 14 节各项的功能影响没有验证。
