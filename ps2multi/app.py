"""
Cruyfford PS2 Multi-Game Studio — modern PySide6 GUI.
Run:  python -m ps2multi.app   (or run main.py)
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import traceback

from PySide6.QtCore import QSettings, QStandardPaths, QSize, Qt, QThread, Signal, QRectF, QPointF
from PySide6.QtGui import (QColor, QFont, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSlider, QSplitter,
                               QStackedWidget, QStyle, QStyledItemDelegate, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

try:
    from . import core, launcher
except ImportError:  # run as script
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from ps2multi import core, launcher

APP_NAME = "Cruyfford PS2 Multi-Game Studio"
VERSION = "2.2"


def resource_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    p = os.path.join(base, "assets")
    if not os.path.isdir(p):
        p = os.path.join(base, "ps2multi", "assets")
    return p


# ==========================================================================
# i18n
# ==========================================================================
T = {
    "subtitle": ("صانع أقراص PS2 متعددة الألعاب", "PS2 multi-game disc builder"),
    "nav_games": ("الألعاب", "Games"),
    "nav_conf": ("التعارضات والتعديلات", "Conflicts / Patches"),
    "nav_menu": ("قائمة التشغيل", "Launcher Menu"),
    "nav_build": ("بناء القرص", "Build Disc"),
    "open_proj": ("فتح مشروع", "Open project"),
    "save_proj": ("حفظ المشروع", "Save project"),
    "lang": ("English", "العربية"),
    "add_iso": ("إضافة ISO", "Add ISO"),
    "add_dir": ("إضافة مجلد", "Add folder"),
    "auto_meta": ("جلب الغلاف والاسم تلقائياً", "Auto-fetch cover & name"),
    "fetch_all": ("جلب للكل", "Fetch for all"),
    "busy_fetch": ("جاري جلب الأغلفة والأسماء…", "Fetching covers & names…"),
    "fetching": ("جلب الغلاف: {0}", "Fetching cover: {0}"),
    "fetch_result": ("الأغلفة: {0} من {2}  ·  الأسماء: {1} من {2}", "Covers: {0}/{2}  ·  Names: {1}/{2}"),
    "fetch_none": ("لم يُعثر على شيء — تأكد من اتصال الإنترنت", "Nothing found — check your internet connection"),
    "serial": ("الرقم التسلسلي", "Serial"),
    "remove": ("حذف", "Remove"),
    "up": ("للأعلى", "Up"),
    "down": ("للأسفل", "Down"),
    "drop_hint": ("اسحب ملفات ISO أو مجلدات الألعاب إلى هنا\nأو استخدم زر «إضافة ISO»",
                  "Drop game ISOs or folders here\nor use “Add ISO”"),
    "title": ("الاسم في القائمة", "Menu title"),
    "desc": ("الوصف", "Description"),
    "cover": ("الغلاف", "Cover"),
    "choose": ("اختيار…", "Choose…"),
    "clear": ("إزالة", "Clear"),
    "source": ("المصدر", "Source"),
    "elf": ("ملف التشغيل", "Boot ELF"),
    "size": ("الحجم", "Size"),
    "files": ("الملفات", "Files"),
    "vmode": ("نظام الفيديو", "Video mode"),
    "paths_found": ("المسارات المكتشفة داخل ELF/IRX", "Paths found in ELF/IRX"),
    "add_scan": ("إضافة ملف للفحص والتعديل", "Add file to patch scan"),
    "ascii_note": ("الأحرف الإنجليزية فقط (خط المشغل لا يدعم العربية)",
                   "ASCII only (the launcher font has no Arabic)"),
    "analyze": ("تحليل التعارضات", "Analyze conflicts"),
    "add_custom": ("تعديل يدوي (بحث/استبدال)", "Manual patch (find/replace)"),
    "col_item": ("العنصر", "Item"),
    "col_detail": ("التفاصيل", "Details"),
    "col_level": ("الثقة", "Confidence"),
    "renames": ("إعادة تسمية", "Renames"),
    "patches": ("تعديلات المسارات", "Path patches"),
    "no_changes": ("لا يحتاج أي تعديل ✓", "No changes needed ✓"),
    "shared": ("مشترك مع ألعاب أخرى (بلا تكرار)", "Shared with other games (deduplicated)"),
    "warnings": ("التنبيهات", "Warnings"),
    "lvl_high": ("عالية", "High"), "lvl_med": ("متوسطة", "Medium"),
    "lvl_low": ("منخفضة", "Low"), "lvl_custom": ("يدوي", "Manual"),
    "edit_rename": ("اسم جديد لـ {0} (نفس الطول: {1} أحرف)", "New name for {0} (same length: {1})"),
    "bad_rename": ("الاسم يجب أن يكون بنفس الطول ومن الأحرف A-Z و0-9 و_ فقط",
                   "Name must be the same length and use A-Z, 0-9, _ only"),
    "summary": ("{0} إعادة تسمية · {1} تعديل مفعّل · {2} تنبيه", "{0} renames · {1} active patches · {2} warnings"),
    "not_analyzed": ("لم يتم التحليل بعد — اضغط «تحليل التعارضات»", "Not analyzed yet — press “Analyze conflicts”"),
    "loader": ("ملف المشغل (Multiload ELF)", "Launcher ELF (Multiload)"),
    "loader_name": ("اسم المشغل على القرص", "Launcher name on disc"),
    "import_comp": ("استيراد من قرص تجميعي موجود…", "Import from existing compilation…"),
    "background": ("صورة الخلفية", "Background image"),
    "tools": ("أدوات إضافية", "Extra tools"),
    "add_tool": ("إضافة ELF", "Add ELF"),
    "add_launchelf": ("+ LaunchELF", "+ LaunchELF"),
    "add_hdtv": ("+ HDTV Player", "+ HDTV Player"),
    "target": ("الاسم على القرص", "Name on disc"),
    "preview": ("معاينة تقريبية للقائمة", "Approximate menu preview"),
    "volume": ("اسم القرص", "Volume label"),
    "output": ("ملف الإخراج", "Output ISO"),
    "build": ("بناء ISO", "Build ISO"),
    "log": ("السجل", "Log"),
    "busy_load": ("جاري قراءة الألعاب…", "Reading games…"),
    "busy_analyze": ("جاري التحليل ومقارنة الملفات…", "Analyzing & comparing files…"),
    "busy_build": ("جاري بناء الـISO…", "Building ISO…"),
    "busy_import": ("جاري الاستيراد…", "Importing…"),
    "err": ("خطأ", "Error"),
    "done": ("تم", "Done"),
    "built_ok": ("تم بناء القرص بنجاح:\n{0}", "Disc built successfully:\n{0}"),
    "need_games": ("أضف لعبة واحدة على الأقل", "Add at least one game"),
    "need_output": ("اختر مكان ملف الإخراج", "Choose an output file"),
    "need_loader": ("اختر ملف المشغل (مثل DMCJ_666.88)", "Choose the launcher ELF (e.g. DMCJ_666.88)"),
    "has_errors": ("يوجد {0} تنبيه خطير قد يمنع بعض الألعاب من العمل.\nهل تريد المتابعة؟",
                   "{0} serious warnings may stop some games from working.\nContinue anyway?"),
    "size_label": ("الحجم المتوقع: {0}", "Estimated size: {0}"),
    "fits_dvd5": ("يناسب DVD5 (4.7GB)", "Fits DVD5 (4.7GB)"),
    "fits_dvd9": ("يحتاج DVD9 (8.5GB)", "Needs DVD9 (8.5GB)"),
    "too_big": ("أكبر من DVD9!", "Larger than DVD9!"),
    "custom_title": ("تعديل يدوي", "Manual patch"),
    "game": ("اللعبة", "Game"),
    "find": ("ابحث عن (نص)", "Find (text)"),
    "replace": ("استبدل بـ (نفس الطول)", "Replace with (same length)"),
    "same_len": ("النصان يجب أن يكونا بنفس الطول", "Both strings must have the same length"),
    "imported": ("تم استيراد المشغل والخلفية و{0} أداة", "Imported launcher, background and {0} tools"),
    "choose_file": ("اختر ملفاً", "Choose a file"),
    "w_no_refs": ("لم يُعثر على مسارات cdrom0 داخل ELF — قد تبني اللعبة مساراتها وقت التشغيل أو تقرأ بأرقام سيكتورات (LBA). جرّبها جيداً.",
                  "No cdrom0 paths in ELF — the game may build paths at runtime or read by LBA. Test it well."),
    "w_sys_cnf": ("اللعبة تذكر SYSTEM.CNF — قد تتحقق من رقمها التسلسلي على القرص.",
                  "Game references SYSTEM.CNF — it may verify its serial on disc."),
    "w_rename_no_hits": ("تمت إعادة التسمية ({0}) لكن لم يوجد أي مسار مفعّل يشير إليها — اللعبة لن تجد ملفاتها!",
                         "Renamed ({0}) but no enabled path patch points to it — the game won't find its files!"),
    "w_skip_nonascii": ("ملف باسم غير إنجليزي لن يُنسخ (غالباً ملف تعليمات): {0}", "Non-ASCII file name skipped (usually a readme): {0}"),
    "comp_split": ("قرص تجميعي: تم فصله إلى {0} ألعاب", "Compilation disc: split into {0} games"),
    "w_huge_file": ("ملف أكبر من 4GB: {0}", "File larger than 4GB: {0}"),
    "w_len_mismatch": ("طول الاسم الجديد مختلف: {0}", "New name length differs: {0}"),
    "w_layout_clash": ("تعارض بعد التعديل في: {0}", "Clash after patching at: {0}"),
    "e_raw_cd": ("هذه صورة CD خام (BIN 2352). حوّلها إلى ISO أولاً.", "This is a raw CD image (BIN/2352). Convert it to ISO first."),
    "e_no_system_cnf": ("لا يوجد SYSTEM.CNF — ليست لعبة PS2 صالحة.", "No SYSTEM.CNF — not a valid PS2 game."),
    "e_no_boot2": ("SYSTEM.CNF لا يحتوي BOOT2.", "SYSTEM.CNF has no BOOT2 line."),
    "e_elf_missing": ("ملف التشغيل غير موجود: {0}", "Boot ELF missing: {0}"),
    "e_bad_iso": ("الملف ليس ISO صالحاً.", "Not a valid ISO file."),
    "e_no_loader": ("لم يتم اختيار ملف المشغل.", "No launcher ELF selected."),
    "project_filter": ("مشروع (*.ps2multi)", "Project (*.ps2multi)"),
    "unsaved_title": ("الاسم يحتوي أحرفاً غير إنجليزية — ستُحذف عند البناء", "Title has non-ASCII characters — they'll be stripped"),
    "nav_shrink": ("تصغير الحجم", "Shrink size"),
    "scan_pad": ("فحص ملفات الحشو", "Scan padding files"),
    "shrink_intro": ("ملفات الحشو (Dummy/Padding) ملفات كبيرة كلها نفس البايت (غالباً أصفار) وضعتها الشركات لتسريع القراءة من القرص. "
                     "البرنامج يستبدلها بملف صغير (2KB) بنفس الاسم حتى لا تتعطل اللعبة.",
                     "Padding/dummy files are large files made of one repeated byte (usually zeros) used to position data on disc. "
                     "They're replaced with a tiny 2KB file of the same name so the game still finds them."),
    "pad_none": ("لا توجد ملفات حشو", "No padding files"),
    "pad_not_scanned": ("لم يُفحص بعد", "Not scanned yet"),
    "pad_ref": ("⚠ اسمه موجود داخل ELF — قد تقرؤه اللعبة", "⚠ Named inside the ELF — the game may read it"),
    "pad_hint": ("اسم يدل على حشو", "Name suggests padding"),
    "pad_byte": ("كله 0x{0}", "all 0x{0}"),
    "savings": ("التوفير: {0}  (من {1} ملف محدد)", "Savings: {0}  ({1} files selected)"),
    "busy_pad": ("جاري فحص ملفات الحشو…", "Scanning for padding files…"),
    "select_all": ("تحديد الكل", "Select all"),
    "select_none": ("إلغاء الكل", "Select none"),
    "col_file": ("الملف", "File"),
    "col_size": ("الحجم", "Size"),
    "col_note": ("ملاحظة", "Note"),
    "launcher_type": ("نوع المشغل", "Launcher type"),
    "crl_name": ("مشغل كروفورد — موسيقى + عربي + أشكال", "Cruyfford Launcher — music + Arabic + layouts"),
    "ml_name": ("Multiload الكلاسيكي (مثل قرص DMCJ)", "Classic Multiload (like the DMCJ disc)"),
    "crl_note": ("جاهز: موسيقى خلفية، 3 أشكال للقائمة، نصوص عربية، لون مخصص.", "Ready: background music, 3 layouts, Arabic text, custom color."),
    "crl_missing": ("ملف المشغل CRLAUNCH.ELF غير موجود بعد — ابنِ البرنامج عبر GitHub Actions ليُضاف تلقائياً، أو ضع الملف في assets/launcher.",
                    "CRLAUNCH.ELF not found yet — build via GitHub Actions (it gets bundled) or put it in assets/launcher."),
    "ml_note": ("بدون صوت، توزيع ثابت، إنجليزي فقط.", "No sound, fixed layout, English only."),
    "layout": ("شكل القائمة", "Layout"),
    "lay_carousel": ("شريط متحرك (مثل PS5)", "Carousel (PS5-like)"),
    "lay_grid": ("شبكة أغلفة", "Cover grid"),
    "lay_list": ("قائمة + غلاف كبير", "List + big cover"),
    "header": ("عنوان القرص", "Disc title"),
    "header_ph": ("مثال: مجموعة ديفل ماي كراي", "e.g. Devil May Cry Collection"),
    "accent": ("اللون", "Color"),
    "rtl": ("اتجاه عربي (من اليمين)", "Right-to-left"),
    "ui_lang": ("لغة التلميحات", "Hint language"),
    "music": ("الموسيقى", "Music"),
    "no_music": ("بدون موسيقى", "No music"),
    "music_vol": ("مستوى الصوت", "Volume"),
    "music_note": ("WAV يعمل مباشرة. MP3/OGG/FLAC تحتاج ffmpeg مثبتاً. الحد 10 دقائق (~5MB لكل دقيقة).",
                   "WAV works directly. MP3/OGG/FLAC need ffmpeg installed. Max 10 minutes (~5MB per minute)."),
    "e_music_need_ffmpeg": ("هذا النوع يحتاج ffmpeg. ثبّته (winget install ffmpeg) أو استخدم ملف WAV.",
                            "This format needs ffmpeg. Install it (winget install ffmpeg) or use a WAV file."),
    "e_music": ("مشكلة في ملف الموسيقى: {0}", "Music file problem: {0}"),
    "e_no_crl": ("ملف CRLAUNCH.ELF غير موجود — ابنه عبر GitHub Actions أو اختر Multiload.",
                 "CRLAUNCH.ELF missing — build it via GitHub Actions or choose Multiload."),
    "count_games": ("{0} لعبة", "{0} games"),
}


class I18n:
    lang = "ar"

    @classmethod
    def t(cls, key, *args):
        pair = T.get(key, (key, key))
        s = pair[0] if cls.lang == "ar" else pair[1]
        return s.format(*args) if args else s


tr = I18n.t


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "\u200e" + (f"{n:.0f} {unit}" if unit == "B" else f"{n:.2f} {unit}") + "\u200e"
        n /= 1024
    return str(n)


# ==========================================================================
# Theme
# ==========================================================================
ACCENT = "#7C5CFF"
ACCENT2 = "#22D3EE"
BG = "#0E1016"
PANEL = "#151821"
CARD = "#1C2030"
BORDER = "#262B3D"
TEXT = "#E7E9F2"
MUTED = "#8A90A6"
OK = "#34D399"
WARN = "#FBBF24"
ERR = "#F87171"

QSS = f"""
* {{ font-family: 'Segoe UI', 'Tajawal', 'Noto Sans Arabic', 'Cairo', sans-serif; font-size: 13px; color: {TEXT}; }}
QMainWindow, #root {{ background: {BG}; }}
#sidebar {{ background: {PANEL}; border: none; }}
#header {{ background: {PANEL}; border-bottom: 1px solid {BORDER}; }}
#appTitle {{ font-size: 18px; font-weight: 700; }}
#appSub {{ color: {MUTED}; font-size: 12px; }}
#pageTitle {{ font-size: 20px; font-weight: 700; }}
#muted {{ color: {MUTED}; }}
#card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; }}
QPushButton {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 10px; padding: 8px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; background: #232843; }}
QPushButton:pressed {{ background: #2A2F4F; }}
QPushButton:disabled {{ color: #555b70; border-color: #20243a; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {ACCENT}, stop:1 #5B8CFF); border: none; font-weight: 700; padding: 10px 22px; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8D72FF, stop:1 #6F9BFF); }}
QPushButton#big {{ font-size: 16px; padding: 14px 30px; }}
QPushButton#nav {{ text-align: left; padding: 12px 16px; border: none; border-radius: 12px; background: transparent; font-size: 14px; }}
QPushButton#nav:hover {{ background: #1E2232; }}
QPushButton#nav:checked {{ background: #262046; color: white; border-left: 3px solid {ACCENT}; }}
QPushButton#ghost {{ background: transparent; border: 1px solid {BORDER}; }}
QLineEdit, QComboBox, QPlainTextEdit {{ background: #11141C; border: 1px solid {BORDER}; border-radius: 9px; padding: 7px 10px; selection-background-color: {ACCENT}; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid {BORDER}; selection-background-color: {ACCENT}; }}
QListWidget, QTreeWidget {{ background: #11141C; border: 1px solid {BORDER}; border-radius: 12px; padding: 6px; outline: none; }}
QTreeWidget::item {{ padding: 5px 2px; border-radius: 6px; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: #2A2350; }}
QListWidget::item {{ border-radius: 8px; padding: 4px; }}
QHeaderView::section {{ background: {PANEL}; color: {MUTED}; border: none; padding: 6px; font-weight: 600; }}
QProgressBar {{ background: #11141C; border: 1px solid {BORDER}; border-radius: 9px; height: 18px; text-align: center; }}
QProgressBar::chunk {{ border-radius: 8px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #2B3047; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #2B3047; border-radius: 4px; min-width: 30px; }}
QSplitter::handle {{ background: transparent; width: 8px; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {ACCENT}; padding: 6px; border-radius: 6px; }}
QDialog {{ background: {PANEL}; }}
QMessageBox {{ background: {PANEL}; }}
QCheckBox::indicator, QTreeWidget::indicator {{ width: 16px; height: 16px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ border: 1px solid {BORDER}; border-radius: 5px; background: #11141C; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: none; }}
"""


# ==========================================================================
# Worker / busy dialog
# ==========================================================================
class Worker(QThread):
    progress = Signal(int, int, str)
    log = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            res = self.fn(lambda a, b, s="": self.progress.emit(int(a), int(b), str(s)),
                          lambda s: self.log.emit(str(s)))
            self.finished_ok.emit(res)
        except Exception as e:  # noqa
            traceback.print_exc()
            self.failed.emit(str(e))


class BusyDialog(QDialog):
    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 24, 26, 24)
        lay.setSpacing(12)
        t = QLabel(title)
        t.setObjectName("pageTitle")
        t.setStyleSheet("font-size:16px;")
        lay.addWidget(t)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        lay.addWidget(self.bar)
        self.lbl = QLabel("")
        self.lbl.setObjectName("muted")
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl)
        self.setStyleSheet(f"QDialog{{background:{PANEL}; border:1px solid {ACCENT}; border-radius:14px;}}")

    def set_progress(self, a, b, s):
        if b > 0:
            self.bar.setRange(0, b)
            self.bar.setValue(min(a, b))
        if s and s != "write":
            self.lbl.setText(s[-70:])


# ==========================================================================
# Delegates & custom widgets
# ==========================================================================
_cover_cache = {}


def cover_pixmap(path, title, key=None) -> QPixmap:
    k = (key, path, title)
    if k not in _cover_cache:
        pm = QPixmap()
        pm.loadFromData(core.make_cover(path, title))
        _cover_cache[k] = pm
    return _cover_cache[k]


class GameDelegate(QStyledItemDelegate):
    def __init__(self, win):
        super().__init__()
        self.win = win

    def sizeHint(self, opt, idx):
        return QSize(260, 84)

    def paint(self, p: QPainter, opt, idx):
        g = self.win.game_by_uid(idx.data(Qt.UserRole))
        if not g:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(opt.rect).adjusted(3, 3, -3, -3)
        sel = bool(opt.state & QStyle.State_Selected)
        hov = bool(opt.state & QStyle.State_MouseOver)
        path = QPainterPath()
        path.addRoundedRect(r, 12, 12)
        p.fillPath(path, QColor("#262046" if sel else ("#1F2335" if hov else CARD)))
        p.setPen(QPen(QColor(ACCENT if sel else BORDER), 1.5 if sel else 1))
        p.drawPath(path)
        rtl = self.win.layoutDirection() == Qt.RightToLeft
        pm = cover_pixmap(g.cover, g.title, g.uid).scaled(52, 62, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        cx = r.right() - 10 - pm.width() if rtl else r.left() + 10
        p.drawPixmap(int(cx), int(r.top() + (r.height() - pm.height()) / 2), pm)
        tx_l = r.left() + 14 if rtl else r.left() + 74
        tx_r = r.right() - 74 if rtl else r.right() - 14
        align = Qt.AlignRight if rtl else Qt.AlignLeft
        num = idx.row() + 1
        f = QFont(p.font())
        f.setBold(True)
        f.setPixelSize(15)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        title = p.fontMetrics().elidedText(f"{num}. {g.title}", Qt.ElideRight, int(tx_r - tx_l))
        p.drawText(QRectF(tx_l, r.top() + 12, tx_r - tx_l, 22), align | Qt.AlignVCenter, title)
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(tx_l, r.top() + 36, tx_r - tx_l, 18), align | Qt.AlignVCenter,
                   f"{g.elf}  ·  {human(g.total_size)}  ·  {g.vmode}")
        st = self.win.game_status(g)
        col = {"ok": OK, "warn": WARN, "error": ERR}.get(st, MUTED)
        p.setBrush(QColor(col))
        p.setPen(Qt.NoPen)
        dx = r.left() + 14 if rtl else r.right() - 14
        p.drawEllipse(QPointF(dx, r.top() + 62), 4, 4)
        p.restore()


class SizeBar(QWidget):
    def __init__(self):
        super().__init__()
        self.value = 0
        self.setMinimumHeight(56)

    def set_value(self, v):
        self.value = v
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), 16
        top = 8
        maxv = core.DVD9 * 1.08
        rect = QRectF(0, top, w, h)
        path = QPainterPath()
        path.addRoundedRect(rect, 8, 8)
        p.fillPath(path, QColor("#11141C"))
        frac = min(self.value / maxv, 1.0)
        col = QColor(OK) if self.value <= core.DVD5 else (QColor(WARN) if self.value <= core.DVD9 else QColor(ERR))
        g = QLinearGradient(0, 0, w, 0)
        g.setColorAt(0, QColor(ACCENT))
        g.setColorAt(1, col)
        fill = QPainterPath()
        fill.addRoundedRect(QRectF(0, top, max(16, w * frac), h), 8, 8)
        if self.value:
            p.fillPath(fill, g)
        p.setPen(QPen(QColor(MUTED), 1, Qt.DashLine))
        f = QFont(p.font())
        f.setPixelSize(11)
        p.setFont(f)
        for lim, name in ((core.DVD5, "DVD5 4.7GB"), (core.DVD9, "DVD9 8.5GB")):
            x = w * lim / maxv
            p.drawLine(QPointF(x, top - 4), QPointF(x, top + h + 4))
            p.drawText(QRectF(x - 60, top + h + 6, 120, 18), Qt.AlignHCenter, name)


class MenuPreview(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setMinimumSize(420, 300)
        self.bg_key = None
        self.bg_pm = QPixmap()
        self.sel = 0
        self._key = None
        self._pm = QPixmap()
        self._cache = {}

    def step(self, d):
        n = len(self.win.games) + len(self.win.extras)
        if n:
            self.sel = (self.sel + d) % n
            self.update()

    def _crl_pixmap(self):
        st = self.win.settings
        items = [launcher.MenuItem("", g.title, g.description, g.cover) for g in self.win.games] + \
                [launcher.MenuItem("", e.title, e.description, e.cover) for e in self.win.extras]
        n = len(items)
        self.sel = min(self.sel, max(0, n - 1))
        key = (st.layout, st.rtl, st.accent, st.header, st.background, st.hint_lang, self.sel,
               tuple((i.title, i.desc, i.cover) for i in items))
        if key != self._key:
            if len(self._cache) > 400:
                self._cache.clear()
            theme = launcher.Theme(layout=st.layout, rtl=st.rtl, accent=st.accent, header=st.header,
                                   hint_lang=st.hint_lang)
            im = launcher.render_preview(items, theme, st.background, core.make_cover, self.sel, self._cache)
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "PNG")
            self._pm = QPixmap()
            self._pm.loadFromData(buf.getvalue())
            self._key = key
        return self._pm

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        W, H = self.width(), self.height()
        sw = min(W, H * 640 / 448)
        sh = sw * 448 / 640
        scr = QRectF((W - sw) / 2, (H - sh) / 2, sw, sh)
        clip = QPainterPath()
        clip.addRoundedRect(scr, 10, 10)
        p.setClipPath(clip)
        if self.win.settings.launcher_type == "crl":
            try:
                p.drawPixmap(scr.toRect(), self._crl_pixmap())
            except Exception:  # noqa
                traceback.print_exc()
        else:
            bgp = self.win.settings.background
            if self.bg_key != bgp:
                self.bg_pm = QPixmap()
                self.bg_pm.loadFromData(core.make_background(bgp))
                self.bg_key = bgp
            p.drawPixmap(scr.toRect(), self.bg_pm)
            items = [(g.cover, g.title, g.uid) for g in self.win.games] + \
                    [(e.cover, e.title, e.uid) for e in self.win.extras]
            if items:
                cw = sw / 6.2
                chh = cw * 155 / 130
                n = min(len(items), 5)
                total = n * cw + (n - 1) * cw * 0.15
                x = scr.left() + (sw - total) / 2
                y = scr.top() + sh * 0.30
                for i, (c, t, u) in enumerate(items[:5]):
                    rr = QRectF(x, y, cw, chh)
                    p.drawPixmap(rr.toRect(), cover_pixmap(c, t, u))
                    if i == 0:
                        p.setPen(QPen(QColor(ACCENT2), 3))
                        p.setBrush(Qt.NoBrush)
                        p.drawRoundedRect(rr.adjusted(-3, -3, 3, 3), 4, 4)
                    x += cw * 1.15
                f = QFont(p.font())
                f.setBold(True)
                f.setPixelSize(int(max(13, sw / 30)))
                p.setFont(f)
                p.setPen(QColor("white"))
                p.drawText(QRectF(scr.left(), y + chh + 18, sw, 30), Qt.AlignHCenter,
                           core.ascii_clean(items[0][1]))
        p.setClipping(False)
        p.setPen(QPen(QColor(BORDER), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(scr, 10, 10)


# ==========================================================================
# Helpers
# ==========================================================================
def card(layout_cls=QVBoxLayout, margins=16, spacing=10):
    f = QFrame()
    f.setObjectName("card")
    lay = layout_cls(f)
    lay.setContentsMargins(margins, margins, margins, margins)
    lay.setSpacing(spacing)
    return f, lay


def page_title(text, sub=None):
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 6)
    lay.setSpacing(2)
    t = QLabel(text)
    t.setObjectName("pageTitle")
    lay.addWidget(t)
    if sub:
        s = QLabel(sub)
        s.setObjectName("muted")
        s.setWordWrap(True)
        lay.addWidget(s)
    return w


def btn(text, slot=None, obj=None, tip=None):
    b = QPushButton(text)
    if obj:
        b.setObjectName(obj)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


# ==========================================================================
# Main window
# ==========================================================================
class MainWindow(QMainWindow):
    def __init__(self, state=None):
        super().__init__()
        self.qs = QSettings("Cruyfford", "PS2MultiStudio")
        if state:
            self.games, self.extras, self.settings, self.plan, self.logtxt = state
        else:
            self.games, self.extras, self.settings, self.plan, self.logtxt = [], [], core.Settings(), None, ""
            default_loader = os.path.join(resource_dir(), "loader", "DMCJ_666.88")
            if os.path.isfile(default_loader):
                self.settings.loader = default_loader
            if not launcher.launcher_available():
                self.settings.launcher_type = "multiload"
            self.settings.hint_lang = I18n.lang
        appdata = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or tempfile.gettempdir()
        self.appdata = appdata
        self.workdir = os.path.join(appdata, "imports")
        self.meta = core.MetaDB(os.path.join(appdata, "cache"))
        os.makedirs(self.workdir, exist_ok=True)
        self._busy = None
        self._worker = None
        self.setWindowTitle(f"{APP_NAME} {VERSION}")
        self.resize(1280, 820)
        self.setMinimumSize(1040, 680)
        self.setAcceptDrops(True)
        self.setLayoutDirection(Qt.RightToLeft if I18n.lang == "ar" else Qt.LeftToRight)
        self._build_ui()
        self.refresh_all()

    # ---------------- state helpers ----------------
    def game_by_uid(self, uid):
        for g in self.games:
            if g.uid == uid:
                return g
        return None

    def game_status(self, g):
        if not self.plan:
            return "none"
        lv = [w.level for w in self.plan.warnings if w.uid == g.uid]
        if "error" in lv:
            return "error"
        if "warn" in lv:
            return "warn"
        return "ok"

    def invalidate(self):
        self.plan = None
        self.refresh_conflicts()

    # ---------------- UI ----------------
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 12, 20, 12)
        logo = QLabel("◈")
        logo.setStyleSheet(f"font-size:28px; color:{ACCENT};")
        hl.addWidget(logo)
        tv = QVBoxLayout()
        tv.setSpacing(0)
        a = QLabel("PS2 Multi-Game Studio")
        a.setObjectName("appTitle")
        b = QLabel(tr("subtitle") + "  ·  Cruyfford")
        b.setObjectName("appSub")
        tv.addWidget(a)
        tv.addWidget(b)
        hl.addLayout(tv)
        hl.addStretch()
        hl.addWidget(btn("📂  " + tr("open_proj"), self.open_project, "ghost"))
        hl.addWidget(btn("💾  " + tr("save_proj"), self.save_project, "ghost"))
        hl.addWidget(btn("🌐  " + tr("lang"), self.toggle_lang, "ghost"))
        outer.addWidget(header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        outer.addLayout(body, 1)

        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(230)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 18, 12, 18)
        sl.setSpacing(6)
        self.navs = QButtonGroup(self)
        for i, (icon, key) in enumerate((("🎮", "nav_games"), ("🧬", "nav_conf"),
                                         ("🗜", "nav_shrink"), ("🧩", "nav_menu"), ("💿", "nav_build"))):
            nb = QPushButton(f"{icon}   {tr(key)}")
            nb.setObjectName("nav")
            nb.setCheckable(True)
            nb.setCursor(Qt.PointingHandCursor)
            if I18n.lang == "ar":
                nb.setStyleSheet("QPushButton#nav{text-align:right;} QPushButton#nav:checked{border-left:none; border-right:3px solid %s;}" % ACCENT)
            self.navs.addButton(nb, i)
            sl.addWidget(nb)
        sl.addStretch()
        self.side_info = QLabel("")
        self.side_info.setObjectName("muted")
        self.side_info.setWordWrap(True)
        sl.addWidget(self.side_info)
        body.addWidget(side)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.stack.addWidget(self._page_games())
        self.stack.addWidget(self._page_conflicts())
        self.stack.addWidget(self._page_shrink())
        self.stack.addWidget(self._page_menu())
        self.stack.addWidget(self._page_build())
        self.navs.idClicked.connect(self._nav)
        self.navs.button(0).setChecked(True)

    def _nav(self, i):
        self.stack.setCurrentIndex(i)
        if i == 2:
            self.refresh_shrink()
        if i == 3:
            self.preview.update()
        if i == 4:
            self.refresh_build()

    def _wrap(self, w):
        c = QWidget()
        l = QVBoxLayout(c)
        l.setContentsMargins(24, 20, 24, 20)
        l.setSpacing(14)
        l.addWidget(w) if w else None
        return c, l

    # ---------------- page: games ----------------
    def _page_games(self):
        pg, lay = self._wrap(None)
        lay.addWidget(page_title(tr("nav_games")))
        tb = QHBoxLayout()
        tb.addWidget(btn("＋  " + tr("add_iso"), self.add_isos, "primary"))
        tb.addWidget(btn("📁  " + tr("add_dir"), self.add_folder))
        tb.addSpacing(10)
        self.cb_auto = QCheckBox(tr("auto_meta"))
        self.cb_auto.setChecked(str(self.qs.value("auto_meta", "true")).lower() == "true")
        self.cb_auto.toggled.connect(lambda v: self.qs.setValue("auto_meta", "true" if v else "false"))
        tb.addWidget(self.cb_auto)
        tb.addWidget(btn("🌐  " + tr("fetch_all"), self.fetch_all, "ghost"))
        tb.addStretch()
        tb.addWidget(btn("▲", lambda: self.move_game(-1), tip=tr("up")))
        tb.addWidget(btn("▼", lambda: self.move_game(1), tip=tr("down")))
        tb.addWidget(btn("🗑  " + tr("remove"), self.remove_game))
        lay.addLayout(tb)

        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split, 1)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.list_stack = QStackedWidget()
        self.drop_lbl = QLabel("⤓\n\n" + tr("drop_hint"))
        self.drop_lbl.setAlignment(Qt.AlignCenter)
        self.drop_lbl.setStyleSheet(f"border:2px dashed {BORDER}; border-radius:16px; color:{MUTED}; font-size:15px;")
        self.glist = QListWidget()
        self.glist.setItemDelegate(GameDelegate(self))
        self.glist.setMouseTracking(True)
        self.glist.setDragDropMode(QAbstractItemView.InternalMove)
        self.glist.setSpacing(2)
        self.glist.model().rowsMoved.connect(self._rows_moved)
        self.glist.currentRowChanged.connect(self.show_game_detail)
        self.list_stack.addWidget(self.drop_lbl)
        self.list_stack.addWidget(self.glist)
        ll.addWidget(self.list_stack)
        split.addWidget(left)

        det, dl = card(spacing=10)
        self.detail = det
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeading)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.e_title = QLineEdit()
        self.e_title.setMaxLength(48)
        self.e_title.textEdited.connect(self._title_edited)
        self.e_title.setPlaceholderText(tr("ascii_note"))
        self.e_desc = QLineEdit()
        self.e_desc.setMaxLength(64)
        self.e_desc.textEdited.connect(self._desc_edited)
        form.addRow(tr("title"), self.e_title)
        form.addRow(tr("desc"), self.e_desc)
        dl.addLayout(form)

        row = QHBoxLayout()
        self.cover_lbl = QLabel()
        self.cover_lbl.setFixedSize(130, 155)
        self.cover_lbl.setStyleSheet(f"border-radius:8px; border:1px solid {BORDER};")
        row.addWidget(self.cover_lbl)
        cv = QVBoxLayout()
        cl = QLabel(tr("cover") + "  (130×155)")
        cl.setObjectName("muted")
        cv.addWidget(cl)
        cv.addWidget(btn("🖼  " + tr("choose"), self.choose_cover))
        cv.addWidget(btn(tr("clear"), self.clear_cover, "ghost"))
        cv.addStretch()
        row.addLayout(cv)
        info = QGridLayout()
        info.setVerticalSpacing(6)
        self.info_lbls = {}
        for r_, k in enumerate(("source", "elf", "serial", "size", "files", "vmode")):
            kl = QLabel(tr(k))
            kl.setObjectName("muted")
            vl = QLabel("—")
            vl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            vl.setWordWrap(True)
            info.addWidget(kl, r_, 0)
            info.addWidget(vl, r_, 1)
            self.info_lbls[k] = vl
        info.setColumnStretch(1, 1)
        row.addSpacing(10)
        row.addLayout(info, 1)
        dl.addLayout(row)

        h = QHBoxLayout()
        pl = QLabel(tr("paths_found"))
        pl.setObjectName("muted")
        h.addWidget(pl)
        h.addStretch()
        h.addWidget(btn("＋ " + tr("add_scan"), self.add_scan_file, "ghost"))
        dl.addLayout(h)
        self.paths_list = QListWidget()
        self.paths_list.setStyleSheet("font-family: Consolas, 'Courier New', monospace; font-size:12px;")
        self.paths_list.setLayoutDirection(Qt.LeftToRight)
        dl.addWidget(self.paths_list, 1)
        split.addWidget(det)
        split.setSizes([420, 640])
        return pg

    # ---------------- page: conflicts ----------------
    def _page_conflicts(self):
        pg, lay = self._wrap(None)
        lay.addWidget(page_title(tr("nav_conf")))
        tb = QHBoxLayout()
        tb.addWidget(btn("⚡  " + tr("analyze"), self.run_analyze, "primary"))
        tb.addWidget(btn("✎  " + tr("add_custom"), self.add_custom_patch))
        tb.addStretch()
        self.conf_summary = QLabel(tr("not_analyzed"))
        self.conf_summary.setObjectName("muted")
        tb.addWidget(self.conf_summary)
        lay.addLayout(tb)
        split = QSplitter(Qt.Vertical)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([tr("col_item"), tr("col_detail"), tr("col_level")])
        self.tree.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.setColumnWidth(0, 330)
        self.tree.itemChanged.connect(self._tree_changed)
        self.tree.itemDoubleClicked.connect(self._tree_dbl)
        split.addWidget(self.tree)
        wbox, wl = card(margins=12)
        wt = QLabel("⚠  " + tr("warnings"))
        wt.setStyleSheet("font-weight:700;")
        wl.addWidget(wt)
        self.warn_list = QListWidget()
        self.warn_list.setWordWrap(True)
        wl.addWidget(self.warn_list)
        split.addWidget(wbox)
        split.setSizes([520, 200])
        lay.addWidget(split, 1)
        return pg

    # ---------------- page: menu ----------------
    # ---------------- page: shrink ----------------
    def _page_shrink(self):
        pg, lay = self._wrap(None)
        lay.addWidget(page_title(tr("nav_shrink"), tr("shrink_intro")))
        tb = QHBoxLayout()
        tb.addWidget(btn("🔍  " + tr("scan_pad"), self.run_scan_padding, "primary"))
        tb.addWidget(btn(tr("select_all"), lambda: self._shrink_all(True), "ghost"))
        tb.addWidget(btn(tr("select_none"), lambda: self._shrink_all(False), "ghost"))
        tb.addStretch()
        lay.addLayout(tb)
        self.shrink_lbl = QLabel("")
        self.shrink_lbl.setStyleSheet(f"font-weight:700; color:{OK}; font-size:15px;")
        lay.addWidget(self.shrink_lbl)
        self.pad_tree = QTreeWidget()
        self.pad_tree.setColumnCount(3)
        self.pad_tree.setHeaderLabels([tr("col_file"), tr("col_size"), tr("col_note")])
        self.pad_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.pad_tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.pad_tree.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.pad_tree.itemChanged.connect(self._pad_changed)
        lay.addWidget(self.pad_tree, 1)
        return pg

    def refresh_shrink(self):
        t = self.pad_tree
        t.blockSignals(True)
        t.clear()
        total, nsel = 0, 0
        for g in self.games:
            sav = core.shrink_savings(g)
            total += sav
            nsel += len(g.shrink)
            top = QTreeWidgetItem([f"🎮  {g.title}", human(sav) if sav else "", ""])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            t.addTopLevelItem(top)
            if not g.padding_scanned:
                top.setText(2, tr("pad_not_scanned"))
                top.setForeground(2, QColor(MUTED))
                continue
            if not g.padding:
                top.setText(2, tr("pad_none"))
                top.setForeground(2, QColor(MUTED))
                continue
            for rel, (size, v) in sorted(g.padding.items(), key=lambda x: -x[1][0]):
                notes = [tr("pad_byte", f"{v:02X}")]
                ref = core.padding_referenced(g, rel)
                if ref:
                    notes.append(tr("pad_ref"))
                elif core.padding_name_hint(rel):
                    notes.append(tr("pad_hint"))
                it = QTreeWidgetItem([rel, human(size), "  ·  ".join(notes)])
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(0, Qt.Checked if rel in g.shrink else Qt.Unchecked)
                it.setData(0, Qt.UserRole, (g.uid, rel))
                it.setForeground(2, QColor(WARN if ref else MUTED))
                top.addChild(it)
            top.setExpanded(True)
        t.blockSignals(False)
        self.shrink_lbl.setText(tr("savings", human(total), nsel) if total else "")
        self.refresh_build()

    def _pad_changed(self, it, col):
        d = it.data(0, Qt.UserRole)
        if not d or col != 0:
            return
        g = self.game_by_uid(d[0])
        on = it.checkState(0) == Qt.Checked
        if on and d[1] not in g.shrink:
            g.shrink.append(d[1])
        elif not on and d[1] in g.shrink:
            g.shrink.remove(d[1])
        self.plan = None
        self.refresh_shrink()

    def _shrink_all(self, on):
        for g in self.games:
            g.shrink = list(g.padding) if on else []
        self.plan = None
        self.refresh_shrink()

    def run_scan_padding(self):
        if not self.games:
            QMessageBox.information(self, APP_NAME, tr("need_games"))
            return
        games = list(self.games)

        def job(progress, log):
            for g in games:
                core.scan_padding(g, lambda a, b, s: progress(a, b, f"{g.title} — {s}"))
                log(f"{g.title}: {len(g.padding)} padding files, {human(core.shrink_savings(g))}")
            return True

        def done(_r):
            self.plan = None
            self.refresh_shrink()

        self.run_task(tr("busy_pad"), job, done)

    def _page_menu(self):
        pg, lay = self._wrap(None)
        lay.addWidget(page_title(tr("nav_menu")))
        split = QSplitter(Qt.Horizontal)
        lay.addWidget(split, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}")
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 6, 0)
        ll.setSpacing(12)
        scroll.setWidget(left)

        # --- launcher type
        c0, l0 = card()
        f0 = QFormLayout()
        self.c_ltype = QComboBox()
        self.c_ltype.addItem("✨ " + tr("crl_name"), "crl")
        self.c_ltype.addItem(tr("ml_name"), "multiload")
        self.c_ltype.currentIndexChanged.connect(self._ltype_changed)
        f0.addRow(tr("launcher_type"), self.c_ltype)
        l0.addLayout(f0)
        self.ltype_note = QLabel("")
        self.ltype_note.setWordWrap(True)
        l0.addWidget(self.ltype_note)
        ll.addWidget(c0)

        # --- Cruyfford launcher options
        self.crl_card, lc = card()
        fc = QFormLayout()
        fc.setVerticalSpacing(10)
        self.c_layout = QComboBox()
        for key in ("carousel", "grid", "list"):
            self.c_layout.addItem(tr("lay_" + key), key)
        self.c_layout.currentIndexChanged.connect(lambda _i: self._set("layout", self.c_layout.currentData()))
        fc.addRow(tr("layout"), self.c_layout)
        self.e_header = QLineEdit()
        self.e_header.setMaxLength(40)
        self.e_header.setPlaceholderText(tr("header_ph"))
        self.e_header.textEdited.connect(lambda t: self._set("header", t))
        fc.addRow(tr("header"), self.e_header)
        cr = QHBoxLayout()
        self.b_accent = btn("", self.choose_accent)
        self.b_accent.setFixedWidth(120)
        cr.addWidget(self.b_accent)
        self.cb_rtl = QCheckBox(tr("rtl"))
        self.cb_rtl.toggled.connect(lambda v: self._set("rtl", bool(v)))
        cr.addWidget(self.cb_rtl)
        cr.addStretch()
        fc.addRow(tr("accent"), cr)
        self.c_hint = QComboBox()
        self.c_hint.addItem("العربية", "ar")
        self.c_hint.addItem("English", "en")
        self.c_hint.currentIndexChanged.connect(lambda _i: self._set("hint_lang", self.c_hint.currentData()))
        fc.addRow(tr("ui_lang"), self.c_hint)
        mr = QHBoxLayout()
        self.e_music = QLineEdit()
        self.e_music.setReadOnly(True)
        self.e_music.setPlaceholderText(tr("no_music"))
        mr.addWidget(self.e_music, 1)
        mr.addWidget(btn("🎵 " + tr("choose"), self.choose_music))
        mr.addWidget(btn(tr("clear"), lambda: self._set("music", ""), "ghost"))
        fc.addRow(tr("music"), mr)
        vr = QHBoxLayout()
        self.s_vol = QSlider(Qt.Horizontal)
        self.s_vol.setRange(0, 100)
        self.vol_lbl = QLabel("")
        self.s_vol.valueChanged.connect(self._vol_changed)
        vr.addWidget(self.s_vol, 1)
        vr.addWidget(self.vol_lbl)
        fc.addRow(tr("music_vol"), vr)
        lc.addLayout(fc)
        mnote = QLabel(tr("music_note"))
        mnote.setObjectName("muted")
        mnote.setWordWrap(True)
        lc.addWidget(mnote)
        ll.addWidget(self.crl_card)

        # --- Multiload options
        self.ml_card, l1 = card()
        f = QFormLayout()
        f.setVerticalSpacing(10)
        lr = QHBoxLayout()
        self.e_loader = QLineEdit()
        self.e_loader.setReadOnly(True)
        lr.addWidget(self.e_loader, 1)
        lr.addWidget(btn(tr("choose"), self.choose_loader))
        f.addRow(tr("loader"), lr)
        self.e_loader_name = QLineEdit()
        self.e_loader_name.setMaxLength(12)
        self.e_loader_name.textEdited.connect(self._loader_name_edited)
        f.addRow(tr("loader_name"), self.e_loader_name)
        l1.addLayout(f)
        l1.addWidget(btn("⇪  " + tr("import_comp"), self.import_comp))
        ll.addWidget(self.ml_card)

        # --- common
        cc, lcc = card()
        fcc = QFormLayout()
        fcc.setVerticalSpacing(10)
        self.c_vmode = QComboBox()
        self.c_vmode.addItems(["NTSC", "PAL"])
        self.c_vmode.currentTextChanged.connect(lambda t: setattr(self.settings, "vmode", t))
        fcc.addRow(tr("vmode"), self.c_vmode)
        br = QHBoxLayout()
        self.e_bg = QLineEdit()
        self.e_bg.setReadOnly(True)
        br.addWidget(self.e_bg, 1)
        br.addWidget(btn(tr("choose"), self.choose_bg))
        br.addWidget(btn(tr("clear"), self.clear_bg, "ghost"))
        fcc.addRow(tr("background"), br)
        lcc.addLayout(fcc)
        ll.addWidget(cc)

        # --- tools
        c2, l2 = card()
        th = QHBoxLayout()
        tl = QLabel(tr("tools"))
        tl.setStyleSheet("font-weight:700;")
        th.addWidget(tl)
        th.addStretch()
        th.addWidget(btn(tr("add_launchelf"), lambda: self.add_builtin_tool("LaunchELF", "BOOT.ELF"), "ghost"))
        th.addWidget(btn(tr("add_hdtv"), lambda: self.add_builtin_tool("HDTV", "HDTV.ELF"), "ghost"))
        th.addWidget(btn("＋ " + tr("add_tool"), self.add_tool))
        l2.addLayout(th)
        self.tool_list = QListWidget()
        self.tool_list.setMinimumHeight(110)
        self.tool_list.currentRowChanged.connect(self.show_tool)
        l2.addWidget(self.tool_list, 1)
        tf = QFormLayout()
        self.t_title = QLineEdit()
        self.t_title.textEdited.connect(lambda s: self._tool_set("title", s))
        self.t_desc = QLineEdit()
        self.t_desc.textEdited.connect(lambda s: self._tool_set("description", s))
        self.t_target = QLineEdit()
        self.t_target.setMaxLength(12)
        self.t_target.textEdited.connect(lambda s: self._tool_set("target", s.upper()))
        tf.addRow(tr("title"), self.t_title)
        tf.addRow(tr("desc"), self.t_desc)
        tf.addRow(tr("target"), self.t_target)
        l2.addLayout(tf)
        tb2 = QHBoxLayout()
        tb2.addWidget(btn("🖼  " + tr("cover"), self.choose_tool_cover))
        tb2.addStretch()
        tb2.addWidget(btn("🗑  " + tr("remove"), self.remove_tool))
        l2.addLayout(tb2)
        ll.addWidget(c2)
        ll.addStretch()
        split.addWidget(scroll)

        c3, l3 = card()
        pt = QLabel(tr("preview"))
        pt.setObjectName("muted")
        l3.addWidget(pt)
        self.preview = MenuPreview(self)
        l3.addWidget(self.preview, 1)
        nav = QHBoxLayout()
        nav.addStretch()
        nav.addWidget(btn("◀", lambda: self.preview.step(-1)))
        nav.addWidget(btn("▶", lambda: self.preview.step(1)))
        nav.addStretch()
        l3.addLayout(nav)
        split.addWidget(c3)
        split.setSizes([520, 600])
        return pg

    def _set(self, attr, val):
        setattr(self.settings, attr, val)
        if attr == "music":
            self.e_music.setText(val)
        self.preview.update()

    def _vol_changed(self, v):
        self.settings.music_volume = int(v)
        self.vol_lbl.setText(f"{v}%")

    def _ltype_changed(self, _i):
        self.settings.launcher_type = self.c_ltype.currentData()
        self._update_ltype_ui()
        self.invalidate()
        self.preview.update()
        if hasattr(self, "e_title"):
            self._title_edited(self.e_title.text(), touch=False)

    def _update_ltype_ui(self):
        t = self.settings.launcher_type
        self.crl_card.setVisible(t == "crl")
        self.ml_card.setVisible(t == "multiload")
        if t == "crl":
            if launcher.launcher_available():
                self.ltype_note.setText("✓ " + tr("crl_note"))
                self.ltype_note.setStyleSheet(f"color:{OK};")
            else:
                self.ltype_note.setText("⚠ " + tr("crl_missing"))
                self.ltype_note.setStyleSheet(f"color:{WARN};")
        else:
            self.ltype_note.setText(tr("ml_note"))
            self.ltype_note.setStyleSheet(f"color:{MUTED};")

    def choose_accent(self):
        c = QColorDialog.getColor(QColor("#" + self.settings.accent), self, tr("accent"))
        if c.isValid():
            self.settings.accent = c.name()[1:].upper()
            self._accent_btn()
            self.preview.update()

    def _accent_btn(self):
        a = "#" + self.settings.accent
        self.b_accent.setText(a.upper())
        self.b_accent.setStyleSheet(f"background:{a}; color:white; font-weight:700; border:none;")

    def choose_music(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("music"), self.last_dir("musicdir"),
                                           "Audio (*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.opus);;All (*)")
        if not f:
            return
        self.qs.setValue("musicdir", os.path.dirname(f))
        if not f.lower().endswith(".wav") and not launcher.find_ffmpeg():
            QMessageBox.warning(self, tr("err"), tr("e_music_need_ffmpeg"))
        self._set("music", f)

    # ---------------- page: build ----------------
    def _page_build(self):
        pg, lay = self._wrap(None)
        lay.addWidget(page_title(tr("nav_build")))
        c, l = card()
        f = QFormLayout()
        f.setVerticalSpacing(12)
        self.e_vol = QLineEdit()
        self.e_vol.setMaxLength(32)
        self.e_vol.textEdited.connect(lambda s: setattr(self.settings, "volume", s))
        f.addRow(tr("volume"), self.e_vol)
        orow = QHBoxLayout()
        self.e_out = QLineEdit()
        self.e_out.textEdited.connect(lambda s: setattr(self.settings, "output", s))
        orow.addWidget(self.e_out, 1)
        orow.addWidget(btn(tr("choose"), self.choose_output))
        f.addRow(tr("output"), orow)
        l.addLayout(f)
        self.size_lbl = QLabel("")
        self.size_lbl.setStyleSheet("font-weight:600;")
        l.addWidget(self.size_lbl)
        self.sizebar = SizeBar()
        l.addWidget(self.sizebar)
        br = QHBoxLayout()
        br.addStretch()
        self.build_btn = btn("💿  " + tr("build"), self.run_build, "primary")
        self.build_btn.setProperty("class", "big")
        self.build_btn.setStyleSheet("font-size:16px; padding:14px 34px;")
        br.addWidget(self.build_btn)
        br.addStretch()
        l.addLayout(br)
        lay.addWidget(c)
        c2, l2 = card(margins=12)
        lt = QLabel(tr("log"))
        lt.setObjectName("muted")
        l2.addWidget(lt)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setLayoutDirection(Qt.LeftToRight)
        self.log_box.setStyleSheet("font-family: Consolas, monospace; font-size:12px;")
        l2.addWidget(self.log_box)
        lay.addWidget(c2, 1)
        return pg

    # ======================================================================
    # Refresh
    # ======================================================================
    def refresh_all(self):
        self.refresh_games()
        self.refresh_conflicts()
        self.refresh_shrink()
        self.refresh_menu()
        self.refresh_build()
        self.log_box.setPlainText(self.logtxt)

    def refresh_games(self, keep_row=None):
        row = self.glist.currentRow() if keep_row is None else keep_row
        self.glist.blockSignals(True)
        self.glist.clear()
        for g in self.games:
            it = QListWidgetItem()
            it.setData(Qt.UserRole, g.uid)
            it.setFlags(it.flags() | Qt.ItemIsDragEnabled)
            self.glist.addItem(it)
        self.glist.blockSignals(False)
        self.list_stack.setCurrentIndex(1 if self.games else 0)
        if self.games:
            self.glist.setCurrentRow(max(0, min(row, len(self.games) - 1)))
        self.show_game_detail(self.glist.currentRow())
        total = core.unique_size(self.games)
        self.side_info.setText(tr("count_games", len(self.games)) + f"\n{human(total)}")

    def current_game(self):
        r = self.glist.currentRow()
        return self.games[r] if 0 <= r < len(self.games) else None

    def show_game_detail(self, _row):
        g = self.current_game()
        self.detail.setEnabled(g is not None)
        if not g:
            for w in (self.e_title, self.e_desc):
                w.setText("")
            self.cover_lbl.clear()
            self.paths_list.clear()
            for v in self.info_lbls.values():
                v.setText("—")
            return
        self.e_title.setText(g.title)
        self.e_desc.setText(g.description)
        self.cover_lbl.setPixmap(cover_pixmap(g.cover, g.title, g.uid))
        self.info_lbls["source"].setText(g.source)
        self.info_lbls["elf"].setText(g.elf)
        self.info_lbls["serial"].setText(g.serial or "—")
        self.info_lbls["size"].setText(human(g.total_size))
        self.info_lbls["files"].setText(str(len(g.files)))
        self.info_lbls["vmode"].setText(g.vmode)
        self.paths_list.clear()
        seen = set()
        for r in g.refs:
            k = (r.file, r.text)
            if k in seen:
                continue
            seen.add(k)
            self.paths_list.addItem(f"{r.file:<14} 0x{r.offset:07X}   {r.text}")
        if not g.refs:
            it = QListWidgetItem("— " + tr("w_no_refs"))
            it.setForeground(QColor(WARN))
            self.paths_list.addItem(it)

    def refresh_conflicts(self):
        self.tree.blockSignals(True)
        self.tree.clear()
        self.warn_list.clear()
        if not self.plan:
            self.conf_summary.setText(tr("not_analyzed"))
            self.tree.blockSignals(False)
            self.glist.viewport().update()
            return
        p = self.plan
        n_ren = sum(len(v) for v in p.renames.values())
        n_pat = sum(1 for v in p.patches.values() for x in v if x.enabled)
        self.conf_summary.setText(tr("summary", n_ren, n_pat, len(p.warnings)))
        lvl_col = {"high": OK, "med": ACCENT2, "low": WARN, "custom": ACCENT}
        for g in self.games:
            top = QTreeWidgetItem([f"🎮  {g.title}", g.elf, ""])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            st = self.game_status(g)
            top.setForeground(2, QColor({"ok": OK, "warn": WARN, "error": ERR}.get(st, MUTED)))
            top.setText(2, {"ok": "●", "warn": "▲", "error": "✖"}.get(st, ""))
            self.tree.addTopLevelItem(top)
            ren = p.renames.get(g.uid, {})
            pats = p.patches.get(g.uid, [])
            shared = [t for t, uids in p.shared.items() if g.uid in uids]
            if not ren and not pats:
                QTreeWidgetItem(top, ["   " + tr("no_changes"), "", ""]).setForeground(0, QColor(OK))
            if ren:
                rn = QTreeWidgetItem(top, ["✎  " + tr("renames"), "", ""])
                for old, new in ren.items():
                    it = QTreeWidgetItem(rn, [f"{old}  →  {new}", tr("edit_rename", old, len(old)), ""])
                    it.setData(0, Qt.UserRole, ("rename", g.uid, old))
                    it.setForeground(0, QColor(ACCENT2))
            if pats:
                pn = QTreeWidgetItem(top, ["⌁  " + tr("patches") + f" ({len(pats)})", "", ""])
                for x in pats:
                    it = QTreeWidgetItem(pn, [f"{x.file} @0x{x.offset:X}", x.context,
                                              tr("lvl_" + x.level)])
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(0, Qt.Checked if x.enabled else Qt.Unchecked)
                    it.setData(0, Qt.UserRole, ("patch", g.uid, x.key + ("#c" if x.level == "custom" else "")))
                    it.setForeground(2, QColor(lvl_col.get(x.level, TEXT)))
                    it.setToolTip(1, x.context)
            if shared:
                QTreeWidgetItem(top, ["⇋  " + tr("shared"), ", ".join(shared), ""]).setForeground(0, QColor(MUTED))
            top.setExpanded(True)
            for i in range(top.childCount()):
                top.child(i).setExpanded(True)
        for w in p.warnings:
            g = self.game_by_uid(w.uid)
            ic = {"error": "✖", "warn": "▲", "info": "ℹ"}[w.level]
            it = QListWidgetItem(f"{ic}  [{g.title if g else '-'}]  " + tr("w_" + w.code, w.arg))
            it.setForeground(QColor({"error": ERR, "warn": WARN, "info": MUTED}[w.level]))
            self.warn_list.addItem(it)
        self.tree.blockSignals(False)
        self.glist.viewport().update()

    def refresh_menu(self):
        st = self.settings
        for w in (self.c_ltype, self.c_layout, self.c_hint, self.cb_rtl, self.s_vol):
            w.blockSignals(True)
        self.c_ltype.setCurrentIndex(0 if st.launcher_type == "crl" else 1)
        self.c_layout.setCurrentIndex(max(0, self.c_layout.findData(st.layout)))
        self.c_hint.setCurrentIndex(max(0, self.c_hint.findData(st.hint_lang)))
        self.cb_rtl.setChecked(bool(st.rtl))
        self.s_vol.setValue(int(st.music_volume))
        for w in (self.c_ltype, self.c_layout, self.c_hint, self.cb_rtl, self.s_vol):
            w.blockSignals(False)
        self.vol_lbl.setText(f"{st.music_volume}%")
        self.e_header.setText(st.header)
        self.e_music.setText(st.music)
        self._accent_btn()
        self._update_ltype_ui()
        self.e_loader.setText(self.settings.loader)
        self.e_loader_name.setText(self.settings.loader_name)
        self.c_vmode.blockSignals(True)
        self.c_vmode.setCurrentText(self.settings.vmode)
        self.c_vmode.blockSignals(False)
        self.e_bg.setText(self.settings.background)
        r = self.tool_list.currentRow()
        self.tool_list.blockSignals(True)
        self.tool_list.clear()
        for e in self.extras:
            it = QListWidgetItem(QIcon(cover_pixmap(e.cover, e.title, e.uid)), f"{e.title}    ({e.target})")
            self.tool_list.addItem(it)
        self.tool_list.setIconSize(QSize(26, 31))
        self.tool_list.blockSignals(False)
        if self.extras:
            self.tool_list.setCurrentRow(max(0, min(r, len(self.extras) - 1)))
        self.show_tool(self.tool_list.currentRow())
        self.preview.update()

    def refresh_build(self):
        self.e_vol.setText(self.settings.volume)
        self.e_out.setText(self.settings.output)
        est = self.plan.total_size if self.plan else sum(g.total_size - core.shrink_savings(g) for g in self.games)
        est += sum(os.path.getsize(e.source) for e in self.extras if os.path.isfile(e.source))
        self.sizebar.set_value(est)
        fit = tr("fits_dvd5") if est <= core.DVD5 else (tr("fits_dvd9") if est <= core.DVD9 else tr("too_big"))
        self.size_lbl.setText(tr("size_label", human(est)) + "   —   " + fit)

    # ======================================================================
    # Tasks
    # ======================================================================
    def run_task(self, title, fn, done):
        self._busy = BusyDialog(self, title)
        w = Worker(fn)
        self._worker = w
        w.progress.connect(self._busy.set_progress)
        w.log.connect(self.append_log)

        def ok(res):
            self._busy.accept()
            done(res)

        def fail(msg):
            self._busy.accept()
            QMessageBox.critical(self, tr("err"), self.translate_error(msg))

        w.finished_ok.connect(ok)
        w.failed.connect(fail)
        w.start()
        self._busy.exec()

    def translate_error(self, msg):
        if msg == "music:need_ffmpeg":
            return tr("e_music_need_ffmpeg")
        code, _, arg = msg.partition(":")
        key = "e_" + code
        if key in T:
            return tr(key, arg)
        return msg

    def append_log(self, s):
        self.logtxt += s + "\n"
        self.log_box.appendPlainText(s)

    # ---------------- games ----------------
    def last_dir(self, key="dir"):
        return self.qs.value(key, os.path.expanduser("~"))

    def add_isos(self):
        files, _ = QFileDialog.getOpenFileNames(self, tr("add_iso"), self.last_dir(),
                                                "PS2 ISO (*.iso *.ISO);;All (*)")
        if files:
            self.qs.setValue("dir", os.path.dirname(files[0]))
            self.load_paths(files)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, tr("add_dir"), self.last_dir())
        if d:
            self.qs.setValue("dir", d)
            self.load_paths([d])

    def load_paths(self, paths):
        auto = self.cb_auto.isChecked()

        def job(progress, log):
            out, errs = [], []
            for i, p in enumerate(paths):
                try:
                    progress(0, 0, os.path.basename(p))
                    gs = core.load_games(p, lambda a, b, s: progress(a, b, f"{os.path.basename(p)} — {s}"),
                                         os.path.join(self.appdata, "covers_import"))
                    if len(gs) > 1 or gs[0].from_compilation:
                        log(f"{os.path.basename(p)}: " + tr("comp_split", len(gs)))
                    for g in gs:
                        out.append(g)
                        log(f"+ {g.title}  [{g.elf}]  {human(g.total_size)}  ({p})")
                except Exception as e:  # noqa
                    errs.append((p, str(e)))
            if auto and out:
                log(tr("busy_fetch"))
                for i, g in enumerate(out):
                    progress(i, len(out), tr("fetching", f"{g.serial or g.elf}"))
                    core.auto_meta(g, self.meta, log)
            return out, errs

        def done(res):
            out, errs = res
            _cover_cache.clear()
            self.games.extend(out)
            self.invalidate()
            self.refresh_games(len(self.games) - 1)
            self.refresh_build()
            self.preview.update()
            if errs:
                QMessageBox.warning(self, tr("err"), "\n\n".join(
                    f"{os.path.basename(p)}:\n{self.translate_error(m)}" for p, m in errs))

        self.run_task(tr("busy_load"), job, done)

    def fetch_all(self):
        if not self.games:
            return
        games = list(self.games)

        def job(progress, log):
            log(tr("busy_fetch"))
            c = t = 0
            for i, g in enumerate(games):
                progress(i, len(games), tr("fetching", g.serial or g.elf))
                a, b = core.auto_meta(g, self.meta, log)
                c += a
                t += b
            return c, t

        def done(r):
            c, t = r
            _cover_cache.clear()
            self.refresh_games()
            self.refresh_menu()
            msg = tr("fetch_result", c, t, len(games))
            if not c and not t:
                msg += "\n" + tr("fetch_none")
            QMessageBox.information(self, tr("done"), msg)

        self.run_task(tr("busy_fetch"), job, done)

    def remove_game(self):
        r = self.glist.currentRow()
        if 0 <= r < len(self.games):
            g = self.games.pop(r)
            if g.handle:
                g.handle.close()
            self.invalidate()
            self.refresh_games(r)
            self.refresh_build()
            self.preview.update()

    def move_game(self, d):
        r = self.glist.currentRow()
        n = r + d
        if 0 <= r < len(self.games) and 0 <= n < len(self.games):
            self.games[r], self.games[n] = self.games[n], self.games[r]
            self.refresh_games(n)
            self.preview.update()

    def _rows_moved(self, *_):
        order = [self.glist.item(i).data(Qt.UserRole) for i in range(self.glist.count())]
        self.games.sort(key=lambda g: order.index(g.uid))
        self.glist.viewport().update()
        self.preview.update()

    def _title_edited(self, s, touch=True):
        g = self.current_game()
        if g:
            if touch:
                g.title = s
            bad = self.settings.launcher_type != "crl" and core.ascii_clean(s) != s.strip()
            self.e_title.setStyleSheet(f"border-color:{WARN};" if bad else "")
            self.e_title.setToolTip(tr("unsaved_title") if bad else "")
            self.e_title.setPlaceholderText("" if self.settings.launcher_type == "crl" else tr("ascii_note"))
            _cover_cache.clear()
            self.cover_lbl.setPixmap(cover_pixmap(g.cover, g.title, g.uid))
            self.glist.viewport().update()
            self.preview.update()

    def _desc_edited(self, s):
        g = self.current_game()
        if g:
            g.description = s

    def choose_cover(self):
        g = self.current_game()
        if not g:
            return
        f, _ = QFileDialog.getOpenFileName(self, tr("cover"), self.last_dir("imgdir"),
                                           "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if f:
            self.qs.setValue("imgdir", os.path.dirname(f))
            g.cover = f
            self.cover_lbl.setPixmap(cover_pixmap(g.cover, g.title, g.uid))
            self.glist.viewport().update()
            self.preview.update()

    def clear_cover(self):
        g = self.current_game()
        if g:
            g.cover = ""
            self.cover_lbl.setPixmap(cover_pixmap("", g.title, g.uid))
            self.glist.viewport().update()
            self.preview.update()

    def add_scan_file(self):
        g = self.current_game()
        if not g:
            return
        cands = sorted(r for r, f in g.files.items() if f.size <= core.SCAN_MAX and r not in g.scan_targets())
        if not cands:
            return
        item, ok = QInputDialog.getItem(self, tr("add_scan"), tr("choose_file"), cands, 0, False)
        if ok and item:
            g.extra_scan.append(item)
            core.rescan(g)
            self.invalidate()
            self.show_game_detail(self.glist.currentRow())

    # ---------------- conflicts ----------------
    def run_analyze(self, then=None):
        if not self.games:
            QMessageBox.information(self, APP_NAME, tr("need_games"))
            return

        def job(progress, log):
            return core.analyze(self.games, self.settings, self.extras, progress)

        def done(plan):
            self.plan = plan
            self.refresh_conflicts()
            self.refresh_build()
            if then:
                then()

        self.run_task(tr("busy_analyze"), job, done)

    def _tree_changed(self, it, col):
        d = it.data(0, Qt.UserRole)
        if not d or d[0] != "patch" or col != 0:
            return
        g = self.game_by_uid(d[1])
        on = it.checkState(0) == Qt.Checked
        g.patch_toggles[d[2]] = on
        for x in self.plan.patches.get(g.uid, []):
            if x.key + ("#c" if x.level == "custom" else "") == d[2]:
                x.enabled = on
        n_pat = sum(1 for v in self.plan.patches.values() for x in v if x.enabled)
        n_ren = sum(len(v) for v in self.plan.renames.values())
        self.conf_summary.setText(tr("summary", n_ren, n_pat, len(self.plan.warnings)))

    def _tree_dbl(self, it, _col):
        d = it.data(0, Qt.UserRole)
        if not d or d[0] != "rename":
            return
        g = self.game_by_uid(d[1])
        old = d[2]
        cur = self.plan.renames[g.uid][old]
        new, ok = QInputDialog.getText(self, tr("renames"), tr("edit_rename", old, len(old)), text=cur)
        if not ok:
            return
        new = new.strip().upper()
        if len(new) != len(old) or not core.valid_d1(new) or new == old:
            QMessageBox.warning(self, tr("err"), tr("bad_rename"))
            return
        g.rename_overrides[old] = new
        self.run_analyze()

    def add_custom_patch(self):
        if not self.games:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(tr("custom_title"))
        dlg.setMinimumWidth(460)
        f = QFormLayout(dlg)
        cb = QComboBox()
        cb.addItems([g.title for g in self.games])
        if self.current_game():
            cb.setCurrentIndex(self.glist.currentRow())
        fe, re_ = QLineEdit(), QLineEdit()
        for w in (fe, re_):
            w.setLayoutDirection(Qt.LeftToRight)
        f.addRow(tr("game"), cb)
        f.addRow(tr("find"), fe)
        f.addRow(tr("replace"), re_)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        f.addRow(bb)
        if dlg.exec() != QDialog.Accepted:
            return
        a, b = fe.text(), re_.text()
        if not a or len(a) != len(b):
            QMessageBox.warning(self, tr("err"), tr("same_len"))
            return
        self.games[cb.currentIndex()].custom_patches.append((a, b))
        self.run_analyze()

    # ---------------- menu ----------------
    def choose_loader(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("loader"), self.last_dir(), "ELF (*)")
        if f:
            self.settings.loader = f
            name = os.path.basename(f).upper()
            if core.valid_83(name):
                self.settings.loader_name = name
            self.invalidate()
            self.refresh_menu()

    def _loader_name_edited(self, s):
        s = s.upper()
        ok = core.valid_83(s)
        self.e_loader_name.setStyleSheet("" if ok else f"border-color:{ERR};")
        if ok:
            self.settings.loader_name = s
            self.invalidate()

    def choose_bg(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("background"), self.last_dir("imgdir"),
                                           "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if f:
            self.settings.background = f
            self.refresh_menu()

    def clear_bg(self):
        self.settings.background = ""
        self.refresh_menu()

    def _unique_target(self, name):
        used = {e.target.upper() for e in self.extras} | core.RESERVED_FIXED | {self.settings.loader_name.upper()}
        for g in self.games:
            used |= set(g.tops())
        name = name.upper()
        if not core.valid_83(name):
            stem = "".join(c for c in os.path.splitext(name)[0] if c.isalnum() or c == "_")[:8] or "TOOL"
            name = stem + ".ELF"
        if name in used:
            name = core.gen_rename(name, used)
        return name

    def add_tool(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("add_tool"), self.last_dir(), "ELF (*.elf *.ELF);;All (*)")
        if f:
            t = os.path.splitext(os.path.basename(f))[0]
            self.extras.append(core.Extra(f, t, self._unique_target(os.path.basename(f))))
            self.invalidate()
            self.refresh_menu()
            self.tool_list.setCurrentRow(len(self.extras) - 1)

    def add_builtin_tool(self, base, target):
        elf = os.path.join(resource_dir(), "tools", ("LaunchELF" if base == "LaunchELF" else "HDTV") + ".ELF")
        img = os.path.join(resource_dir(), "tools", ("LaunchELF" if base == "LaunchELF" else "HDTV") + ".JPG")
        if not os.path.isfile(elf):
            return
        title = "LaunchELF" if base == "LaunchELF" else "HDTV PLAYER"
        desc = "" if base == "LaunchELF" else "HDTV for 480P-1080P"
        self.extras.append(core.Extra(elf, title, self._unique_target(target), desc,
                                      img if os.path.isfile(img) else ""))
        self.invalidate()
        self.refresh_menu()

    def current_tool(self):
        r = self.tool_list.currentRow()
        return self.extras[r] if 0 <= r < len(self.extras) else None

    def show_tool(self, _r):
        e = self.current_tool()
        for w in (self.t_title, self.t_desc, self.t_target):
            w.setEnabled(e is not None)
        self.t_title.setText(e.title if e else "")
        self.t_desc.setText(e.description if e else "")
        self.t_target.setText(e.target if e else "")

    def _tool_set(self, attr, val):
        e = self.current_tool()
        if not e:
            return
        if attr == "target":
            ok = core.valid_83(val)
            self.t_target.setStyleSheet("" if ok else f"border-color:{ERR};")
            if not ok:
                return
            self.invalidate()
        setattr(e, attr, val)
        it = self.tool_list.currentItem()
        if it:
            it.setText(f"{e.title}    ({e.target})")
        if attr == "title":
            _cover_cache.clear()
            self.preview.update()

    def choose_tool_cover(self):
        e = self.current_tool()
        if not e:
            return
        f, _ = QFileDialog.getOpenFileName(self, tr("cover"), self.last_dir("imgdir"),
                                           "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if f:
            e.cover = f
            self.refresh_menu()

    def remove_tool(self):
        r = self.tool_list.currentRow()
        if 0 <= r < len(self.extras):
            self.extras.pop(r)
            self.invalidate()
            self.refresh_menu()

    def import_comp(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("import_comp"), self.last_dir(),
                                           "ISO / SYSTEM.CNF (*.iso *.ISO SYSTEM.CNF);;All (*)")
        if not f:
            return
        src = os.path.dirname(f) if os.path.basename(f).upper() == "SYSTEM.CNF" else f
        wd = os.path.join(self.workdir, "import_" + os.urandom(3).hex())

        def job(progress, log):
            res = core.import_compilation(src, wd)
            tools = []
            for it in res["items"]:
                if it["size"] < 1024 * 1024:   # small ELFs = tools (LaunchELF, HDTV…)
                    elf = res["_dump"](it["elf_rel"])
                    img = res["_dump"](it["image_rel"]) if it["image_rel"] else ""
                    tools.append(core.Extra(elf, it["title"] or it["elf_name"], it["elf_name"],
                                            it["desc"], img))
            src_game = res.get("_src")
            if src_game and src_game.handle:
                src_game.handle.close()
            return res, tools

        def done(r):
            res, tools = r
            self.settings.loader = res["loader"]
            self.settings.loader_name = res["loader_name"]
            if res["background"]:
                self.settings.background = res["background"]
            have = {e.target.upper() for e in self.extras}
            for t in tools:
                if t.target.upper() not in have:
                    self.extras.append(t)
            self.invalidate()
            self.refresh_menu()
            QMessageBox.information(self, tr("done"), tr("imported", len(tools)))

        self.run_task(tr("busy_import"), job, done)

    # ---------------- build ----------------
    def choose_output(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("output"),
                                           os.path.join(self.last_dir("outdir"), (self.settings.volume or "PS2_MULTI") + ".iso"),
                                           "ISO (*.iso)")
        if f:
            if not f.lower().endswith(".iso"):
                f += ".iso"
            self.qs.setValue("outdir", os.path.dirname(f))
            self.settings.output = f
            self.e_out.setText(f)

    def run_build(self):
        if not self.games:
            QMessageBox.information(self, APP_NAME, tr("need_games"))
            return
        if not self.settings.loader or not os.path.isfile(self.settings.loader):
            QMessageBox.warning(self, tr("err"), tr("need_loader"))
            self.navs.button(3).click()
            return
        if not self.settings.output:
            self.choose_output()
            if not self.settings.output:
                return
        self.run_analyze(then=self._build_after_analyze)

    def _build_after_analyze(self):
        errs = [w for w in self.plan.warnings if w.level == "error"]
        if errs:
            if QMessageBox.question(self, APP_NAME, tr("has_errors", len(errs))) != QMessageBox.Yes:
                self.navs.button(1).click()
                return
        out = self.settings.output

        def job(progress, log):
            log("—" * 40)
            log(f"Build → {out}")
            for g in self.games:
                log(f"  {g.title}: ELF {core.final_elf_name(self.plan, g)}  renames={self.plan.renames.get(g.uid)}")
            core.build_iso(self.games, self.extras, self.settings, self.plan, out, progress, log)
            return out

        def done(o):
            self.refresh_build()
            QMessageBox.information(self, tr("done"), tr("built_ok", o))

        self.navs.button(4).click()
        self.run_task(tr("busy_build"), job, done)

    # ---------------- project ----------------
    def save_project(self):
        f, _ = QFileDialog.getSaveFileName(self, tr("save_proj"), self.last_dir("projdir"), tr("project_filter"))
        if f:
            if not f.endswith(".ps2multi"):
                f += ".ps2multi"
            self.qs.setValue("projdir", os.path.dirname(f))
            core.save_project(f, self.games, self.extras, self.settings)

    def open_project(self):
        f, _ = QFileDialog.getOpenFileName(self, tr("open_proj"), self.last_dir("projdir"), tr("project_filter"))
        if not f:
            return
        data = core.load_project_data(f)

        def job(progress, log):
            gs, errs = [], []
            for d in data.get("games", []):
                try:
                    gs.append(core.restore_game(d, progress, os.path.join(self.appdata, "covers_import")))
                except Exception as e:  # noqa
                    errs.append((d.get("source", "?"), str(e)))
            return gs, errs

        def done(r):
            gs, errs = r
            for g in self.games:
                if g.handle:
                    g.handle.close()
            self.games = gs
            self.extras = [core.Extra(**e) for e in data.get("extras", [])]
            st = core.Settings()
            for k, v in data.get("settings", {}).items():
                setattr(st, k, v)
            self.settings = st
            self.plan = None
            _cover_cache.clear()
            self.refresh_all()
            if errs:
                QMessageBox.warning(self, tr("err"), "\n".join(f"{p}: {self.translate_error(m)}" for p, m in errs))

        self.run_task(tr("busy_load"), job, done)

    # ---------------- language / dnd ----------------
    def toggle_lang(self):
        I18n.lang = "en" if I18n.lang == "ar" else "ar"
        self.qs.setValue("lang", I18n.lang)
        w = MainWindow((self.games, self.extras, self.settings, self.plan, self.logtxt))
        w.setGeometry(self.geometry())
        w.show()
        QApplication.instance()._win = w
        self.close()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.navs.button(0).click()
            self.load_paths(paths)


def main():
    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    I18n.lang = QSettings("Cruyfford", "PS2MultiStudio").value("lang", "ar")
    app._win = MainWindow()
    app._win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
