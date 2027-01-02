# 人工核验方法

本文只记方法，与特定版本无关。验证结果不进本文：机器可读状态用
`release-manifest.json` 的 `device_verified` 字段承载，结果摘要写进发布
提交的说明，过程细节留在 Git 历史与本地日志。

## 一、存储卡目录结构（验证时的预期形态）

1. 激活：不需要 `STARTUP-Z8.0` 和任何 `.wlm` 文件。存储卡根目录有
   `FWEXT` 目录，相机开机探测到该目录后自动启用全部扩展功能。图形界面
   程序生成固件时会在输出目录建好这个文件夹，并放入所选的模型文件。卡上
   没有 `FWEXT` 目录时，扩展功能进入安全旁路并保持休眠，单点主体检测
   （spaf）与自定义快门音（card-wav）仍保持工作。也可以在机内「Z8 扩展
   设置」的安全旁路页面里选择「在存储卡创建 FWEXT 目录」。
2. 安全旁路标志：需要临时关闭全部扩展功能进行排查时，在存储卡根目录或
   `FWEXT` 目录内放一个 `SAFE.FLAG` 文件（模板卡里写入的是 5 字节的
   `SAFE\n`）。相机开机检测到后强制进入安全旁路，旧的 `FENESTRA/SAFE.FLAG`
   位置也生效。恢复时必须用电脑或读卡器从卡外部删除 `SAFE.FLAG` 再重启；
   机内安全旁路页第 1 行是只读提示，按 OK 键不会删除该文件。
3. 兼容路径：`FENESTRA` 目录作为兼容路径仍被读取（老卡场景）。`FWEXT` 与
   `FENESTRA` 两个目录都在时，固件从 `FWEXT` 读配置。自动化里的
   `fen-empty` 与 `fen-legacy` 模板卡覆盖这两种老卡形态。

## 二、机器侧自动化（发起人工核验的前置）

在发起人工交互核验前，先完成静态检查、构建期机械校验与 z8-qemu 自动化
冒烟。测试分四档（规则见仓库根的 AGENTS.md）：

- 每步改动：`uv run pytest`（默认即快速档）。
- 阶段收尾：`uv run pytest -o addopts= -m "not release and not base"`。
- 发布前：`uv run pytest -o addopts= -m "not base"`（含产物对账与合成固件的引导冒烟）。
- 换底座后：`uv run pytest -o addopts=`（全量，含 base 档）。

模板卡均由 `tools-src/exfat-inject/build_r31_card.py` 生成，并经
`fsck.exfat -v` 与其 `verify_card_catalog` 双重验收。
本地缺失时执行 `uv run python tools-src/exfat-inject/build_r31_card.py
--preset all` 重建；`fen-legacy` 预设要加 `--r17-legacy-dir DIR`，指向
旧版插件文件（`STARTUP-Z8.0` 与五个 `.wlm`）所在目录，本地输入路径为
`build/inputs/r17-legacy-fenestra/`。每次运行均先把模板卡稀疏复制到临时路径再挂载，不直接
挂载 `build/cards/` 下的只读基准模板卡。

| 编号 | 核验内容 | 虚拟卡输入（挂载临时副本） | 通过标准 |
|---|---|---|---|
| V1 | 无卡安全旁路引导冒烟 | 无卡 | 检查全过，零 panic，干净退出并到达拍摄就绪 |
| V2 | 无卡安全旁路六级文本链执行探针 | 无卡 | 六个链位点全部命中（位点值由探针与测试固定） |
| V3 | 带空 `FENESTRA` 目录激活态冒烟与探针 | `build/cards/fen-empty-r31.raw` | 引导冒烟满足 V1，链全部命中，控制块处于激活态 |
| V3b | `SAFE.FLAG` 负向安全旁路探针，三个位置各做一次：`FENESTRA/`、`FWEXT/`、存储卡根目录 | `fen-safe`、`fwext-safe`、`root-safe` | 链全部命中，控制块处于安全旁路态 |
| V3d | 带空 `FWEXT` 目录激活态冒烟与探针 | `build/cards/fwext-empty.raw` | 同 V3，且 active_drive 指向该卡 |
| V3c | 老卡兼容探针（旧插件文件加既有 `*.CFG`，无 `SAFE.FLAG`） | `build/cards/fen-legacy-r17.raw` | 旧插件文件被忽略并正常激活 |
| V4 | 读卡区间证据 | `fen-empty` 与 `fwext-empty` 各一次 | 用 `tools/preadlog.so` 记录读偏移，确认读卡区间命中目录簇，证明退出旁路来自真实读卡 |

下表对应的自动化用例分属两档：V1、V2、V3d 属于 release 档，每次发布前跑；V3、V3b、V3c
测的是底座的卡目录处理，属于 base 档，只在换底座后跑。

探针的具体通过值（链位点地址、控制块字段）由 `tests/test_smoke.py` 与
探针脚本固定，本文不抄录。构建期与单元测试另强制检查底座哈希复现、
单写者与身份区边界、新字符串 ID 区间以及 liveguard 与 N-RAW 跳板的
执行等价，见测试源码。

## 三、交互核验（z8-qemu）

- 代理逐帧识别图像、猜菜单结构、试按键序列极其费时间费 Token，用户直接
  操作只要一小会儿。用户随时可以通过 web 控制端口
  （`refs/z8-qemu-ycx81/lab/z8_lab.py --port`）代为操作。
- 凡是要在 z8-qemu 界面上做交互操作的验证（菜单导航、按按钮、触发快门、
  确认页面元素等），代理必须先把验证方案和交互步骤告诉用户，得到明确
  确认后才能执行；代理不得自己看截图去理解 UI，也不得自己推测菜单操作
  流程往下推进。
- 代理可以自主完成的只有不涉及 UI 交互的部分：启动和结束会话、脚本化
  采集（`/api/screenshot.png`）、读取和分析日志、状态与产物。需要代理逐帧识别图像时
  （比如首次探索新菜单），先报告预期收益和成本，用户确认后再执行。
- 覆盖范围与检查点（步骤按当时的菜单结构现场拟定，本文不预先写死按键序列）：
  - V5 扩展菜单：入口可达，全部子页可进出，子页内容正常，开关切换生效，
    诊断页固件字样正确，固件版本页可打开。
  - V6 主体检测勾选页：菜单共存正常，勾选页标题是 spaf 自身文本，勾选
    切换即时刷新。
  - V7 自定义 WAV 快门音与读卡叠加（用带 preadlog 的会话）：快门音菜单
    可用、加载与切换正常，卡上配置文件正确写入，读卡证据命中目录簇。
  - V8 照片 LUT 选择页：LUT 列表与选择正常，页面没有黑色露边。
  - V9 原生慢与快动作（S&Q）：三个入口可达，档位切换正常。
  - V10 N-RAW 画质标签：四档画质选项显示与选择正常。
  会话启动命令模板见 DEVELOPMENT.md 第一节。

## 四、真机分阶段验证

按 [真机分阶段刷写方案](plan-device-stages.md) 执行。全部阶段通过且
用户明确签收后，把 `release-manifest.json` 的 `device_verified` 改为
`true`。

## 五、结果的记录位置

- 机器可读状态：`release-manifest.json` 的 `device_verified`。
- 结果摘要：发布提交的 commit message。
- 过程细节：Git 历史与本地日志。
- 本文不记录任何验证结果、被验证的版本信息或旧版本到新版本的迁移验证。
