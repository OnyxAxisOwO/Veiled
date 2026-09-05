import ctypes
import io
from PyQt6.QtWidgets import QWidget, QApplication
from PyQt6.QtCore import Qt, QRect, QPoint, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QPixmap, QPen, QCursor, QFont

WDA_EXCLUDEFROMCAPTURE = 0x00000011


def grab_fullscreen_png() -> bytes | None:
    """抓取主屏整屏并返回 PNG 字节（全分辨率）。"""
    from PyQt6.QtCore import QBuffer, QIODevice
    screen = QApplication.primaryScreen()
    if not screen:
        return None
    pixmap = screen.grabWindow(0)
    if pixmap.isNull():
        return None
    qbuf = QBuffer()
    qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(qbuf, "PNG")
    return bytes(qbuf.data())


class ScreenshotOverlay(QWidget):
    captured = pyqtSignal(bytes)
    cancelled = pyqtSignal()

    def __init__(self, screenshot_protection: bool = True):
        super().__init__(None)
        self._screenshot_protection = screenshot_protection
        self._start_pos: QPoint | None = None
        self._current_pos: QPoint | None = None
        self._selecting = False
        self._full_pixmap: QPixmap | None = None
        self._dpr: float = 1.0

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))

    def start_capture(self):
        screen = QApplication.primaryScreen()
        if not screen:
            self.cancelled.emit()
            return
        # 在显示覆盖层之前抓屏，确保不把遮罩本身抓进去。
        self._dpr = screen.devicePixelRatio()
        pixmap = screen.grabWindow(0)
        # grabWindow 返回的是物理像素位图，设置 dpr 后绘制/坐标才与逻辑像素一致。
        pixmap.setDevicePixelRatio(self._dpr)
        self._full_pixmap = pixmap
        if pixmap.isNull():
            self.cancelled.emit()
            return

        self.setGeometry(screen.geometry())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if self._screenshot_protection:
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)

    def paintEvent(self, event):
        if not self._full_pixmap:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(0, 0, self._full_pixmap)

        if self._start_pos and self._current_pos:
            selection = QRect(self._start_pos, self._current_pos).normalized()
            painter.fillRect(self.rect(), QColor(0, 0, 0, 120))
            painter.setClipRect(selection)
            painter.drawPixmap(0, 0, self._full_pixmap)
            painter.setClipping(False)

            x, y, w, h = selection.x(), selection.y(), selection.width(), selection.height()

            # Outer subtle border
            painter.setPen(QPen(QColor(255, 255, 255, 60), 1))
            painter.drawRect(x - 1, y - 1, w + 2, h + 2)

            # Main outline frame (modern vibrant accent)
            painter.setPen(QPen(QColor(59, 130, 246), 2))
            painter.drawRect(x, y, w, h)

            # Sleek corner L-brackets
            bracket_len = min(16, max(6, min(w, h) // 4))
            if bracket_len >= 6:
                bracket_pen = QPen(QColor(147, 197, 253), 3.0)
                bracket_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(bracket_pen)
                # Top-left
                painter.drawLine(x, y, x + bracket_len, y)
                painter.drawLine(x, y, x, y + bracket_len)
                # Top-right
                painter.drawLine(x + w, y, x + w - bracket_len, y)
                painter.drawLine(x + w, y, x + w, y + bracket_len)
                # Bottom-left
                painter.drawLine(x, y + h, x + bracket_len, y + h)
                painter.drawLine(x, y + h, x, y + h - bracket_len)
                # Bottom-right
                painter.drawLine(x + w, y + h, x + w - bracket_len, y + h)
                painter.drawLine(x + w, y + h, x + w, y + h - bracket_len)

            # Midpoint handle dots for precision framing feel
            if w > 40 and h > 40:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(255, 255, 255, 230))
                dot_r = 3
                painter.drawEllipse(QPoint(x + w // 2, y), dot_r, dot_r)
                painter.drawEllipse(QPoint(x + w // 2, y + h), dot_r, dot_r)
                painter.drawEllipse(QPoint(x, y + h // 2), dot_r, dot_r)
                painter.drawEllipse(QPoint(x + w, y + h // 2), dot_r, dot_r)

            # Floating dimension pill badge
            if w >= 24 and h >= 20:
                dim_text = f"{w} × {h}"
                font = QFont("Microsoft YaHei UI", 9)
                font.setBold(True)
                painter.setFont(font)
                fm = painter.fontMetrics()
                pill_w = fm.horizontalAdvance(dim_text) + 20
                pill_h = 24
                pill_x = max(8, min(x + (w - pill_w) // 2, self.width() - pill_w - 8))
                pill_y = y - pill_h - 8 if (y - pill_h - 8 >= 8) else (y + h + 8)
                pill_rect = QRect(pill_x, pill_y, pill_w, pill_h)

                painter.setPen(QPen(QColor(255, 255, 255, 45), 1))
                painter.setBrush(QColor(15, 17, 23, 230))
                painter.drawRoundedRect(pill_rect, 12, 12)

                painter.setPen(QColor(241, 245, 249))
                painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, dim_text)
        else:
            painter.fillRect(self.rect(), QColor(0, 0, 0, 110))

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_pos = event.position().toPoint()
            self._current_pos = self._start_pos
            self._selecting = True

    def mouseMoveEvent(self, event):
        if self._selecting:
            self._current_pos = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._selecting:
            self._selecting = False
            if self._start_pos and self._current_pos:
                rect = QRect(self._start_pos, self._current_pos).normalized()
                if rect.width() > 10 and rect.height() > 10:
                    self._do_capture(rect)
                else:
                    self.cancelled.emit()
            self.hide()

    def _do_capture(self, rect: QRect):
        if not self._full_pixmap:
            self.cancelled.emit()
            return
        # 选区是逻辑像素，位图是物理像素，按 dpr 换算后裁剪以保证全分辨率。
        dpr = self._dpr or 1.0
        phys = QRect(
            int(rect.x() * dpr), int(rect.y() * dpr),
            int(rect.width() * dpr), int(rect.height() * dpr),
        )
        cropped = self._full_pixmap.copy(phys)
        buf = io.BytesIO()
        from PyQt6.QtCore import QBuffer, QIODevice
        qbuf = QBuffer()
        qbuf.open(QIODevice.OpenModeFlag.WriteOnly)
        cropped.save(qbuf, "PNG")
        self.captured.emit(bytes(qbuf.data()))
        self._full_pixmap = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._selecting = False
            self.hide()
            self.cancelled.emit()
