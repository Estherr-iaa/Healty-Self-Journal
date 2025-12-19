import sys
import os
import json
import sqlite3
import cv2
from functools import partial
from datetime import datetime, date, time
from PyQt6.QtWidgets import (
    QApplication, QWidget, QLabel, QLineEdit, QPushButton,
    QVBoxLayout, QHBoxLayout, QMessageBox, QDialog,
    QMainWindow, QScrollArea, QFrame, QListWidget, QListWidgetItem,
    QGridLayout, QSizePolicy, QSpacerItem, QTextEdit, QLayout,
    QCalendarWidget, QInputDialog, QTimeEdit, QMenu
)
from PyQt6.QtGui import QFont, QImage, QPixmap, QPalette, QColor
from PyQt6.QtCore import Qt, QUrl, QTimer, QSize, QDateTime, QPropertyAnimation, QRect
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
import pyqtgraph as pg

# ---------------- CONFIG ----------------
USER_FILE = "users_data.json"
VIDEO_PATH = r"Esther Projeck\Aset HSJ\Picture HSJ\Interfces HSJ.mp4"
MUSIC_PATH = r"Esther Projeck/Aset HSJ/Sound Interface HSJ.mp3"
COVER_FOLDER = r"Esther Projeck\Aset HSJ\Picture HSJ\Cover HSJ"
IMAGE_EXTS = [".png", ".PNG", ".jpg", ".jpeg", ".JPG", ".JPEG"]
DB_PATH = "daily_journal.db"

# ---------------- DATABASE ----------------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT,
            mood TEXT,
            template TEXT,
            timestamp TEXT NOT NULL,
            cover_template TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS mood_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date TEXT NOT NULL,
            mood TEXT NOT NULL
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            remind_time TEXT NOT NULL,
            message TEXT NOT NULL
        )
    ''')
    conn.commit()
    conn.close()

def save_note_db(note_id, title, content, cover_name):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    timestamp = QDateTime.currentDateTime().toString(Qt.DateFormat.ISODate)
    if note_id is None:
        cur.execute('''
            INSERT INTO notes (title, content, mood, template, timestamp, cover_template)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (title, content, "Neutral", "", timestamp, cover_name))
        nid = cur.lastrowid
    else:
        cur.execute('''
            UPDATE notes SET title = ?, content = ?, timestamp = ?, cover_template = ?
            WHERE id = ?
        ''', (title, content, timestamp, cover_name, note_id))
        nid = note_id
    conn.commit()
    conn.close()
    return nid

def create_minimal_note_db(title, cover_name):
    return create_note_with_date(title, cover_name, date.today(), is_calendar=False)

def create_note_with_date(title, cover_name, target_date, is_calendar=False):
    if isinstance(target_date, date):
        ts = datetime.combine(target_date, time(0,0,0)).isoformat()
    else:
        ts = datetime.fromisoformat(target_date).isoformat()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    template_val = "calendar" if is_calendar else ""
    cur.execute('''
        INSERT INTO notes (title, content, mood, template, timestamp, cover_template)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (title, "", "Neutral", template_val, ts, cover_name))
    nid = cur.lastrowid
    conn.commit()
    conn.close()
    return nid

def delete_note(note_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM notes WHERE id = ?", (note_id,))
    conn.commit()
    conn.close()

def add_mood_entry(entry_date: str, mood: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id FROM mood_entries WHERE entry_date = ?", (entry_date,))
    r = cur.fetchone()
    if r:
        cur.execute("UPDATE mood_entries SET mood = ? WHERE id = ?", (mood, r[0]))
    else:
        cur.execute("INSERT INTO mood_entries (entry_date, mood) VALUES (?, ?)", (entry_date, mood))
    conn.commit()
    conn.close()

def get_mood_entries_between(start_date: str, end_date: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT entry_date, mood FROM mood_entries WHERE entry_date BETWEEN ? AND ? ORDER BY entry_date", (start_date, end_date))
    rows = cur.fetchall()
    conn.close()
    return rows

def add_reminder(remind_iso: str, message: str):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT INTO reminders (remind_time, message) VALUES (?, ?)", (remind_iso, message))
    conn.commit()
    conn.close()

def get_all_reminders():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, remind_time, message FROM reminders ORDER BY remind_time")
    rows = cur.fetchall()
    conn.close()
    return rows

def remove_reminder(rem_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM reminders WHERE id = ?", (rem_id,))
    conn.commit()
    conn.close()

init_db()

# ---------------- File helpers ----------------
def scan_image_files(folder):
    try:
        names = [f for f in os.listdir(folder)
                 if os.path.isfile(os.path.join(folder, f)) and os.path.splitext(f)[1] in IMAGE_EXTS]
        names.sort(key=lambda s: s.lower())
        return names
    except Exception as e:
        print(f"[ERROR] Could not list folder: {folder} -> {e}")
        return []

def name_no_ext(fn):
    return os.path.splitext(fn)[0]

def find_image_path_by_name(folder, display_name):
    if not display_name:
        return None
    for ext in IMAGE_EXTS:
        candidate = os.path.join(folder, display_name + ext)
        if os.path.exists(candidate):
            return candidate
    for f in scan_image_files(folder):
        if name_no_ext(f).lower() == display_name.lower():
            return os.path.join(folder, f)
    return None

# ---------------- Note UI Components ----------------
class NoteItem(QWidget):
    def __init__(self, title, date, cover_path=None):
        super().__init__()
        self.setStyleSheet("background: transparent;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)
        # cover thumbnail
        self.cover_label = QLabel()
        self.cover_label.setFixedSize(56, 72)
        self.cover_label.setStyleSheet("border-radius:6px;")
        if cover_path and os.path.exists(cover_path):
            pix = QPixmap(cover_path)
            if not pix.isNull():
                self.cover_label.setPixmap(pix.scaled(56, 72, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation))
            else:
                self.cover_label.setStyleSheet("background:#e6d7cc; border-radius:6px;")
        else:
            self.cover_label.setStyleSheet("background:#e6d7cc; border-radius:6px;")
        layout.addWidget(self.cover_label)
        # text area
        v = QVBoxLayout()
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        title_label = QLabel(title)
        title_label.setFont(QFont("Arial", 12, QFont.Weight.DemiBold))
        title_label.setStyleSheet("color: #333333;")
        title_label.setWordWrap(True)
        v.addWidget(title_label)
        date_label = QLabel(date)
        date_label.setFont(QFont("Arial", 10))
        date_label.setStyleSheet("color: #666666;")
        v.addWidget(date_label)
        layout.addLayout(v)
        layout.addStretch()

class CoverPanel(QWidget):
    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.folder = folder
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAutoFillBackground(True)
        self.setFixedWidth(420)
        self.setStyleSheet("background:#FAF4EE; border-left:1px solid #ddd;")
        self.build_ui()
        self.hide()

    def build_ui(self):
        main = QVBoxLayout(self)
        header = QLabel("Choose cover")
        header.setFont(QFont("Arial", 14))
        header.setContentsMargins(12,8,12,8)
        header.setStyleSheet("color:#3A1F0F;")
        main.addWidget(header)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.grid = QGridLayout(container)
        self.grid.setSpacing(8)
        scroll.setWidget(container)
        main.addWidget(scroll)
        self.populate()

    def populate(self):
        files = scan_image_files(self.folder)
        col = 0; row = 0
        for fn in files:
            display = name_no_ext(fn)
            p = find_image_path_by_name(self.folder, display)
            w = QLabel()
            w.setFixedSize(120, 120)
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if p:
                pix = QPixmap(p)
                if not pix.isNull():
                    w.setPixmap(pix.scaled(120, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                else:
                    w.setText(display)
            else:
                w.setText(display)
            w.setProperty("cover_name", display)
            w.mousePressEvent = partial(self._thumb_clicked, display)
            self.grid.addWidget(w, row, col)
            col += 1
            if col > 2:
                col = 0; row += 1
        self.grid.addItem(QSpacerItem(20,40, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding), row+1, 0, 1, -1)

    def _thumb_clicked(self, display, ev):
        self._selected = display

    def selected_cover(self):
        return getattr(self, "_selected", None)

class TitleInputDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Enter title")
        self.setFixedSize(420, 140)
        self.title_text = ""
        self.set_palette()
        self.build_ui()

    def set_palette(self):
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(250, 244, 238))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(40, 30, 25))
        self.setPalette(pal)
        self.setStyleSheet("""
            QDialog { background-color: #FAF4EE; }
            QLabel { color: #2a1f18; }
            QLineEdit { background: #fff; color: #1b1b1b; padding:6px; border:1px solid #d6c7ba; border-radius:6px;}
            QPushButton { background:#E3CFC1; border-radius:6px; padding:6px; }
        """)

    def build_ui(self):
        main = QVBoxLayout(self)
        lbl = QLabel("Enter note title:")
        lbl.setStyleSheet("color:#2a1f18;")
        self.input = QLineEdit()
        self.input.setPlaceholderText("Title...")
        btns = QHBoxLayout()
        ok = QPushButton("OK")
        ok.clicked.connect(self.on_ok)
        canc = QPushButton("Cancel")
        canc.clicked.connect(self.reject)
        btns.addStretch()
        btns.addWidget(canc)
        btns.addWidget(ok)
        main.addWidget(lbl)
        main.addWidget(self.input)
        main.addLayout(btns)

    def on_ok(self):
        t = self.input.text().strip()
        if not t:
            QMessageBox.warning(self, "Empty title", "Please enter a title.")
            return
        self.title_text = t
        self.accept()

    def get_title(self):
        return self.title_text

class SimpleCoverChooser(QDialog):
    def __init__(self, folder, title="Select Cover", parent=None):
        super().__init__(parent)
        self.folder = folder
        self.selected = None
        self.setWindowTitle(title)
        self.setFixedSize(820, 620)
        self.set_palette()
        self.build_ui()

    def set_palette(self):
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(250, 244, 238))
        self.setPalette(pal)
        self.setStyleSheet("QDialog { background-color: #FAF4EE; }")

    def build_ui(self):
        main = QVBoxLayout(self)
        top = QHBoxLayout()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        top.addWidget(btn_cancel)
        top.addStretch()
        lbl = QLabel(self.windowTitle())
        lbl.setFont(QFont("Arial", 14))
        lbl.setStyleSheet("color:#3A1F0F;")
        top.addWidget(lbl)
        top.addStretch()
        main.addLayout(top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        grid = QGridLayout(container)
        grid.setSpacing(12)
        files = scan_image_files(self.folder)
        col = 0; row = 0
        for fn in files:
            display = name_no_ext(fn)
            p = find_image_path_by_name(self.folder, display)
            card = QLabel()
            card.setFixedSize(180, 140)
            card.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if p:
                pix = QPixmap(p)
                if not pix.isNull():
                    card.setPixmap(pix.scaled(160, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                else:
                    card.setText(display)
            else:
                card.setText(display)
            card.setProperty("cover_name", display)
            card.mousePressEvent = partial(self._card_clicked, display)
            grid.addWidget(card, row, col)
            col += 1
            if col > 3:
                col = 0; row += 1
        scroll.setWidget(container)
        main.addWidget(scroll)

    def _card_clicked(self, display, ev):
        self.selected = display
        self.accept()

    def get_selected(self):
        return self.selected

class NoteEditorDialog(QDialog):
    def __init__(self, note_id, cover_name, title, content, parent=None):
        super().__init__(parent)
        self.note_id = note_id
        self.cover_name = cover_name
        self.title = title
        self.original_title = title
        self.setWindowTitle("Edit Note" if note_id else "New Note")
        self.setMinimumSize(960, 720)
        self.set_palette()
        self.build_ui()
        self.populate(content)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setSingleShot(True)
        self.autosave_timer.timeout.connect(self._do_autosave)

    def set_palette(self):
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(255, 255, 255))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(40, 30, 25))
        self.setPalette(pal)
        self.setStyleSheet("QDialog { background-color: #fff; } QLabel { color: #2a1f18; }")

    def build_ui(self):
        root = QHBoxLayout(self)
        left = QVBoxLayout()
        top = QHBoxLayout()
        self.title_input = QLineEdit(self.title)
        self.title_input.setFont(QFont("Arial", 16))
        self.title_input.setStyleSheet("padding:8px; border:1px solid #e6d7cc; border-radius:6px;")
        top.addWidget(self.title_input, 1)
        close_btn = QPushButton("Close")
        close_btn.setFixedWidth(90)
        close_btn.clicked.connect(self.close)
        top.addWidget(close_btn)
        left.addLayout(top)
        self.editor = QTextEdit()
        self.editor.setFont(QFont("Arial", 12))
        self.editor.setAcceptRichText(False)
        self.editor.setStyleSheet("background-color: #ffffff; color: #111; border:1px solid #e6d7cc; padding:12px; border-radius:8px;")
        left.addWidget(self.editor, 1)
        root.addLayout(left, 1)
        right_container = QFrame()
        right_container.setFixedWidth(420)
        right_layout = QVBoxLayout(right_container)
        right_layout.setContentsMargins(12,12,12,12)
        right_layout.setSpacing(10)
        self.cover_preview = QLabel()
        self.cover_preview.setFixedSize(320, 220)
        self.cover_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_preview.setStyleSheet("border-radius:8px; background:#f0f0f0;")
        right_layout.addWidget(self.cover_preview, alignment=Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        small_row = QHBoxLayout()
        small_row.addStretch()
        self.cover_thumb = QLabel()
        self.cover_thumb.setFixedSize(56, 72)
        self.cover_thumb.setStyleSheet("border-radius:6px;")
        self.cover_thumb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cover_thumb.mousePressEvent = self.toggle_cover_panel
        small_row.addWidget(self.cover_thumb)
        small_row.addStretch()
        right_layout.addLayout(small_row)
        hint = QLabel("Klik thumbnail untuk mengganti cover")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet("font-size:11px; color:#6a6a6a;")
        right_layout.addWidget(hint)
        right_layout.addStretch()
        root.addWidget(right_container, 0)
        self.cover_panel = CoverPanel(COVER_FOLDER, parent=self)
        self.cover_panel.setFixedHeight(self.height())
        self._panel_visible = False
        self.editor.textChanged.connect(self._on_text_changed)
        self.title_input.textChanged.connect(self._on_text_changed)

    def populate(self, content):
        p = find_image_path_by_name(COVER_FOLDER, self.cover_name) if self.cover_name else None
        if p and os.path.exists(p):
            pix = QPixmap(p)
            if not pix.isNull():
                self.cover_preview.setPixmap(pix.scaled(320, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self.cover_thumb.setPixmap(pix.scaled(56, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            else:
                self.cover_preview.setText("[Invalid Image]")
                self.cover_thumb.setStyleSheet("background:#e6d7cc;")
        else:
            self.cover_preview.setText("[No Cover]")
            self.cover_thumb.setStyleSheet("background:#e6d7cc; border-radius:6px;")
        if content:
            self.editor.setPlainText(content)
        else:
            self.editor.clear()

    def _on_text_changed(self):
        if self.autosave_timer.isActive():
            self.autosave_timer.stop()
        self.autosave_timer.start(1500)

    def _do_autosave(self):
        title = self.title_input.text().strip() or "Untitled"
        content = self.editor.toPlainText()
        self.note_id = save_note_db(self.note_id, title, content, self.cover_name)

    def toggle_cover_panel(self, ev=None):
        if not self._panel_visible:
            parent_rect = self.geometry()
            panel_w = self.cover_panel.width()
            panel_h = parent_rect.height()
            self.cover_panel.setFixedHeight(panel_h)
            start = QRect(parent_rect.right(), parent_rect.top(), panel_w, panel_h)
            end = QRect(parent_rect.right() - panel_w, parent_rect.top(), panel_w, panel_h)
            self.cover_panel.setGeometry(start)
            self.cover_panel.show()
            anim = QPropertyAnimation(self.cover_panel, b"geometry", self)
            anim.setDuration(260)
            anim.setStartValue(start)
            anim.setEndValue(end)
            anim.start()
            self._current_anim = anim
            self._panel_visible = True
            self._poll_timer = QTimer(self)
            self._poll_timer.timeout.connect(self._read_panel_selection)
            self._poll_timer.start(200)
        else:
            self.hide_cover_panel()

    def hide_cover_panel(self):
        if not self._panel_visible:
            return
        parent_rect = self.geometry()
        panel_w = self.cover_panel.width()
        start = QRect(parent_rect.right() - panel_w, parent_rect.top(), panel_w, parent_rect.height())
        end = QRect(parent_rect.right(), parent_rect.top(), panel_w, parent_rect.height())
        anim = QPropertyAnimation(self.cover_panel, b"geometry", self)
        anim.setDuration(200)
        anim.setStartValue(start)
        anim.setEndValue(end)
        anim.finished.connect(self.cover_panel.hide)
        anim.start()
        self._current_anim = anim
        self._panel_visible = False
        if hasattr(self, "_poll_timer"):
            self._poll_timer.stop()

    def _read_panel_selection(self):
        sel = self.cover_panel.selected_cover()
        if sel:
            self.cover_name = sel
            p = find_image_path_by_name(COVER_FOLDER, sel)
            if p and os.path.exists(p):
                pix = QPixmap(p)
                if not pix.isNull():
                    self.cover_preview.setPixmap(pix.scaled(320, 220, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                    self.cover_thumb.setPixmap(pix.scaled(56, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            title = self.title_input.text().strip() or "Untitled"
            content = self.editor.toPlainText()
            self.note_id = save_note_db(self.note_id, title, content, self.cover_name)
            self.cover_panel._selected = None
            self.hide_cover_panel()

    def closeEvent(self, event):
        if self.autosave_timer.isActive():
            self.autosave_timer.stop()
        title = self.title_input.text().strip() or "Untitled"
        content = self.editor.toPlainText()
        self.note_id = save_note_db(self.note_id, title, content, self.cover_name)
        event.accept()

# ---------------- Feature Modules ----------------
class UserManager:
    @staticmethod
    def load_users():
        if os.path.exists(USER_FILE):
            try:
                with open(USER_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (IOError, json.JSONDecodeError):
                return {}
        return {}

    @staticmethod
    def save_users(users):
        try:
            with open(USER_FILE, "w", encoding="utf-8") as f:
                json.dump(users, f, indent=4)
        except IOError:
            pass

class NoteManager:
    @staticmethod
    def load_notes():
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT id, title, timestamp, cover_template FROM notes WHERE template != 'calendar' ORDER BY timestamp DESC")
        rows = cur.fetchall()
        conn.close()
        return rows

class MoodTracker:
    @staticmethod
    def get_dominant_mood_this_week():
        today = date.today()
        start = (today.fromordinal(today.toordinal() - 6)).isoformat()
        end = today.isoformat()
        rows = get_mood_entries_between(start, end)
        counts = {}
        for d, m in rows:
            counts[m] = counts.get(m, 0) + 1
        if not counts:
            return None
        dominant = max(counts.items(), key=lambda x: x[1])[0]
        return dominant

    @staticmethod
    def get_mood_reminder(mood):
        messages = {
            "Sedih": "Jangan sedih-sedih, kamu harus bahagia..aku tau banyak cobaan yang menghapiri mu tapi kamu tidak sendiri..AYOKK SEMANGAT",
            "Bahagia": "Hari-hari mu selalu cerahh...aku jadi ikutann bahagiann..terus tersenyum untuk dunia dna dirimu yaa..jangan lupa untuk bersyukur",
            "Biasa Aja": "Hari-hari di minggu ini biasa aja ya?? gimana kalau exploree sesuai yang diluar jangkauan??tapi jangan terlalu ekstrimm ya",
            "Marah": "Kenapa sih marah-marah terus?? jangan marah-marah teruss gimana kalau self healing kaya main game atau istirahat sebentar?",
            "Sakit": "Jaga kesehatan dan istirahat yaa. Kalau perlu konsultasi ke tenaga medis.",
            "Kecewa": "Aku tahu kecewa itu berat. Ingat kamu tidak sendiri. Ambil napas, beri waktu untuk pulih.",
            "Lemas": "Kamu terlihat lemas — istirahat sejenak dan minum air ya."
        }
        return messages.get(mood)

class ReminderSystem:
    @staticmethod
    def check_and_notify(window):
        now = datetime.now()
        rows = get_all_reminders()
        for rid, rtime, msg in rows:
            try:
                dt = datetime.fromisoformat(rtime)
                if abs((dt - now).total_seconds()) < 12:
                    QMessageBox.information(window, "Reminder", msg)
                    remove_reminder(rid)
                    return True
            except Exception:
                continue
        return False

# ---------------- Auth Interface ----------------
class RegisterDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sign In - Register")
        self.setFixedSize(450, 450)
        self.setup_ui()
        self.setStyleSheet("QDialog { background-color: #F8F8F8; }")

    def setup_ui(self):
        main = QVBoxLayout(self)
        main.setContentsMargins(35, 35, 35, 35)
        main.setSpacing(18)
        title = QLabel("Buat akun dulu yuk 😉")
        title.setFont(QFont("Arial", 20, QFont.Weight.Bold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #3A1F0F;")
        main.addWidget(title)
        self.reg_username = QLineEdit()
        self.reg_username.setPlaceholderText("Nama...")
        self.reg_username.setStyleSheet(self._get_input_style())
        main.addWidget(self.reg_username)
        self.reg_password = QLineEdit()
        self.reg_password.setPlaceholderText("Password...")
        self.reg_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.reg_password.setStyleSheet(self._get_input_style())
        main.addWidget(self.reg_password)
        self.reg_confirm = QLineEdit()
        self.reg_confirm.setPlaceholderText("Konfirmasi Password...")
        self.reg_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.reg_confirm.setStyleSheet(self._get_input_style())
        main.addWidget(self.reg_confirm)
        btns = QHBoxLayout()
        ok_btn = QPushButton("Daftar")
        ok_btn.setStyleSheet(self._get_button_style("#5B2E2E", "white"))
        ok_btn.clicked.connect(self.accept)
        btns.addWidget(ok_btn)
        cancel_btn = QPushButton("Batal")
        cancel_btn.setStyleSheet(self._get_button_style("#D6C4B4", "#3A1F0F"))
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn)
        main.addLayout(btns)

    def _get_input_style(self):
        return """
            QLineEdit {
                padding: 12px;
                border-radius: 12px;
                border: 2px solid #D6C4B4;
                background-color: white;
                color: #3A1F0F;
            }
            QLineEdit::placeholder { color: #B08C74; }
        """

    def _get_button_style(self, bg_color, text_color):
        return f"""
            QPushButton {{
                background-color: {bg_color};
                color: {text_color};
                padding: 12px;
                border-radius: 12px;
                font-size: 18px;
            }}
            QPushButton:hover {{
                background-color: {'#6D3A3A' if bg_color == '#5B2E2E' else '#C3B0A3'};
            }}
        """

    def get_data(self):
        return self.reg_username.text().strip(), self.reg_password.text().strip()

    def accept(self):
        username = self.reg_username.text().strip()
        password = self.reg_password.text().strip()
        confirm = self.reg_confirm.text().strip()
        if not username or not password or not confirm:
            QMessageBox.warning(self, "Error", "Nama dan password tidak boleh kosong!")
            return
        if password != confirm:
            QMessageBox.warning(self, "Error", "Password dan konfirmasi tidak cocok!")
            return
        super().accept()

class AuthInterface(QWidget):
    def __init__(self):
        super().__init__()
        self.users = UserManager.load_users()
        self.video_width = 1280
        self.video_height = 720
        self.app_main = None
        self.setup_video()
        self.setup_window()
        self.setup_media()
        self.setup_ui()
        self.setup_timer()
        self.overlay.raise_()
        self.title.raise_()
        self.login_frame.raise_()

    def setup_video(self):
        self.cap = cv2.VideoCapture(VIDEO_PATH)
        if self.cap.isOpened():
            self.video_width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            self.video_height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    def setup_window(self):
        self.setWindowTitle("Healty Self Journal - Login")
        self.setGeometry(180, 40, self.video_width, self.video_height)
        self.bg_label = QLabel(self)
        self.bg_label.setGeometry(0, 0, self.video_width, self.video_height)
        self.bg_label.setScaledContents(True)

    def setup_media(self):
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        if os.path.exists(MUSIC_PATH):
            try:
                self.player.setSource(QUrl.fromLocalFile(MUSIC_PATH))
                self.audio_output.setVolume(0.5)
                self.player.play()
            except Exception:
                pass

    def setup_ui(self):
        self.overlay = QLabel(self)
        self.overlay.setGeometry(0, 0, self.video_width, self.video_height)
        self.overlay.setStyleSheet("background-color: rgba(0, 0, 0, 70);")
        self.title = QLabel("Healty Self Journal", self)
        self.title.setGeometry(0, 30, self.video_width, 130)
        self.title.setFont(QFont("Segoe Script", 55, QFont.Weight.Bold))
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("color: #E7C3C7; background: transparent;")
        frame_w = int(self.video_width * 0.40)
        frame_h = int(self.video_height * 0.60)
        frame_x = int((self.video_width - frame_w) / 2)
        frame_y = int(self.video_height * 0.25)
        self.login_frame = QWidget(self)
        self.login_frame.setGeometry(frame_x, frame_y, frame_w, frame_h)
        self.login_frame.setStyleSheet("background-color: rgba(255, 255, 255, 190); border-radius: 24px;")
        vbox = QVBoxLayout(self.login_frame)
        vbox.setContentsMargins(40, 40, 40, 40)
        vbox.setSpacing(18)
        label = QLabel("Hallo 🤎\nWelcome Backk🙌")
        label.setFont(QFont("Arial", 22, QFont.Weight.DemiBold))
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("color: #3A1F0F;")
        vbox.addWidget(label)
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Nama kamu...")
        self.username_input.setStyleSheet(self._get_input_style())
        vbox.addWidget(self.username_input)
        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Password...")
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_input.setStyleSheet(self._get_input_style())
        vbox.addWidget(self.password_input)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(20)
        login_btn = QPushButton("Login")
        login_btn.setStyleSheet(self._get_button_style("#5B2E2E", "white"))
        login_btn.clicked.connect(self.login_event)
        btn_layout.addWidget(login_btn)
        sign_btn = QPushButton("Sign In")
        sign_btn.setStyleSheet(self._get_button_style("#5B2E2E", "white"))
        sign_btn.clicked.connect(self.sign_in_event)
        btn_layout.addWidget(sign_btn)
        vbox.addLayout(btn_layout)

    def setup_timer(self):
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(int(1000 / 36))

    def _get_input_style(self):
        return """
            QLineEdit {
                padding: 12px;
                border-radius: 12px;
                border: 2px solid #D6C4B4;
                background-color: white;
                color: #3A1F0F;
            }
            QLineEdit::placeholder { color: #B08C74; }
        """

    def _get_button_style(self, bg_color, text_color):
        return f"""
            QPushButton {{
                background-color: {bg_color};
                color: {text_color};
                padding: 12px;
                border-radius: 12px;
                font-size: 18px;
            }}
            QPushButton:hover {{
                background-color: #6D3A3A;
            }}
        """

    def update_frame(self):
        if not hasattr(self, 'cap') or not self.cap.isOpened():
            return
        ret, frame = self.cap.read()
        if not ret:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            return
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = frame.shape
        bytes_per_line = ch * w
        qimg = QImage(frame.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        pix = QPixmap.fromImage(qimg).scaled(QSize(self.video_width, self.video_height), Qt.AspectRatioMode.KeepAspectRatioByExpanding)
        self.bg_label.setPixmap(pix)

    def login_event(self):
        username = self.username_input.text().strip()
        password = self.password_input.text().strip()
        if not username or not password:
            QMessageBox.warning(self, "Error", "Nama dan password tidak boleh kosong!")
            return
        if username not in self.users:
            QMessageBox.warning(self, "Error", "Akun tidak ditemukan. Silakan sign in dulu 🤎")
            return
        if self.users.get(username) != password:
            QMessageBox.warning(self, "Error", "Password salah!")
            return
        QMessageBox.information(self, "Berhasil", f"Hai {username} 🤎")
        if self.timer.isActive():
            self.timer.stop()
        if self.player.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
            self.player.stop()
        try:
            self.app_main = MainApp()
            self.app_main.show()
        except Exception as e:
            QMessageBox.critical(self, "Error Fatal", f"Gagal menjalankan Aplikasi Utama: {e}")
            return
        self.close()

    def sign_in_event(self):
        dialog = RegisterDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            username, password = dialog.get_data()
            if username in self.users:
                QMessageBox.warning(self, "Error", "Akun sudah ada!")
                return
            self.users[username] = password
            UserManager.save_users(self.users)
            QMessageBox.information(self, "Berhasil", f"Akun {username} berhasil dibuat! Silakan Login.")
            self.username_input.setText(username)
            self.password_input.clear()

    def closeEvent(self, event):
        if self.timer.isActive():
            self.timer.stop()
        if hasattr(self, 'cap') and self.cap.isOpened():
            self.cap.release()
        if self.player.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
            self.player.stop()
        event.accept()

# ---------------- Main Application ----------------
class MainApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Healthy Self Journal - HSJ")
        self.setGeometry(80, 80, 1200, 780)
        self.set_palette()
        self.central = QWidget()
        self.setCentralWidget(self.central)
        self.layout = QHBoxLayout(self.central)
        self.setup_sidebar()
        self.setup_main_area()
        self.reminder_timer = QTimer(self)
        self.reminder_timer.timeout.connect(self._check_reminders)
        self.reminder_timer.start(10_000)
        self.load_notes()

    def set_palette(self):
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(250, 244, 238))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(40, 30, 25))
        self.setPalette(pal)
        self.setStyleSheet("QMainWindow { background-color: #FAF4EE; }")

    def setup_sidebar(self):
        side = QFrame()
        # MELEBARKAN SIDEBAR: Diubah dari 320 menjadi 450 atau 500 sesuai kebutuhan
        side.setFixedWidth(480) 
        side.setStyleSheet("background-color:#7A5236; border-right:1px solid #6A442C;")
        v = QVBoxLayout(side)
        v.setContentsMargins(15, 20, 15, 20)
        v.setSpacing(15)
        
        lbl = QLabel("Main Features")
        lbl.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        lbl.setStyleSheet("color:#FFFFFF; padding-bottom:10px;")
        v.addWidget(lbl)
        
        btn_mood = QPushButton("😊 Mood Tracker")
        btn_rem = QPushButton("🔔 Reminder")
        btn_cal = QPushButton("📅 Calendar")
        
        for b in (btn_mood, btn_rem, btn_cal):
            b.setFixedHeight(50) # Lebih tinggi agar lebih proporsional
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("""
                QPushButton {
                    background:#8A5A3D; 
                    color:white; 
                    border-radius:10px; 
                    text-align:left; 
                    padding-left:20px; 
                    font-size: 14px;
                    font-weight:600;
                }
                QPushButton:hover { background: #9B6B4E; }
            """)
            v.addWidget(b)
            
        card_container = QFrame()
        card_container.setStyleSheet("background:#FAF4EE; border-radius:12px;")
        card_layout = QVBoxLayout(card_container)
        card_layout.setContentsMargins(10,10,10,10)
        
        self.widget_mood = self._build_mood_widget()
        self.widget_rem = self._build_reminder_widget()
        self.widget_cal = self._build_calendar_widget()
        
        card_layout.addWidget(self.widget_mood)
        card_layout.addWidget(self.widget_rem)
        card_layout.addWidget(self.widget_cal)
        
        self.stack_pages = [self.widget_mood, self.widget_rem, self.widget_cal]
        v.addWidget(card_container, 1)
        
        btn_mood.clicked.connect(lambda: self._show_feature(0))
        btn_rem.clicked.connect(lambda: self._show_feature(1))
        btn_cal.clicked.connect(lambda: self._show_feature(2))
        
        self._show_feature(0)
        self.layout.addWidget(side)

    def _show_feature(self, idx):
        for i, w in enumerate(self.stack_pages):
            w.setVisible(i == idx)

    def _build_mood_widget(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(6,6,6,6)
        title = QLabel("Mood Tracker (weekly)")
        title.setFont(QFont("Arial", 12, QFont.Weight.DemiBold))
        title.setStyleSheet("color:#3A1F0F;")
        layout.addWidget(title)
        info = QLabel("Pilih mood hari ini:")
        info.setStyleSheet("color:#3A1F0F;")
        layout.addWidget(info)
        self.mood_options = ["Bahagia", "Biasa Aja", "Sedih", "Marah", "Sakit", "Kecewa", "Lemas"]
        self.mood_buttons = []
        grid = QGridLayout()
        grid.setSpacing(8)
        cols = 3
        for idx, m in enumerate(self.mood_options):
            btn = QPushButton(m)
            btn.setCheckable(True)
            btn.clicked.connect(partial(self._mood_selected, m))
            btn.setStyleSheet("""
                QPushButton {
                    background: #E8D7CF;
                    color: #3A1F0F;
                    border-radius:8px;
                    padding:8px;
                    min-width:100px;
                    font-weight:600;
                }
                QPushButton:checked {
                    background: #C8A27A;
                    color: #FAF4EE;
                }
            """)
            self.mood_buttons.append(btn)
            r = idx // cols
            c = idx % cols
            grid.addWidget(btn, r, c)
        layout.addLayout(grid)
        self.pg_widget = pg.PlotWidget()
        self.pg_widget.setMinimumHeight(160)
        self.pg_widget.setBackground('w')
        self.pg_plot = self.pg_widget.plot([], [], pen=pg.mkPen(color=(90,50,30), width=2), symbol='o', symbolBrush=(90,50,30))
        self.pg_widget.getAxis('left').setPen(pg.mkPen(color='#5A3E2B'))
        self.pg_widget.getAxis('bottom').setPen(pg.mkPen(color='#5A3E2B'))
        self.pg_widget.getAxis('bottom').setTextPen(pg.mkPen(color='#5A3E2B'))
        layout.addWidget(self.pg_widget)
        layout.addStretch()
        today = date.today().isoformat()
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT mood FROM mood_entries WHERE entry_date = ?", (today,))
        r = cur.fetchone()
        conn.close()
        if r:
            mood_today = r[0]
            for b in self.mood_buttons:
                if b.text().lower() == mood_today.lower():
                    b.setChecked(True)
                    break
        self._update_mood_graph()
        return w

    def _mood_selected(self, mood, checked=False):
        today = date.today().isoformat()
        add_mood_entry(today, mood)
        QMessageBox.information(self, "Saved", f"Mood for {today} set to {mood}.")
        for b in self.mood_buttons:
            b.setChecked(b.text() == mood)
        self._update_mood_graph()
        dominant = MoodTracker.get_dominant_mood_this_week()
        if dominant:
            msg = MoodTracker.get_mood_reminder(dominant)
            if msg:
                QMessageBox.information(self, f"Reminder ({dominant})", msg)

    def _update_mood_graph(self):
        today = date.today()
        days = []
        x = []
        y = []
        colors = []
        mapping = {
            "Bahagia": 5,
            "Biasa Aja": 4,
            "Kecewa": 3,
            "Sedih": 2,
            "Marah": 1,
            "Sakit": 0,
            "Lemas": 0
        }
        mood_colors = {
            "Bahagia": (0, 120, 255),
            "Biasa Aja": (255, 220, 0),
            "Sedih": (120, 60, 200),
            "Marah": (255, 0, 0),
            "Sakit": (150, 150, 150),
            "Lemas": (150, 150, 150),
            "Kecewa": (255, 120, 0),
            None: (180, 180, 180)
        }
        for i in range(6, -1, -1):
            d = today.fromordinal(today.toordinal() - i)
            dstr = d.isoformat()
            days.append(dstr[-5:])
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute("SELECT mood FROM mood_entries WHERE entry_date = ?", (dstr,))
            row = cur.fetchone()
            conn.close()
            mood = row[0] if row else None
            x.append(len(x))
            y.append(mapping.get(mood, 0))
            colors.append(mood_colors.get(mood, (180, 180, 180)))
        self.pg_widget.clear()
        pen = pg.mkPen(color=(90, 50, 30), width=2)
        for i in range(len(x)):
            self.pg_widget.plot([x[i]], [y[i]], pen=None, symbol='o', symbolSize=13, symbolBrush=colors[i])
        self.pg_widget.plot(x, y, pen=pen)
        self.pg_widget.getAxis('bottom').setTicks([[(i, days[i]) for i in range(len(days))]])
        y_labels = [
            (0, "Sakit / Lemas"),
            (1, "Marah"),
            (2, "Sedih"),
            (3, "Kecewa"),
            (4, "Biasa"),
            (5, "Bahagia")
        ]
        self.pg_widget.getAxis('left').setTicks([y_labels])
        self.pg_widget.setYRange(-0.2, 5.2)

    def _build_reminder_widget(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(6,6,6,6)
        title = QLabel("Reminders")
        title.setFont(QFont("Arial", 12, QFont.Weight.DemiBold))
        title.setStyleSheet("color:#3A1F0F;")
        layout.addWidget(title)
        info = QLabel("Tambah reminder (waktu + pesan). Aplikasi akan menampilkan popup saat waktu tiba.")
        info.setWordWrap(True)
        info.setStyleSheet("color:#3A1F0F;")
        layout.addWidget(info)
        add_btn = QPushButton("Tambah Reminder")
        add_btn.setStyleSheet("background:#E8D7CF; color:#3A1F0F; padding:8px; border-radius:8px;")
        add_btn.clicked.connect(self._add_reminder_dialog)
        layout.addWidget(add_btn)
        self.rem_list = QListWidget()
        self.rem_list.setFixedHeight(200)
        layout.addWidget(self.rem_list)
        del_btn = QPushButton("Hapus Reminder Terpilih")
        del_btn.setStyleSheet("background:#E8D7CF; color:#3A1F0F; padding:8px; border-radius:8px;")
        del_btn.clicked.connect(self._delete_selected_reminder)
        layout.addWidget(del_btn)
        layout.addStretch()
        self._load_reminders()
        return w

    def _add_reminder_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Tambah Reminder")
        dialog.setFixedSize(360, 400)
        layout = QVBoxLayout(dialog)
        layout.setSpacing(12)
        lbl_date = QLabel("Pilih Tanggal:")
        layout.addWidget(lbl_date)
        cal = QCalendarWidget()
        cal.setGridVisible(True)
        cal.setFixedHeight(200)
        layout.addWidget(cal)
        row_time = QHBoxLayout()
        lbl_time = QLabel("Jam:")
        time_edit = QTimeEdit()
        time_edit.setDisplayFormat("HH:mm")
        time_edit.setFixedWidth(90)
        row_time.addWidget(lbl_time)
        row_time.addWidget(time_edit)
        row_time.addStretch()
        layout.addLayout(row_time)
        row_msg = QHBoxLayout()
        lbl_msg = QLabel("Pesan:")
        msg_edit = QLineEdit()
        msg_edit.setPlaceholderText("Masukkan pesan...")
        row_msg.addWidget(lbl_msg)
        row_msg.addWidget(msg_edit)
        layout.addLayout(row_msg)
        btn_row = QHBoxLayout()
        btn_cancel = QPushButton("Batal")
        btn_ok = QPushButton("Simpan")
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        layout.addLayout(btn_row)

        def save():
            d = cal.selectedDate().toPyDate()
            t = time_edit.time().toPyTime()
            msg = msg_edit.text().strip()
            if not msg:
                QMessageBox.warning(dialog, "Error", "Pesan tidak boleh kosong!")
                return
            dt = datetime.combine(d, t)
            add_reminder(dt.isoformat(), msg)
            QMessageBox.information(self, "Berhasil", "Reminder ditambahkan.")
            self._load_reminders()
            dialog.accept()

        btn_ok.clicked.connect(save)
        btn_cancel.clicked.connect(dialog.reject)
        dialog.exec()

    def _load_reminders(self):
        self.rem_list.clear()
        rows = get_all_reminders()
        for rid, rtime, msg in rows:
            try:
                dt = datetime.fromisoformat(rtime)
                t_str = dt.strftime("%d %b %Y %H:%M")
            except Exception:
                t_str = "Invalid Time"
            it = QListWidgetItem(f"{t_str} — {msg}")
            it.setData(Qt.ItemDataRole.UserRole, rid)
            it.setForeground(QColor("#3A1F0F"))  
            self.rem_list.addItem(it)

    def _delete_selected_reminder(self):
        it = self.rem_list.currentItem()
        if not it:
            return
        rid = it.data(Qt.ItemDataRole.UserRole)
        remove_reminder(rid)
        self._load_reminders()

    def _check_reminders(self):
        ReminderSystem.check_and_notify(self)

    def _build_calendar_widget(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(6,6,6,6)
        title = QLabel("Calendar")
        title.setFont(QFont("Arial", 12, QFont.Weight.DemiBold))
        title.setStyleSheet("color:#3A1F0F;")
        layout.addWidget(title)
        self.calendar = QCalendarWidget()
        css = """
            QCalendarWidget QWidget { background: white; }
            QCalendarWidget { 
                border: 2px solid #5A3E2B; 
                color: #C8A27A; 
                background-color: white; 
            }
            QCalendarWidget QToolButton { 
                background: #5A3E2B; 
                color: #FAF4EE; 
                padding:6px; 
                border-radius:6px; 
            }
            QCalendarWidget QToolButton#qt_calendar_prevmonth,
            QCalendarWidget QToolButton#qt_calendar_nextmonth { 
                width: 36px; 
            }
            QCalendarWidget QSpinBox { 
                color: #C8A27A; 
            }
            QCalendarWidget QTableView { 
                background: white; 
                color: #C8A27A;
                selection-background-color: #5A3E2B; 
                selection-color: #FAF4EE; 
                gridline-color: #5A3E2B; 
            }
            QCalendarWidget QAbstractItemView:enabled { 
                selection-background-color: #5A3E2B; 
                selection-color: #FAF4EE; 
            }
            QCalendarWidget QLabel { 
                color: #C8A27A; 
            }
        """
        self.calendar.setStyleSheet(css)
        self.calendar.setGridVisible(True)
        self.calendar.clicked.connect(self._calendar_date_clicked)
        layout.addWidget(self.calendar)
        info = QLabel("Klik tanggal untuk melihat/menulis note (tanggal akan disimpan sebagai timestamp catatan).")
        info.setWordWrap(True)
        info.setStyleSheet("color:#3A1F0F;")
        layout.addWidget(info)
        layout.addStretch()
        return w

    def _calendar_date_clicked(self, qdate):
        d = qdate.toPyDate()
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        start = datetime(d.year, d.month, d.day).isoformat()
        end_dt = datetime(d.year, d.month, d.day, 23, 59, 59)
        end = end_dt.isoformat()
        cur.execute("SELECT id, title, content FROM notes WHERE timestamp BETWEEN ? AND ?", (start, end))
        rows = cur.fetchall()
        conn.close()
        if rows:
            choices = [f"{r[1]} (id:{r[0]})" for r in rows]
            sel, ok = QInputDialog.getItem(self, f"Notes on {d.isoformat()}", "Pilih untuk buka atau pilih 'Buat Baru':", choices + ["Buat Baru"], 0, False)
            if not ok:
                return
            if sel == "Buat Baru":
                title, ok2 = QInputDialog.getText(self, "Judul Baru", "Masukkan judul note:")
                if not ok2 or not title:
                    return
                files = scan_image_files(COVER_FOLDER)
                chosen_cover = name_no_ext(files[0]) if files else ""
                nid = create_note_with_date(title, chosen_cover, d, is_calendar=True)
                editor = NoteEditorDialog(nid, chosen_cover, title, "", parent=self)
                editor.exec()
            else:
                selid = int(sel.split("id:")[-1].strip(")"))
                conn = sqlite3.connect(DB_PATH)
                cur = conn.cursor()
                cur.execute("SELECT title, content, cover_template FROM notes WHERE id = ?", (selid,))
                row = cur.fetchone()
                conn.close()
                if row:
                    title, content, cover = row
                    editor = NoteEditorDialog(selid, cover, title, content, parent=self)
                    editor.exec()
        else:
            resp = QMessageBox.question(self, "No notes", f"Tidak ada note pada {d.isoformat()}. Buat baru?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if resp == QMessageBox.StandardButton.Yes:
                title, ok2 = QInputDialog.getText(self, "Judul Baru", "Masukkan judul note:")
                if not ok2 or not title:
                    return
                files = scan_image_files(COVER_FOLDER)
                chosen_cover = name_no_ext(files[0]) if files else ""
                nid = create_note_with_date(title, chosen_cover, d, is_calendar=True)
                editor = NoteEditorDialog(nid, chosen_cover, title, "", parent=self)
                editor.exec()

    def setup_sidebar(self):
        side = QFrame()
        # MELEBARKAN SIDEBAR: Diubah dari 320 menjadi 450 atau 500 sesuai kebutuhan
        side.setFixedWidth(480) 
        side.setStyleSheet("background-color:#7A5236; border-right:1px solid #6A442C;")
        v = QVBoxLayout(side)
        v.setContentsMargins(15, 20, 15, 20)
        v.setSpacing(15)
        
        lbl = QLabel("Main Features")
        lbl.setFont(QFont("Arial", 18, QFont.Weight.Bold))
        lbl.setStyleSheet("color:#FFFFFF; padding-bottom:10px;")
        v.addWidget(lbl)
        
        btn_mood = QPushButton("😊 Mood Tracker")
        btn_rem = QPushButton("🔔 Reminder")
        btn_cal = QPushButton("📅 Calendar")
        
        for b in (btn_mood, btn_rem, btn_cal):
            b.setFixedHeight(50) # Lebih tinggi agar lebih proporsional
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("""
                QPushButton {
                    background:#8A5A3D; 
                    color:white; 
                    border-radius:10px; 
                    text-align:left; 
                    padding-left:20px; 
                    font-size: 14px;
                    font-weight:600;
                }
                QPushButton:hover { background: #9B6B4E; }
            """)
            v.addWidget(b)
            
        card_container = QFrame()
        card_container.setStyleSheet("background:#FAF4EE; border-radius:12px;")
        card_layout = QVBoxLayout(card_container)
        card_layout.setContentsMargins(10,10,10,10)
        
        self.widget_mood = self._build_mood_widget()
        self.widget_rem = self._build_reminder_widget()
        self.widget_cal = self._build_calendar_widget()
        
        card_layout.addWidget(self.widget_mood)
        card_layout.addWidget(self.widget_rem)
        card_layout.addWidget(self.widget_cal)
        
        self.stack_pages = [self.widget_mood, self.widget_rem, self.widget_cal]
        v.addWidget(card_container, 1)
        
        btn_mood.clicked.connect(lambda: self._show_feature(0))
        btn_rem.clicked.connect(lambda: self._show_feature(1))
        btn_cal.clicked.connect(lambda: self._show_feature(2))
        
        self._show_feature(0)
        self.layout.addWidget(side)

    def setup_main_area(self):
        self.main_area = QWidget()
        self.layout_main = QVBoxLayout(self.main_area)
        self.layout_main.setContentsMargins(20, 20, 20, 20)
        
        # Baris Atas: Hanya tombol New Note
        top_row = QHBoxLayout()
        self.new_note_btn = QPushButton("➕ New Note")
        self.new_note_btn.setFixedSize(150, 45)
        self.new_note_btn.setStyleSheet("""
            QPushButton {
                background-color:#ffb6d5; 
                color:#2a1f18; 
                font-weight: bold;
                border-radius:12px;
            }
            QPushButton:hover { background-color: #ffc8e0; }
        """)
        self.new_note_btn.clicked.connect(self.create_new_note)
        top_row.addWidget(self.new_note_btn)
        top_row.addStretch()
        self.layout_main.addLayout(top_row)
        
        # Bagian Tengah: HANYA List Note (Tanpa preview putih di kanan)
        middle = QHBoxLayout()
        self.list_widget = QListWidget()
        # Menghapus setFixedWidth agar list memenuhi sisa layar
        self.list_widget.setStyleSheet("""
            QListWidget { 
                background: white; 
                border-radius: 15px; 
                border: 1px solid #e6d7cc;
                padding: 10px;
            }
            QListWidget::item { margin-bottom: 5px; }
            QListWidget::item:selected { background:#ffb6d5; border-radius: 10px; }
        """)
        self.list_widget.itemClicked.connect(self.open_note_editor_from_item)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self.on_note_context_menu)
        
        # Tambahkan list ke layout dengan stretch factor 1 agar melebar
        middle.addWidget(self.list_widget, 1) 
        
        # BAGIAN YANG DIHAPUS: note_title dan note_content (Area putih di kanan)
        # Kami tidak memasukkannya ke layout lagi
        
        self.layout_main.addLayout(middle, 1)
        self.layout.addWidget(self.main_area, 1)

    def on_note_context_menu(self, pos):
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        delete_action = menu.addAction("Delete Note")
        action = menu.exec(self.list_widget.mapToGlobal(pos))
        if action == delete_action:
            nid = item.data(Qt.ItemDataRole.UserRole)
            reply = QMessageBox.question(self, "Hapus Catatan", "Yakin hapus catatan ini?")
            if reply == QMessageBox.StandardButton.Yes:
                delete_note(nid)
                self.load_notes()
                self.note_title.setText("Catatan dihapus.")
                self.note_content.setPlainText("")

    def create_new_note(self):
        cover_picker = SimpleCoverChooser(COVER_FOLDER, parent=self)
        if cover_picker.exec() != QDialog.DialogCode.Accepted:
            return
        chosen_cover = cover_picker.get_selected()
        title_dialog = TitleInputDialog(self)
        if title_dialog.exec() != QDialog.DialogCode.Accepted:
            return
        title_text = title_dialog.get_title()
        nid = create_minimal_note_db(title_text, chosen_cover)
        editor = NoteEditorDialog(nid, chosen_cover, title_text, "", parent=self)
        editor.exec()
        self.load_notes()

    def load_notes(self):
        self.list_widget.clear()
        rows = NoteManager.load_notes()
        for nid, title, ts, cover in rows:
            try:
                dt = datetime.fromisoformat(ts)
                date_str = dt.strftime('%d %b %Y %H:%M')
            except:
                date_str = "Invalid Date"
            cover_path = find_image_path_by_name(COVER_FOLDER, cover) if cover else None
            item_widget = NoteItem(title, date_str, cover_path)
            list_item = QListWidgetItem()
            list_item.setSizeHint(item_widget.sizeHint())
            list_item.setData(Qt.ItemDataRole.UserRole, nid)
            self.list_widget.addItem(list_item)
            self.list_widget.setItemWidget(list_item, item_widget)

    def open_note_editor_from_item(self, item):
        nid = item.data(Qt.ItemDataRole.UserRole)
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT title, content, cover_template FROM notes WHERE id = ?", (nid,))
        row = cur.fetchone()
        conn.close()
        if row:
            title, content, cover = row
            editor = NoteEditorDialog(nid, cover, title, content, parent=self)
            editor.exec()
            self.load_notes()
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute("SELECT title, content FROM notes WHERE id = ?", (nid,))
            r2 = cur.fetchone()
            conn.close()
            if r2:
                self.note_title.setText(r2[0])
                self.note_content.setPlainText(r2[1] if r2[1] else "")

# ---------------- Application Entry Point ----------------
if __name__ == "__main__":
    if not os.path.exists(VIDEO_PATH) or not os.path.exists(MUSIC_PATH):
        print("Peringatan: Aset media tidak ditemukan (video/music). Program tetap berjalan.")
    app = QApplication(sys.argv)
    app.setFont(QFont("Arial", 10))
    login = AuthInterface()
    login.show()
    sys.exit(app.exec())