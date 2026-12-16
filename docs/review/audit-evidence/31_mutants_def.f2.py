"""F2 变异定义：针对第二轮新增代码的精确文本替换。每项 old 必须在目标文件里恰好出现一次。"""

W = "widgets.py"
C = "model_catalog.py"
A = "app.py"
H = "help_window.py"
T = "theme.py"
S = "shutter_sound.py"
K = "companion_tools.py"
APP = ["tests/test_gui_app.py", "tests/test_gui_shutter_sound.py"]
DATA = ["tests/test_gui_data.py", "tests/test_gui_app.py"]
TOOL = ["tests/test_gui_companion_tools.py", "tests/test_gui_app.py"]

MUTANTS = [
    dict(id="F2-M00", file=W, tests=APP, area="导入位置核对",
         desc="标题文字改成「变异体标记」：只用来确认测试导入的是副本",
         old='MODEL_CARD_TITLE = "自定义对焦优化模型"',
         new='MODEL_CARD_TITLE = "变异体标记"'),
    dict(id="F2-M01", file=C, tests=DATA, area="变体顺序表校验",
         desc="排列校验改成恒真（集合与长度两项都去掉）",
         old='    if set(order) != set(cat.variants) or len(order) != len(cat.variants):',
         new='    if False:'),
    dict(id="F2-M02", file=C, tests=DATA, area="变体顺序表校验",
         desc="只去掉重复项（长度）校验",
         old='    if set(order) != set(cat.variants) or len(order) != len(cat.variants):',
         new='    if set(order) != set(cat.variants):'),
    dict(id="F2-M03", file=C, tests=DATA, area="变体顺序表校验",
         desc="首项等于默认版本的校验改成恒假",
         old='    if order[0] != cat.default_variant:',
         new='    if False:'),
    dict(id="F2-M04", file=C, tests=DATA, area="目录排序",
         desc="744 的顺序改成 v4、v2、v3、v3_cal、stock（首项仍是默认版本，其余不再从新到旧）",
         old='    "744": ("v4", "v3_cal", "v3", "v2", "stock"),',
         new='    "744": ("v4", "v2", "v3", "v3_cal", "stock"),'),
    dict(id="F2-M05", file=C, tests=DATA, area="目录排序",
         desc="qdata_veh 的顺序改成 v2、v1、cal、stock（首项仍是默认版本）",
         old='    "qdata_veh": ("v2", "cal", "v1", "stock"),',
         new='    "qdata_veh": ("v2", "v1", "cal", "stock"),'),
    dict(id="F2-M06", file=C, tests=DATA, area="QData 名称映射",
         desc="动物 V1 的名称写成 QDATA_ANI_CAL（名称映射错一个）",
         old='                name="动物 V1 (QDATA_ANI)",',
         new='                name="动物 V1 (QDATA_ANI_CAL)",'),
    dict(id="F2-M07", file=W, tests=APP, area="说明卡片悬停",
         desc="悬停不再等 250 毫秒，进入问号按钮立即显示",
         old='        self._hover_timer.start(ModelInfoPopover.HOVER_DELAY_MS)',
         new='        self.popover.show_category(self._category_info(category_key), anchor)'),
    dict(id="F2-M08", file=W, tests=APP, area="说明卡片悬停",
         desc="悬停永不显示（不启动悬停定时器）",
         old='        self._hover_timer.start(ModelInfoPopover.HOVER_DELAY_MS)',
         new='        pass'),
    dict(id="F2-M09", file=W, tests=APP, area="点击交焦点",
         desc="点击问号后不再把焦点交给说明卡片",
         old='''        if self.popover.isVisible() and self.popover._anchor is anchor:
            self.popover._position_near(anchor)
            self.popover.raise_()
            self.popover.activateWindow()
            self.popover.setFocus()
            return
        self.popover.show_category(self._category_info(category_key), anchor)
        self.popover.raise_()
        self.popover.activateWindow()
        self.popover.setFocus()
''',
         new='''        if self.popover.isVisible() and self.popover._anchor is anchor:
            self.popover._position_near(anchor)
            self.popover.raise_()
            return
        self.popover.show_category(self._category_info(category_key), anchor)
        self.popover.raise_()
'''),
    dict(id="F2-M10", file=W, tests=APP, area="点击交焦点",
         desc="关闭说明卡片时不再把焦点交还问号按钮",
         old='''        self._hide_timer.stop()
        if self.isActiveWindow() and self._anchor is not None:
            self._anchor.window().activateWindow()
            self._anchor.setFocus()
        self._remove_app_filter()
        self.hide()
''',
         new='''        self._hide_timer.stop()
        self._remove_app_filter()
        self.hide()
'''),
    dict(id="F2-M11", file=W, tests=APP, area="主题切换颜色",
         desc="说明卡片的 set_palette 改成空操作（切主题不刷新颜色）",
         old='''    def set_palette(self, palette: Palette) -> None:
        self.setStyleSheet(
            f"""
            QFrame#benchmarkPopover {{''',
         new='''    def set_palette(self, palette: Palette) -> None:
        return
        self.setStyleSheet(
            f"""
            QFrame#benchmarkPopover {{'''),
    dict(id="F2-M12", file=W, tests=APP, area="弹窗高度测量",
         desc="_relayout_body 改成空操作（去掉 d90ee05 的修复）",
         old='''        """刷新正文里的全部布局，避免 heightForWidth 沿用换行变化前的缓存。"""
        nested = [''',
         new='''        """刷新正文里的全部布局，避免 heightForWidth 沿用换行变化前的缓存。"""
        return
        nested = ['''),
    dict(id="F2-M13", file=W, tests=APP, area="去掉多余滚动条",
         desc="内容未限高时不再关闭滚动条、不固定滚动区高度",
         old='''        if locked:
            self._scroll.setMinimumHeight(body_h)
            self._scroll.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
        else:''',
         new='''        if False:
            pass
        else:'''),
    dict(id="F2-M14", file=W, tests=APP, area="事件过滤器",
         desc="应用级事件过滤器不再处理 Esc",
         old='''            if (
                event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape
            ):
                self.dismiss()
                return False''',
         new='''            if False:
                self.dismiss()
                return False'''),
    dict(id="F2-M15", file=W, tests=APP, area="事件过滤器",
         desc="点击卡片和问号按钮以外的位置不再关闭说明卡片",
         old='''                if not in_popover and not in_anchor:
                    self.dismiss()
        return super().eventFilter(watched, event)''',
         new='''                pass
        return super().eventFilter(watched, event)'''),
    dict(id="F2-M16", file=W, tests=APP, area="弹窗超出屏幕",
         desc="说明卡片高度不再受屏幕可用高度限制",
         old='        return screen.availableGeometry().height() - self.MAX_HEIGHT_INSET',
         new='        return 10**6'),
    dict(id="F2-M17", file=W, tests=APP, area="弹窗超出屏幕",
         desc="限高用屏幕总高度，不扣任务栏（geometry 代替 availableGeometry）",
         old='        return screen.availableGeometry().height() - self.MAX_HEIGHT_INSET',
         new='        return screen.geometry().height() - self.MAX_HEIGHT_INSET'),
    dict(id="F2-M18", file=W, tests=APP, area="弹窗超出屏幕",
         desc="右侧放不下时不再翻到问号左侧",
         old='''            if x + w > avail.right() - margin:
                left_side = anchor.mapToGlobal(QPoint(-w - 8, 0)).x()
                x = max(avail.left() + margin, left_side)''',
         new='''            if False:
                left_side = anchor.mapToGlobal(QPoint(-w - 8, 0)).x()
                x = max(avail.left() + margin, left_side)'''),
    dict(id="F2-M19", file=W, tests=APP, area="目录排序",
         desc="下拉条目改回注册表顺序，不按 VARIANT_ORDER",
         old='                for idx, var_key in enumerate(ordered_variants(key)):',
         new='                for idx, var_key in enumerate(cat.variants):'),
    dict(id="F2-M20", file=W, tests=APP, area="目录排序",
         desc="说明卡片的版本顺序改用 model-info.json 里的键顺序，不用 VARIANT_ORDER",
         old='''        if cat_key in VARIANT_ORDER:
            ordered_keys = list(ordered_variants(cat_key))
        else:
            ordered_keys = list(variants_info.keys())''',
         new='''        if False:
            ordered_keys = list(ordered_variants(cat_key))
        else:
            ordered_keys = list(variants_info.keys())'''),
    dict(id="F2-M21", file=W, tests=APP, area="名称保持一行",
         desc="_fit_name_rows 改成空操作（名称提前换行）",
         old='''        """按可用文字宽度设置名称标签的最小宽度，标签跟在一行名称后面。"""
        for name_label, label_width, tag in self._name_rows:''',
         new='''        """按可用文字宽度设置名称标签的最小宽度，标签跟在一行名称后面。"""
        return
        for name_label, label_width, tag in self._name_rows:'''),
    dict(id="F2-M22", file=W, tests=APP, area="折叠箭头",
         desc="折叠箭头方向对调（折叠时朝下，展开时朝右）",
         old='''        self._collapsed_icon = _render_chevron(
            "right", palette.text, disabled_color=palette.disabled
        )
        self._expanded_icon = _render_chevron(
            "down", palette.text, disabled_color=palette.disabled
        )''',
         new='''        self._collapsed_icon = _render_chevron(
            "down", palette.text, disabled_color=palette.disabled
        )
        self._expanded_icon = _render_chevron(
            "right", palette.text, disabled_color=palette.disabled
        )'''),
    dict(id="F2-M23", file=W, tests=APP, area="说明卡片悬停",
         desc="鼠标离开说明卡片后不再安排关闭",
         old='''    def leaveEvent(self, event) -> None:
        self.schedule_hide()
        super().leaveEvent(event)''',
         new='''    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)'''),
    dict(id="F2-M24", file=A, tests=APP, area="固定窗口尺寸",
         desc="主窗口固定高度比内容少 100 像素",
         old='''            self.setFixedSize(self.width(), target_h)
        else:''',
         new='''            self.setFixedSize(self.width(), target_h - 100)
        else:'''),
    dict(id="F2-M25", file=H, tests=APP, area="固定窗口尺寸",
         desc="帮助窗口固定尺寸少 100 像素高（860 乘 520）",
         old='HELP_WINDOW_SIZE = (860, 620)',
         new='HELP_WINDOW_SIZE = (860, 520)'),
    dict(id="F2-M26", file=H, tests=APP, area="固定窗口尺寸",
         desc="帮助窗口固定尺寸少 100 像素宽（760 乘 620）",
         old='HELP_WINDOW_SIZE = (860, 620)',
         new='HELP_WINDOW_SIZE = (760, 620)'),
    dict(id="F2-M27", file=H, tests=APP, area="固定窗口尺寸",
         desc="许可弹窗固定尺寸少 100 像素高（700 乘 420）",
         old='        self.setFixedSize(700, 520)',
         new='        self.setFixedSize(700, 420)'),
    dict(id="F2-M28", file=S, tests=APP, area="固定窗口尺寸",
         desc="快门声窗口固定高度比内容少 100 像素",
         old='        self.setFixedSize(760, self.sizeHint().height())',
         new='        self.setFixedSize(760, self.sizeHint().height() - 100)'),
    dict(id="F2-M29", file=A, tests=APP, area="固定窗口尺寸",
         desc="主窗口不再固定高度（只固定宽度，高度按内容调整但可拖动）",
         old='''        if target_h > 0:
            self.setFixedSize(self.width(), target_h)
        else:
            self.setFixedSize(self.width(), self.height())''',
         new='''        if target_h > 0:
            self.setFixedWidth(self.width())
            self.resize(self.width(), target_h)
        else:
            self.setFixedWidth(self.width())'''),
    dict(id="F2-M30", file=T, tests=APP, area="样式表",
         desc="分组面板底色从 window 改成 panel",
         old='QFrame#modelGroup {{ background: {p.window}; border: none; border-radius: 6px; }}',
         new='QFrame#modelGroup {{ background: {p.panel}; border: none; border-radius: 6px; }}'),
    dict(id="F2-M31", file=T, tests=APP, area="样式表",
         desc="默认状态标签的文字色从 secondary 改成 text",
         old='QLabel#modelStateBadge[state="default"] {{ background-color: {p.rail}; color: {p.secondary}; border: 1px solid {p.border}; }}',
         new='QLabel#modelStateBadge[state="default"] {{ background-color: {p.rail}; color: {p.text}; border: 1px solid {p.border}; }}'),
    dict(id="F2-M32", file=W, tests=APP, area="状态标签",
         desc="改动下拉后状态标签仍显示「默认」",
         old='''        customized = self.is_customized()
        self.badge_label.setText("自定义" if customized else "默认")
        self.badge_label.setProperty(
            "state", "custom" if customized else "default"
        )''',
         new='''        customized = self.is_customized()
        self.badge_label.setText("默认")
        self.badge_label.setProperty("state", "default")'''),
    dict(id="F2-M33", file=W, tests=APP, area="恢复默认按钮",
         desc="折叠时隐藏「恢复默认」按钮",
         old='''        _repolish(self.badge_label)
        self.reset_button.setVisible(customized)''',
         new='''        _repolish(self.badge_label)
        self.reset_button.setVisible(customized and self._expanded)'''),
    dict(id="F2-M34", file=W, tests=APP, area="类型名称栏",
         desc="类型名称不再按最宽的名称对齐",
         old='''            for label in self._row_labels.values():
                label.setFixedWidth(widest_label)''',
         new='''            for label in self._row_labels.values():
                label.setFixedWidth(label.sizeHint().width())'''),
    dict(id="F2-M35", file=W, tests=APP, area="说明卡片悬停",
         desc="卡片已显示时再次悬停同一个问号也重建内容",
         old='''        if self.popover.isVisible() and self.popover._anchor is anchor:
            return
        self.popover.show_category(self._category_info(category_key), anchor)

    def _on_help_clicked''',
         new='''        self.popover.show_category(self._category_info(category_key), anchor)

    def _on_help_clicked'''),
    dict(id="F2-M36", file=W, tests=APP, area="键盘滚动",
         desc="限高时方向键、PageUp、PageDown、Home、End 不再滚动卡片内容",
         old='''        bar = self._scroll.verticalScrollBar()
        if bar.maximum() > bar.minimum():''',
         new='''        bar = self._scroll.verticalScrollBar()
        if False:'''),
    dict(id="F2-M37", file=K, tests=TOOL, area="工具改名",
         desc="配套工具页的标题改回「后期 F LUT 包」",
         old='        title="视频后期 F LUT 包（NikonFirmwarePatch）",',
         new='        title="后期 F LUT 包（NikonFirmwarePatch）",'),
    dict(id="F2-M38", file=S, tests=APP, area="文件名悬停提示",
         desc="长文件名不再设置悬停提示",
         old='''        self.file_name_label.setText(text)
        self.file_name_label.setToolTip(text)''',
         new='''        self.file_name_label.setText(text)'''),
    dict(id="F2-M39", file=W, tests=APP, area="弹窗超出屏幕",
         desc="找不到坐标处的屏幕时不再回退到主屏幕",
         old='        return _screen_at(global_pos) or QGuiApplication.primaryScreen()',
         new='        return _screen_at(global_pos)'),
    dict(id="F2-M40", file=W, tests=APP, area="说明卡片生命周期",
         desc="折叠卡片时不再关闭说明卡片",
         old='''        if not self._expanded:
            self._hover_timer.stop()
            self.popover.dismiss()''',
         new='''        if not self._expanded:
            self._hover_timer.stop()'''),
    dict(id="F2-M41", file=W, tests=APP, area="恢复默认按钮",
         desc="折叠时隐藏「恢复默认」按钮（在 set_expanded 里按展开状态设置可见性）",
         old='''        self._divider.setVisible(self._expanded)
        self._content.setVisible(self._expanded)''',
         new='''        self._divider.setVisible(self._expanded)
        self._content.setVisible(self._expanded)
        self.reset_button.setVisible(self.is_customized() and self._expanded)'''),
    dict(id="F2-M48", file=W, tests=APP, area="弹窗高度测量",
         desc="限高时不再减去滚动条宽度重新量一次（内容按没有滚动条的宽度排版）",
         old='''        capped = total > max_h
        if capped:
            inner -= self.SCROLLBAR_WIDTH''',
         new='''        capped = total > max_h
        if capped:
            pass'''),
    dict(id="F2-M49", file=W, tests=APP, area="弹窗高度测量",
         desc="限高后不把高度压到上限（total = min(total, max_h) 去掉）",
         old='''            total, body_h = self._needed_height(inner)
            total = min(total, max_h)''',
         new='''            total, body_h = self._needed_height(inner)
            total = total'''),
]
