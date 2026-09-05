"""Vector and glyph icon utilities for Veiled.

Generates crisp high-DPI icons from vector SVGs for menus, model chips,
action buttons, and dropdown selection boxes.
"""

import os
import tempfile
from pathlib import Path
from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor
from PyQt6.QtSvg import QSvgRenderer

_ICON_CACHE: dict[tuple[str, int], QIcon] = {}

# Standard clean modern SVG icons (viewBox 0 0 24 24)
_SVGS = {
    # ── AI Model Family Icons ────────────────────────────────────────────────
    "brain": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#a78bfa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"/>
        <path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"/>
        <path d="M12 5v13"/>
    </svg>""",

    "eye": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/>
        <circle cx="12" cy="12" r="3" fill="#38bdf8" fill-opacity="0.3"/>
    </svg>""",

    "lightning": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#fbbf24" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" fill="#fbbf24" fill-opacity="0.25"/>
    </svg>""",

    "sparkles": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3z" fill="#60a5fa" fill-opacity="0.2"/>
    </svg>""",

    "robot": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="11" width="18" height="10" rx="3" fill="#34d399" fill-opacity="0.15"/>
        <circle cx="12" cy="5" r="2"/>
        <path d="M12 7v4"/>
        <line x1="8" y1="16" x2="8" y2="16.01"/>
        <line x1="16" y1="16" x2="16" y2="16.01"/>
    </svg>""",

    # ── Providers ────────────────────────────────────────────────────────────
    "openai": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#10b981" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9" fill="#10b981" fill-opacity="0.15"/>
        <circle cx="12" cy="12" r="3.5" fill="#10b981"/>
        <path d="M12 3v3M12 18v3M3 12h3M18 12h3"/>
    </svg>""",

    "claude": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#d97706" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9" fill="#d97706" fill-opacity="0.15"/>
        <path d="M12 6v12M6 12h12M7.5 7.5l9 9M7.5 16.5l9-9"/>
    </svg>""",

    "deepseek": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#0ea5e9" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M3 15c2-2 5-3 8-1 2 1 4 2 6 1 3-1 5-4 5-7-1 4-3 8-7 9-4 1-8-1-12-2z" fill="#0ea5e9" fill-opacity="0.3"/>
        <circle cx="16" cy="8" r="1.5" fill="#0ea5e9"/>
        <circle cx="12" cy="12" r="9"/>
    </svg>""",

    "custom": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9" fill="#94a3b8" fill-opacity="0.1"/>
        <path d="M12 2v4m0 12v4M2 12h4m12 0h4"/>
        <circle cx="12" cy="12" r="3"/>
    </svg>""",

    # ── UI Features & Settings ────────────────────────────────────────────────
    "gear": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="3"/>
        <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
    </svg>""",

    "bolt": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" fill="#38bdf8" fill-opacity="0.3"/>
    </svg>""",

    "moon": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#818cf8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" fill="#818cf8" fill-opacity="0.25"/>
    </svg>""",

    "sun": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#f59e0b" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="4" fill="#f59e0b" fill-opacity="0.25"/>
        <path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>
    </svg>""",

    "check": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#22c55e" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9" fill="#22c55e" fill-opacity="0.15"/>
        <polyline points="9 12 11 14 15 10"/>
    </svg>""",

    "cross": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9" fill="#ef4444" fill-opacity="0.15"/>
        <line x1="15" y1="9" x2="9" y2="15"/>
        <line x1="9" y1="9" x2="15" y2="15"/>
    </svg>""",

    # ── Window Positions ──────────────────────────────────────────────────────
    "pos_br": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" stroke-opacity="0.3"/>
        <rect x="12" y="12" width="7" height="7" rx="1.5" fill="#60a5fa"/>
    </svg>""",

    "pos_bl": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" stroke-opacity="0.3"/>
        <rect x="5" y="12" width="7" height="7" rx="1.5" fill="#60a5fa"/>
    </svg>""",

    "pos_tr": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" stroke-opacity="0.3"/>
        <rect x="12" y="5" width="7" height="7" rx="1.5" fill="#60a5fa"/>
    </svg>""",

    "pos_tl": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" stroke-opacity="0.3"/>
        <rect x="5" y="5" width="7" height="7" rx="1.5" fill="#60a5fa"/>
    </svg>""",

    "pos_center": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="3" stroke-opacity="0.3"/>
        <rect x="8.5" y="8.5" width="7" height="7" rx="1.5" fill="#60a5fa"/>
    </svg>""",

    # ── History Mode ──────────────────────────────────────────────────────────
    "history_primary": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#3b82f6" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="12" cy="12" r="9"/>
        <circle cx="12" cy="12" r="4" fill="#3b82f6"/>
    </svg>""",

    "history_all": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#10b981" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1-2.5-2.5Z"/>
        <path d="M6 6h10M6 10h10M6 14h6"/>
    </svg>""",

    # ── Menu Styles ───────────────────────────────────────────────────────────
    "menu_native": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#94a3b8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <path d="M3 9h18M9 21V9"/>
    </svg>""",

    "menu_styled": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#a855f7" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <circle cx="13.5" cy="6.5" r="1.5" fill="#ec4899"/>
        <circle cx="17.5" cy="10.5" r="1.5" fill="#f59e0b"/>
        <circle cx="8.5" cy="7.5" r="1.5" fill="#3b82f6"/>
        <path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.9 0 1.6-.7 1.6-1.6 0-.4-.2-.8-.5-1.1-.3-.3-.4-.8-.4-1.3 0-.9.7-1.6 1.6-1.6H16c3.3 0 6-2.7 6-6 0-5.5-4.5-10-10-10z"/>
    </svg>""",

    # ── Background Fill Modes ─────────────────────────────────────────────────
    "bg_fill": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2" fill="#60a5fa" fill-opacity="0.2"/>
        <path d="M15 3v18M9 3v18"/>
    </svg>""",

    "bg_fit": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <rect x="6" y="6" width="12" height="12" rx="1" fill="#60a5fa" fill-opacity="0.25"/>
    </svg>""",

    "bg_stretch": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <polyline points="15 3 21 3 21 9"/>
        <polyline points="9 21 3 21 3 15"/>
        <line x1="21" y1="3" x2="14" y2="10"/>
        <line x1="3" y1="21" x2="10" y2="14"/>
    </svg>""",

    "bg_center": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <circle cx="12" cy="12" r="3" fill="#60a5fa"/>
    </svg>""",

    "bg_tile": """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#60a5fa" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2"/>
        <path d="M12 3v18M3 12h18"/>
    </svg>""",
}


def get_svg_icon(svg_str: str, size: int = 24) -> QIcon:
    """Render an SVG string into a multi-resolution sharp QIcon."""
    cache_key = (svg_str, size)
    if cache_key in _ICON_CACHE:
        return _ICON_CACHE[cache_key]

    renderer = QSvgRenderer(QByteArray(svg_str.encode("utf-8")))
    # Draw at 2x size for high-DPI clarity
    render_size = size * 2
    pixmap = QPixmap(render_size, render_size)
    pixmap.fill(QColor(0, 0, 0, 0))

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter)
    painter.end()

    pixmap.setDevicePixelRatio(2.0)
    icon = QIcon(pixmap)
    _ICON_CACHE[cache_key] = icon
    return icon


def get_icon(name: str, size: int = 20) -> QIcon:
    """Get a cached QIcon by name from predefined SVGs."""
    svg = _SVGS.get(name)
    if svg:
        return get_svg_icon(svg, size=size)
    return QIcon()


def get_model_icon(model_id: str, vision: bool = False, size: int = 18) -> QIcon:
    """Return a tailored semantic vector icon for an AI model.

    Distinguishes reasoning models (brain), vision models (eye),
    fast/mini models (lightning), DeepSeek, Claude, and flagship LLMs.
    """
    m = (model_id or "").lower()

    # 1. Reasoning / Thinking models
    if any(k in m for k in ("o1", "o3", "o4", "r1", "reasoner", "thinking", "reasoning")):
        return get_icon("brain", size=size)

    # 2. Vision models (if explicit vision flag or hint)
    if vision or any(k in m for k in ("vision", "-vl", "vl-", "qwen-vl", "pixtral")):
        return get_icon("eye", size=size)

    # 3. Fast / Mini / Efficient models
    if any(k in m for k in ("mini", "haiku", "flash", "turbo", "lite", "fast")):
        return get_icon("lightning", size=size)

    # 4. Model families
    if "claude" in m:
        return get_icon("claude", size=size)
    if "deepseek" in m:
        return get_icon("deepseek", size=size)
    if any(k in m for k in ("gpt-4.5", "gpt-5", "gpt-4", "chat")):
        return get_icon("sparkles", size=size)

    return get_icon("robot", size=size)


def get_provider_icon(kind_or_name: str, size: int = 18) -> QIcon:
    """Return a clean provider icon."""
    k = (kind_or_name or "").lower()
    if "openai" in k:
        return get_icon("openai", size=size)
    if "claude" in k or "anthropic" in k:
        return get_icon("claude", size=size)
    if "deepseek" in k:
        return get_icon("deepseek", size=size)
    return get_icon("custom", size=size)


def get_provider_symbol(kind_or_name: str) -> str:
    """Return an aesthetic emoji symbol for text headers / sections."""
    k = (kind_or_name or "").lower()
    if "openai" in k:
        return "🟢"
    if "claude" in k or "anthropic" in k:
        return "🟣"
    if "deepseek" in k:
        return "🔵"
    return "🔌"


def get_model_symbol(model_id: str, vision: bool = False) -> str:
    """Return an aesthetic emoji symbol for text badges / chips."""
    m = (model_id or "").lower()
    if any(k in m for k in ("o1", "o3", "o4", "r1", "reasoner", "thinking")):
        return "🧠"
    if vision or any(k in m for k in ("vision", "-vl", "vl-")):
        return "👁"
    if any(k in m for k in ("mini", "haiku", "flash", "turbo")):
        return "⚡"
    if "deepseek" in m:
        return "🐳"
    if "claude" in m:
        return "🎭"
    if "gpt" in m:
        return "✨"
    return "🤖"


_CHEVRON_CACHE: dict[str, str] = {}


def get_chevron_svg_path(variant: str = "dark") -> str:
    """Return an absolute file path to a crisp vector chevron down arrow SVG.

    Variants:
    - 'dark': for dark theme comboboxes (#9ca3af)
    - 'light': for light theme comboboxes (#4b5563)
    - 'accent': for focused or open comboboxes (#3b82f6)
    - 'disabled_dark': (#4b5563)
    - 'disabled_light': (#d1d5db)
    """
    if variant in _CHEVRON_CACHE and os.path.exists(_CHEVRON_CACHE[variant]):
        return _CHEVRON_CACHE[variant]

    color_map = {
        "dark": "#9ca3af",
        "light": "#4b5563",
        "accent": "#3b82f6",
        "disabled_dark": "#4b5563",
        "disabled_light": "#d1d5db",
    }
    color = color_map.get(variant, "#9ca3af")
    svg_content = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.5" '
        f'stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="m6 9 6 6 6-6"/></svg>'
    )

    try:
        res_dir = Path(__file__).parent / "resources"
        res_dir.mkdir(parents=True, exist_ok=True)
        file_path = res_dir / f"chevron_down_{variant}.svg"
        file_path.write_text(svg_content, encoding="utf-8")
        clean_path = str(file_path).replace("\\", "/")
        _CHEVRON_CACHE[variant] = clean_path
        return clean_path
    except Exception:
        temp_dir = Path(tempfile.gettempdir()) / "veiled_icons"
        temp_dir.mkdir(parents=True, exist_ok=True)
        file_path = temp_dir / f"chevron_down_{variant}.svg"
        file_path.write_text(svg_content, encoding="utf-8")
        clean_path = str(file_path).replace("\\", "/")
        _CHEVRON_CACHE[variant] = clean_path
        return clean_path


def setup_combobox(cb):
    """Configure a QComboBox so its popup container window is frameless and translucent,
    preventing Windows from drawing opaque square corner boxes behind rounded dropdown menus.
    """
    try:
        view = cb.view()
        container = view.window()
        container.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    except Exception:
        pass


def get_app_icon() -> QIcon:
    """Return the official application QIcon from resources or root."""
    import sys
    candidates = []
    this_dir = Path(__file__).resolve().parent
    candidates.append(this_dir / "resources" / "app_icon.ico")
    candidates.append(this_dir / "resources" / "app_icon.png")
    candidates.append(this_dir.parent / "app_icon.ico")
    candidates.append(this_dir.parent / "app_icon.png")

    exe_dir = Path(sys.executable).resolve().parent
    candidates.append(exe_dir / "app_icon.ico")
    candidates.append(exe_dir / "src" / "resources" / "app_icon.ico")
    candidates.append(exe_dir / "src" / "resources" / "app_icon.png")

    if hasattr(sys, "_MEIPASS"):
        meipass_dir = Path(sys._MEIPASS).resolve()
        candidates.append(meipass_dir / "app_icon.ico")
        candidates.append(meipass_dir / "src" / "resources" / "app_icon.ico")
        candidates.append(meipass_dir / "src" / "resources" / "app_icon.png")

    for p in candidates:
        if p.exists():
            icon = QIcon(str(p))
            if not icon.isNull():
                return icon

    return QIcon()

