# 自动模式对象分类模型与对焦优化界面实施计划

**Goal:** 加入 QData Animal 和 QData Vehicle 的原厂与修改版选择，按确认后的界面布局修改 GUI，并清理问号说明卡片的图片残留。

**Architecture:** 新增 QData 模型层和统一的 7 类模型接口；扩展合成、发布、GUI 与数据打包流程；移除未使用的 benchmark 图片数据通路；重新生成 1920 组合映射表和发布清单。

**Spec:** `docs/superpowers/specs/2026-12-15-auto-mode-model-support-design.md`

## 任务

1. 新增 `z8aio/qdata.py` 与 `z8aio/models.py`，写测试验证 QData 校验、Write 生成、7 类选择与 1920 组合。
2. 接入 `compose.py`、`release.py`、`scripts/build_release_patch.py`，支持基础 MAIN 跳过全部模型、按 7 类选择应用模型、并行生成 1920 组合映射表和新清单。
3. 更新 `model_catalog.py`，加入 QData 说明与分组，移除图片字段和 benchmark 清单。
4. 更新 `widgets.py` 与 `app.py`：标题改为「自定义对焦优化模型」，按「对象分类模型」「主体识别模型」顺序渲染，移除 benchmark 路径参数。
5. 更新 `resources.py` 与 `scripts/build_gui_data.py`：打包 15 个模型，移除 benchmark 图片；更新帮助窗口。
6. 更新测试常量、fake 数据与断言，生成新映射表、清单和 GUI 数据目录，运行相关测试和构建检查。
7. 更新 README、功能清单、发布说明、用户指南和旧设计文档中的相关描述。
