import ctypes
import time
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QComboBox, QCheckBox, QSlider, QStackedWidget,
    QFrame, QApplication, QScrollArea,
)
from pathlib import Path
from PyQt6.QtCore import Qt, pyqtSignal, QTimer
from PyQt6.QtGui import QFont, QPixmap, QIcon

from .config import Config, POSITION_MAP, new_provider_id, model_guess_vision
from .widgets import HotkeyInput
from .api_client import ApiClient
from .theme import hex_to_rgb_str, darken, apply_theme
from .icons import get_icon, get_provider_icon, setup_combobox, get_chevron_svg_path, get_app_icon

# 预设：展示名 → (kind, 默认模型, 默认 endpoint)
_PRESETS = {
    "OpenAI": ("openai", "gpt-4.5-preview", "https://api.openai.com"),
    "Claude": ("claude", "claude-3-7-sonnet-20250219", "https://api.anthropic.com"),
    "DeepSeek": ("openai", "deepseek-chat", "https://api.deepseek.com"),
    "自定义 (OpenAI 兼容)": ("openai", "", ""),
}

WDA_EXCLUDEFROMCAPTURE = 0x00000011


class SetupWizard(QWidget):
    finished = pyqtSignal()

    def __init__(self, config: Config):
        super().__init__(None)
        self._config = config
        self._current_theme = self._config.get("display.theme", "dark")
        self._accent = self._config.get("display.accent_color", "#3b82f6")
        self._drag_pos = None

        self.setWindowTitle("Veiled — 初始化配置")
        self.setFixedSize(540, 680)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self._step_pills: list[QLabel] = []
        self._setup_ui()
        self._apply_style()
        self._center_on_screen()

    def _center_on_screen(self):
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            self.move(int((geo.width() - self.width()) / 2),
                      int((geo.height() - self.height()) / 2))

    def showEvent(self, event):
        super().showEvent(event)
        hwnd = int(self.winId())
        ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 50:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        container = QFrame()
        container.setObjectName("wizard_container")
        self._container = container
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 18, 24, 20)
        layout.setSpacing(14)

        # ── 顶栏（可拖拽 + 标题 + 退出） ────────────────────────────────────
        title_bar = QHBoxLayout()
        title_bar.setSpacing(8)

        logo_label = QLabel()
        logo_label.setObjectName("logo_icon")
        app_icon = get_app_icon()
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)
            logo_label.setPixmap(app_icon.pixmap(22, 22))
        else:
            logo_label.setText("✨")
            logo_label.setFont(QFont("Segoe UI Emoji", 14))
        title_bar.addWidget(logo_label)

        title = QLabel("Veiled AI Assistant")
        title.setFont(QFont("Microsoft YaHei", 13, QFont.Weight.Bold))
        title.setObjectName("window_title")
        title_bar.addWidget(title)

        sub = QLabel("· 初始化引导")
        sub.setFont(QFont("Microsoft YaHei", 10))
        sub.setObjectName("window_sub")
        title_bar.addWidget(sub)

        title_bar.addStretch()

        close_btn = QPushButton("×")
        close_btn.setObjectName("close_btn")
        close_btn.setFixedSize(28, 28)
        close_btn.setToolTip("退出配置向导")
        close_btn.clicked.connect(self.close)
        title_bar.addWidget(close_btn)

        layout.addLayout(title_bar)

        # ── 现代步骤胶囊栏 ──────────────────────────────────────────────────
        stepper_layout = QHBoxLayout()
        stepper_layout.setSpacing(8)
        step_titles = ["1. API 接口", "2. 快捷键", "3. 偏好与外观", "4. 准备就绪"]
        self._step_pills = []
        for i, st in enumerate(step_titles):
            pill = QLabel(st)
            pill.setObjectName(f"step_pill_{i}")
            pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._step_pills.append(pill)
            stepper_layout.addWidget(pill, 1)

        layout.addLayout(stepper_layout)

        # ── 页面堆栈 ────────────────────────────────────────────────────────
        self._stack = QStackedWidget()
        self._stack.addWidget(self._create_api_page())
        self._stack.addWidget(self._create_hotkey_page())
        self._stack.addWidget(self._create_display_page())
        self._stack.addWidget(self._create_finish_page())
        layout.addWidget(self._stack, 1)

        # ── 底部导航按键 ────────────────────────────────────────────────────
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        self._back_btn = QPushButton("← 上一步")
        self._back_btn.setObjectName("nav_btn")
        self._back_btn.setFixedHeight(36)
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.clicked.connect(self._go_back)
        self._back_btn.setVisible(False)
        btn_layout.addWidget(self._back_btn)

        self._next_btn = QPushButton("下一步 →")
        self._next_btn.setObjectName("nav_btn_primary")
        self._next_btn.setFixedHeight(36)
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.clicked.connect(self._go_next)
        btn_layout.addWidget(self._next_btn)

        layout.addLayout(btn_layout)
        outer.addWidget(container)

        self._update_nav()

    def _create_card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("card")
        l = QVBoxLayout(card)
        l.setContentsMargins(16, 14, 16, 14)
        l.setSpacing(10)
        return card, l

    # ── 第 1 步：API 配置 ───────────────────────────────────────────────────

    def _create_api_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(12)

        card, c_layout = self._create_card()

        c_layout.addWidget(QLabel("AI 服务商预设:"))
        self._provider_combo = QComboBox()
        setup_combobox(self._provider_combo)
        self._provider_combo.addItem("OpenAI")
        self._provider_combo.addItem("Claude")
        self._provider_combo.addItem("DeepSeek")
        self._provider_combo.addItem("自定义 (OpenAI 兼容)")
        self._provider_combo.currentTextChanged.connect(self._on_provider_changed)
        c_layout.addWidget(self._provider_combo)

        c_layout.addWidget(QLabel("服务商展示名称:"))
        self._name_input = QLineEdit()
        self._name_input.setText("OpenAI")
        c_layout.addWidget(self._name_input)

        c_layout.addWidget(QLabel("API Key:"))
        self._api_key_input = QLineEdit()
        self._api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key_input.setPlaceholderText("在此粘贴你的 API Key (sk-...)")
        c_layout.addWidget(self._api_key_input)

        # 密码明文切换 + 测试连接按钮
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self._show_key_cb = QCheckBox("显示密钥")
        self._show_key_cb.toggled.connect(
            lambda checked: self._api_key_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        action_row.addWidget(self._show_key_cb)
        action_row.addStretch()

        self._test_btn = QPushButton("⚡ 测试连接")
        self._test_btn.setObjectName("test_btn")
        self._test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_btn.setFixedHeight(30)
        self._test_btn.clicked.connect(self._test_connection)
        action_row.addWidget(self._test_btn)
        c_layout.addLayout(action_row)

        # 连接测试状态徽章
        self._test_result = QLabel("")
        self._test_result.setObjectName("test_result")
        self._test_result.setVisible(False)
        c_layout.addWidget(self._test_result)

        c_layout.addWidget(QLabel("默认模型:"))
        self._model_input = QLineEdit()
        self._model_input.setText("gpt-4.5-preview")
        c_layout.addWidget(self._model_input)

        c_layout.addWidget(QLabel("API 接口地址 (Endpoint):"))
        self._endpoint_input = QLineEdit()
        self._endpoint_input.setText("https://api.openai.com")
        c_layout.addWidget(self._endpoint_input)

        c_layout.addWidget(QLabel("网络代理 (可选):"))
        self._proxy_input = QLineEdit()
        self._proxy_input.setPlaceholderText("http://127.0.0.1:7890 (留空直连)")
        c_layout.addWidget(self._proxy_input)

        layout.addWidget(card)
        layout.addStretch()

        scroll.setWidget(page)
        return scroll

    # ── 第 2 步：快捷键 ─────────────────────────────────────────────────────

    def _create_hotkey_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(12)

        card, c_layout = self._create_card()

        hotkeys = [
            ("唤起/隐藏对话窗 *", "toggle_chat", "ctrl+shift+space"),
            ("紧急隐藏 (老板键) *", "boss_key", "ctrl+`"),
            ("剪贴板快捷问答", "clipboard_ask", "ctrl+shift+q"),
            ("区域截图问 AI", "screenshot_ask", "ctrl+shift+s"),
            ("整屏截图问 AI", "screenshot_full", "ctrl+shift+a"),
            ("退出程序 *", "exit", "ctrl+shift+alt+q"),
        ]
        self._hotkey_inputs: dict[str, HotkeyInput] = {}

        for label_text, key_name, default in hotkeys:
            row = QHBoxLayout()
            row.setSpacing(12)
            label = QLabel(label_text)
            label.setFixedWidth(160)
            row.addWidget(label)
            hk_input = HotkeyInput()
            hk_input.setObjectName("hotkey_input")
            hk_input.setText(default)
            hk_input._keys = default
            self._hotkey_inputs[key_name] = hk_input
            row.addWidget(hk_input, 1)
            c_layout.addLayout(row)

        layout.addWidget(card)

        note = QLabel("💡 提示：带 * 为核心热键。点击输入框后直接在键盘上按下想要绑定的按键组合。")
        note.setObjectName("note")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

        scroll.setWidget(page)
        return scroll

    # ── 第 3 步：显示与偏好 ─────────────────────────────────────────────────

    def _create_display_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(12)

        card, c_layout = self._create_card()

        # 主题选择
        c_layout.addWidget(QLabel("界面外观主题:"))
        self._theme_combo = QComboBox()
        setup_combobox(self._theme_combo)
        self._theme_combo.addItem(get_icon("moon"), "深色模式")
        self._theme_combo.addItem(get_icon("sun"), "浅色模式")
        self._theme_combo.setCurrentIndex(0 if self._current_theme == "dark" else 1)
        self._theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        c_layout.addWidget(self._theme_combo)

        # 托盘图标
        self._tray_cb = QCheckBox("在 Windows 系统托盘区显示常驻图标")
        self._tray_cb.setChecked(self._config.get("display.tray_icon", False))
        c_layout.addWidget(self._tray_cb)

        # 弹出位置
        c_layout.addWidget(QLabel("对话窗弹出吸附位置:"))
        self._position_combo = QComboBox()
        setup_combobox(self._position_combo)
        self._position_combo.addItem(get_icon("pos_br"), "右下角")
        self._position_combo.addItem(get_icon("pos_bl"), "左下角")
        self._position_combo.addItem(get_icon("pos_tr"), "右上角")
        self._position_combo.addItem(get_icon("pos_tl"), "左上角")
        self._position_combo.addItem(get_icon("pos_center"), "居中")
        c_layout.addWidget(self._position_combo)

        # 透明度
        opacity_layout = QHBoxLayout()
        opacity_layout.addWidget(QLabel("窗口默认透明度:"))
        self._opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self._opacity_slider.setRange(50, 100)
        self._opacity_slider.setValue(90)
        self._opacity_label = QLabel("90%")
        self._opacity_slider.valueChanged.connect(lambda v: self._opacity_label.setText(f"{v}%"))
        opacity_layout.addWidget(self._opacity_slider, 1)
        opacity_layout.addWidget(self._opacity_label)
        c_layout.addLayout(opacity_layout)

        # 截屏保护
        self._screenshot_protect_cb = QCheckBox("防截屏与录屏保护（在录屏、截屏软件中不可见）")
        self._screenshot_protect_cb.setChecked(True)
        c_layout.addWidget(self._screenshot_protect_cb)

        # 开机自启
        self._autostart_cb = QCheckBox("跟随 Windows 系统开机自启动")
        self._autostart_cb.setChecked(True)
        c_layout.addWidget(self._autostart_cb)

        # 通知标题
        c_layout.addWidget(QLabel("Toast 通知伪装标题 (留空则不显示):"))
        self._notif_title_input = QLineEdit()
        self._notif_title_input.setPlaceholderText("例如：Windows Update 或是留空")
        c_layout.addWidget(self._notif_title_input)

        layout.addWidget(card)
        layout.addStretch()

        scroll.setWidget(page)
        return scroll

    # ── 第 4 步：完成 ───────────────────────────────────────────────────────

    def _create_finish_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 20, 10, 20)
        layout.setSpacing(16)
        layout.addStretch()

        icon_center = QLabel("🎉")
        icon_center.setFont(QFont("Segoe UI Emoji", 32))
        icon_center.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_center)

        ready_title = QLabel("初始化配置就绪")
        ready_title.setFont(QFont("Microsoft YaHei", 15, QFont.Weight.Bold))
        ready_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ready_title.setObjectName("finish_title")
        layout.addWidget(ready_title)

        card, c_layout = self._create_card()
        self._finish_summary = QLabel()
        self._finish_summary.setFont(QFont("Microsoft YaHei", 10))
        self._finish_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._finish_summary.setWordWrap(True)
        c_layout.addWidget(self._finish_summary)
        layout.addWidget(card)

        tip = QLabel("点击「完成」后程序将自动驻留后台运行。\n在对话框中输入 /settings 可随时重新打开设置。")
        tip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tip.setObjectName("note")
        tip.setWordWrap(True)
        layout.addWidget(tip)

        layout.addStretch()
        return page

    # ── 逻辑交互 ────────────────────────────────────────────────────────────

    def _on_provider_changed(self, text: str):
        # 兼容带图标和纯文字
        clean_text = text.split()[-1] if " " in text else text
        kind, model, endpoint = _PRESETS.get(clean_text, ("openai", "", ""))
        self._name_input.setText("自定义" if clean_text.startswith("自定义") else clean_text)
        self._model_input.setText(model)
        self._endpoint_input.setText(endpoint)

    def _on_theme_changed(self, idx: int):
        new_theme = "dark" if idx == 0 else "light"
        self._current_theme = new_theme
        self._config.set("display.theme", new_theme)
        apply_theme(QApplication.instance(), new_theme, self._accent)
        self._apply_style()

    def _test_connection(self):
        clean_prov = self._provider_combo.currentText().split()[-1]
        kind, _m, _e = _PRESETS.get(clean_prov, ("openai", "", ""))
        api_key = self._api_key_input.text().strip()
        if not api_key:
            self._set_test_badge(False, "请先输入 API Key")
            return

        endpoint = self._endpoint_input.text().strip() or _e
        model = self._model_input.text().strip() or _m
        proxy = self._proxy_input.text().strip()

        client = ApiClient(
            kind=kind,
            api_key=api_key,
            model=model,
            endpoint=endpoint,
            proxy=proxy,
        )
        self._test_btn.setEnabled(False)
        self._set_test_badge(None, "⏳ 正在测试连接服务商...")
        QTimer.singleShot(100, lambda: self._do_test(client))

    def _do_test(self, client: ApiClient):
        t0 = time.monotonic()
        ok, msg = client.test_connection()
        elapsed = int((time.monotonic() - t0) * 1000)
        self._test_btn.setEnabled(True)
        if ok:
            self._set_test_badge(True, f"✓ 连接成功 (延时 {elapsed}ms)")
        else:
            self._set_test_badge(False, f"✗ 连接失败: {msg}")

    def _set_test_badge(self, ok: bool | None, text: str):
        self._test_result.setText(text)
        self._test_result.setVisible(True)
        if ok is True:
            css = "background: rgba(34,197,94,0.15); color: #4ade80; border: 1px solid rgba(34,197,94,0.35);"
        elif ok is False:
            css = "background: rgba(239,68,68,0.15); color: #f87171; border: 1px solid rgba(239,68,68,0.35);"
        else:
            css = "background: rgba(59,130,246,0.15); color: #93c5fd; border: 1px solid rgba(59,130,246,0.35);"
        self._test_result.setStyleSheet(
            f"border-radius: 6px; padding: 6px 12px; font-size: 11px; {css}"
        )

    def _go_back(self):
        idx = self._stack.currentIndex()
        if idx > 0:
            self._stack.setCurrentIndex(idx - 1)
            self._update_nav()

    def _go_next(self):
        idx = self._stack.currentIndex()
        if idx == 0:
            if not self._api_key_input.text().strip():
                self._set_test_badge(False, "请先输入 API Key 再继续")
                return
        if idx == 3:
            self._save_and_finish()
            return
        if idx == 2:
            self._update_finish_page()

        self._stack.setCurrentIndex(idx + 1)
        self._update_nav()

    def _update_nav(self):
        idx = self._stack.currentIndex()
        self._back_btn.setVisible(idx > 0)
        self._next_btn.setText("完成配置并启动" if idx == 3 else "下一步 →")

        # 更新胶囊栏高亮
        for i, pill in enumerate(self._step_pills):
            if i == idx:
                pill.setProperty("step_state", "active")
            elif i < idx:
                pill.setProperty("step_state", "done")
            else:
                pill.setProperty("step_state", "inactive")
            pill.style().unpolish(pill)
            pill.style().polish(pill)

    def _update_finish_page(self):
        toggle = self._hotkey_inputs["toggle_chat"].hotkey or "ctrl+shift+space"
        boss = self._hotkey_inputs["boss_key"].hotkey or "ctrl+`"
        model = self._model_input.text().strip() or "gpt-4.5-preview"
        theme_name = self._theme_combo.currentText()

        self._finish_summary.setText(
            f"<b>已配置的主模型：</b> {model}<br>"
            f"<b>外观主题：</b> {theme_name}<br><br>"
            f"<b>唤起对话窗口：</b> <font color='#3b82f6'>{toggle.upper()}</font><br>"
            f"<b>紧急隐藏老板键：</b> <font color='#3b82f6'>{boss.upper()}</font>"
        )

    def _save_and_finish(self):
        inv_position = {v: k for k, v in POSITION_MAP.items()}
        clean_prov = self._provider_combo.currentText().split()[-1]
        kind, _m, _e = _PRESETS.get(clean_prov, ("openai", "", ""))
        pid = new_provider_id()
        model_id = self._model_input.text().strip()
        models = []
        if model_id:
            models.append({"id": model_id, "name": model_id, "vision": model_guess_vision(model_id)})

        provider = {
            "id": pid,
            "name": self._name_input.text().strip() or clean_prov,
            "kind": kind,
            "endpoint": self._endpoint_input.text().strip(),
            "api_key": self._api_key_input.text().strip(),
            "extra_body": "",
            "models": models,
        }
        self._config.set("api.providers", [provider])
        self._config.set("api.active", {"provider": pid, "model": model_id})
        self._config._ensure_active_models_valid()
        self._config.set("api.proxy", self._proxy_input.text().strip())

        for name, widget in self._hotkey_inputs.items():
            if widget.hotkey:
                self._config.set(f"hotkeys.{name}", widget.hotkey)

        self._config.set("display.theme", "dark" if self._theme_combo.currentIndex() == 0 else "light")
        self._config.set("display.tray_icon", self._tray_cb.isChecked())
        clean_pos = self._position_combo.currentText().split()[-1]
        self._config.set("display.chat_position", inv_position.get(clean_pos, "bottom_right"))
        self._config.set("display.chat_opacity", self._opacity_slider.value() / 100.0)
        self._config.set("display.screenshot_protection", self._screenshot_protect_cb.isChecked())
        self._config.set("display.auto_start", self._autostart_cb.isChecked())
        self._config.set("display.notification_title", self._notif_title_input.text().strip())

        self._config.set("first_run", False)
        self._config.save()
        self.close()
        self.finished.emit()

    # ── 深度适配深色/浅色模式与高级质感边框 ──────────────────────────────────

    def _apply_style(self):
        accent = self._accent
        accent_rgb = hex_to_rgb_str(accent)
        accent_dark = darken(accent)

        if self._current_theme == "dark":
            qss = """
                #wizard_container {
                    background-color: rgba(26, 26, 28, 248);
                    border: 1px solid rgba(255, 255, 255, 28);
                    border-radius: 14px;
                    font-family: 'Microsoft YaHei', 'Segoe UI';
                }
                #window_title { color: #f3f4f6; }
                #window_sub { color: #9ca3af; }
                #logo_icon { }
                #close_btn {
                    background: transparent; color: #9ca3af;
                    border: none; border-radius: 6px; font-size: 16px;
                }
                #close_btn:hover { background: #dc2626; color: white; }

                /* 步骤胶囊标签 */
                QLabel[step_state="active"] {
                    background-color: rgba(59, 130, 246, 0.22);
                    border: 1.5px solid rgba(59, 130, 246, 0.85);
                    border-radius: 13px; color: #60a5fa;
                    padding: 4px 10px; font-size: 11px; font-weight: bold;
                }
                QLabel[step_state="done"] {
                    background-color: rgba(255, 255, 255, 0.05);
                    border: 1px solid rgba(59, 130, 246, 0.4);
                    border-radius: 13px; color: #93c5fd;
                    padding: 4px 10px; font-size: 11px;
                }
                QLabel[step_state="inactive"] {
                    background-color: rgba(255, 255, 255, 0.025);
                    border: 1px solid rgba(255, 255, 255, 0.08);
                    border-radius: 13px; color: #6b7280;
                    padding: 4px 10px; font-size: 11px;
                }

                /* 分组卡片 */
                #card {
                    background-color: rgba(36, 36, 40, 210);
                    border: 1px solid rgba(255, 255, 255, 18);
                    border-radius: 12px;
                }
                QLabel { color: #d1d5db; font-size: 12px; }

                /* 输入框与下拉选择框 */
                QLineEdit, QComboBox {
                    background-color: rgba(48, 48, 52, 230);
                    color: #f3f4f6;
                    border: 1px solid rgba(255, 255, 255, 22);
                    border-radius: 8px;
                    padding: 6px 10px;
                    font-size: 12px;
                    min-height: 22px;
                }
                QLineEdit:focus, QComboBox:focus {
                    border: 1.5px solid rgba(59, 130, 246, 0.9);
                    background-color: rgba(48, 48, 52, 255);
                }
                #hotkey_input {
                    background-color: rgba(40, 40, 44, 250);
                    border: 1px solid rgba(255, 255, 255, 26);
                    border-radius: 6px;
                    font-family: 'Consolas', 'Microsoft YaHei';
                    font-weight: 600;
                    color: #60a5fa;
                }
                #hotkey_input:focus {
                    border: 1.5px solid rgba(59, 130, 246, 0.9);
                }

                /* 测试连接高质感按钮 */
                #test_btn {
                    background-color: rgba(59, 130, 246, 0.16);
                    color: #60a5fa;
                    border: 1px solid rgba(59, 130, 246, 0.45);
                    border-radius: 7px;
                    padding: 4px 14px;
                    font-size: 11px;
                    font-weight: 500;
                }
                #test_btn:hover {
                    background-color: rgba(59, 130, 246, 0.32);
                    border-color: #3b82f6;
                    color: #ffffff;
                }
                #test_btn:pressed {
                    background-color: rgba(59, 130, 246, 0.5);
                }
                #test_btn:disabled {
                    background-color: rgba(255, 255, 255, 0.05);
                    border-color: rgba(255, 255, 255, 0.1);
                    color: #6b7280;
                }

                QComboBox::drop-down {
                    subcontrol-origin: padding; subcontrol-position: center right;
                    border: none; width: 26px; background: transparent;
                    border-top-right-radius: 8px; border-bottom-right-radius: 8px;
                }
                QComboBox::down-arrow {
                    image: url("CHEVRON_DARK_URL");
                    width: 11px; height: 11px; margin-right: 9px;
                }
                QComboBox::down-arrow:on {
                    image: url("CHEVRON_ACCENT_URL");
                }
                QComboBox QAbstractItemView {
                    background-color: #232326;
                    color: #f3f4f6;
                    border: 1.5px solid rgba(255,255,255,30);
                    border-radius: 8px;
                    padding: 4px;
                    outline: none;
                }
                QComboBox QAbstractItemView::item {
                    min-height: 26px;
                    padding: 4px 10px;
                    border-radius: 6px;
                    margin: 1px 2px;
                }
                QComboBox QAbstractItemView::item:hover {
                    background-color: rgba(255, 255, 255, 18);
                }
                QComboBox QAbstractItemView::item:selected {
                    background-color: rgba(59, 130, 246, 180);
                    color: white;
                }

                QCheckBox { color: #d1d5db; spacing: 8px; }
                QCheckBox::indicator {
                    width: 16px; height: 16px;
                    border: 1px solid rgba(255,255,255,30);
                    border-radius: 4px;
                    background: rgba(50,50,54,220);
                }
                QCheckBox::indicator:checked {
                    background: #3b82f6;
                    border-color: #3b82f6;
                }

                QSlider::groove:horizontal {
                    height: 4px; background: rgba(255,255,255,22); border-radius: 2px;
                }
                QSlider::handle:horizontal {
                    width: 14px; height: 14px; margin: -5px 0;
                    background: #3b82f6; border-radius: 7px;
                }

                /* 底部导航按钮 */
                #nav_btn {
                    padding: 6px 20px;
                    background: rgba(255, 255, 255, 0.07);
                    border: 1px solid rgba(255, 255, 255, 0.16);
                    border-radius: 8px;
                    color: #e5e7eb;
                    font-size: 12px;
                }
                #nav_btn:hover {
                    background: rgba(255, 255, 255, 0.14);
                    border-color: rgba(255, 255, 255, 0.28);
                }
                #nav_btn_primary {
                    padding: 6px 24px;
                    background: #3b82f6;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 12px;
                    font-weight: bold;
                }
                #nav_btn_primary:hover {
                    background: #2563eb;
                }
                #finish_title { color: #f3f4f6; }
                #note { color: #9ca3af; font-size: 11px; line-height: 1.4; }
            """
        else:
            qss = """
                #wizard_container {
                    background-color: rgba(252, 252, 254, 250);
                    border: 1px solid rgba(0, 0, 0, 24);
                    border-radius: 14px;
                    font-family: 'Microsoft YaHei', 'Segoe UI';
                }
                #window_title { color: #1f2937; }
                #window_sub { color: #6b7280; }
                #logo_icon { }
                #close_btn {
                    background: transparent; color: #6b7280;
                    border: none; border-radius: 6px; font-size: 16px;
                }
                #close_btn:hover { background: #dc2626; color: white; }

                /* 步骤胶囊标签 */
                QLabel[step_state="active"] {
                    background-color: rgba(59, 130, 246, 0.14);
                    border: 1.5px solid #2563eb;
                    border-radius: 13px; color: #1d4ed8;
                    padding: 4px 10px; font-size: 11px; font-weight: bold;
                }
                QLabel[step_state="done"] {
                    background-color: rgba(0, 0, 0, 0.04);
                    border: 1px solid rgba(59, 130, 246, 0.4);
                    border-radius: 13px; color: #2563eb;
                    padding: 4px 10px; font-size: 11px;
                }
                QLabel[step_state="inactive"] {
                    background-color: rgba(0, 0, 0, 0.02);
                    border: 1px solid rgba(0, 0, 0, 0.08);
                    border-radius: 13px; color: #9ca3af;
                    padding: 4px 10px; font-size: 11px;
                }

                /* 分组卡片 */
                #card {
                    background-color: #ffffff;
                    border: 1px solid rgba(0, 0, 0, 18);
                    border-radius: 12px;
                }
                QLabel { color: #374151; font-size: 12px; }

                /* 输入框与下拉选择框 */
                QLineEdit, QComboBox {
                    background-color: #ffffff;
                    color: #1f2937;
                    border: 1px solid rgba(0, 0, 0, 22);
                    border-radius: 8px;
                    padding: 6px 10px;
                    font-size: 12px;
                    min-height: 22px;
                }
                QLineEdit:focus, QComboBox:focus {
                    border: 1.5px solid #2563eb;
                    background-color: #ffffff;
                }
                #hotkey_input {
                    background-color: #f9fafb;
                    border: 1px solid rgba(0, 0, 0, 24);
                    border-radius: 6px;
                    font-family: 'Consolas', 'Microsoft YaHei';
                    font-weight: 600;
                    color: #1d4ed8;
                }
                #hotkey_input:focus {
                    border: 1.5px solid #2563eb;
                }

                /* 测试连接高质感按钮 */
                #test_btn {
                    background-color: rgba(59, 130, 246, 0.1);
                    color: #1d4ed8;
                    border: 1px solid rgba(59, 130, 246, 0.4);
                    border-radius: 7px;
                    padding: 4px 14px;
                    font-size: 11px;
                    font-weight: 500;
                }
                #test_btn:hover {
                    background-color: rgba(59, 130, 246, 0.22);
                    border-color: #2563eb;
                    color: #1e40af;
                }
                #test_btn:pressed {
                    background-color: rgba(59, 130, 246, 0.35);
                }
                #test_btn:disabled {
                    background-color: rgba(0, 0, 0, 0.04);
                    border-color: rgba(0, 0, 0, 0.1);
                    color: #9ca3af;
                }

                QComboBox::drop-down {
                    subcontrol-origin: padding; subcontrol-position: center right;
                    border: none; width: 26px; background: transparent;
                    border-top-right-radius: 8px; border-bottom-right-radius: 8px;
                }
                QComboBox::down-arrow {
                    image: url("CHEVRON_LIGHT_URL");
                    width: 11px; height: 11px; margin-right: 9px;
                }
                QComboBox::down-arrow:on {
                    image: url("CHEVRON_ACCENT_URL");
                }
                QComboBox QAbstractItemView {
                    background-color: #ffffff;
                    color: #1f2937;
                    border: 1.5px solid rgba(0,0,0,25);
                    border-radius: 8px;
                    padding: 4px;
                    outline: none;
                }
                QComboBox QAbstractItemView::item {
                    min-height: 26px;
                    padding: 4px 10px;
                    border-radius: 6px;
                    margin: 1px 2px;
                }
                QComboBox QAbstractItemView::item:hover {
                    background-color: rgba(0, 0, 0, 10);
                }
                QComboBox QAbstractItemView::item:selected {
                    background-color: rgba(59, 130, 246, 180);
                    color: white;
                }

                QCheckBox { color: #374151; spacing: 8px; }
                QCheckBox::indicator {
                    width: 16px; height: 16px;
                    border: 1px solid rgba(0,0,0,25);
                    border-radius: 4px;
                    background: #ffffff;
                }
                QCheckBox::indicator:checked {
                    background: #2563eb;
                    border-color: #2563eb;
                }

                QSlider::groove:horizontal {
                    height: 4px; background: rgba(0,0,0,16); border-radius: 2px;
                }
                QSlider::handle:horizontal {
                    width: 14px; height: 14px; margin: -5px 0;
                    background: #2563eb; border-radius: 7px;
                }

                /* 底部导航按钮 */
                #nav_btn {
                    padding: 6px 20px;
                    background: rgba(0, 0, 0, 0.05);
                    border: 1px solid rgba(0, 0, 0, 16);
                    border-radius: 8px;
                    color: #374151;
                    font-size: 12px;
                }
                #nav_btn:hover {
                    background: rgba(0, 0, 0, 0.1);
                    border-color: rgba(0, 0, 0, 24);
                }
                #nav_btn_primary {
                    padding: 6px 24px;
                    background: #2563eb;
                    color: white;
                    border: none;
                    border-radius: 8px;
                    font-size: 12px;
                    font-weight: bold;
                }
                #nav_btn_primary:hover {
                    background: #1d4ed8;
                }
                #finish_title { color: #1f2937; }
                #note { color: #6b7280; font-size: 11px; line-height: 1.4; }
            """

        self.setStyleSheet(
            qss.replace("#3b82f6", accent)
               .replace("#2563eb", accent_dark)
               .replace("59, 130, 246", accent_rgb)
               .replace("59,130,246", accent_rgb)
               .replace("CHEVRON_DARK_URL", get_chevron_svg_path("dark"))
               .replace("CHEVRON_LIGHT_URL", get_chevron_svg_path("light"))
               .replace("CHEVRON_ACCENT_URL", get_chevron_svg_path("accent"))
        )
