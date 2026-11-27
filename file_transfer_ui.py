import shutil
import sys
import time
from pathlib import Path
from threading import Event

from PyQt6.QtCore import QObject, QThread, pyqtSignal, QTimer
from PyQt6.QtGui import QDropEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class TransferWorker(QObject):
    progress = pyqtSignal(int, str, float, float)
    finished = pyqtSignal(bool, str)

    def __init__(self, files, destination):
        super().__init__()
        self.files = files
        self.destination = destination
        self.pause_event = Event()
        self.pause_event.set()
        self.total_bytes = 0
        self.transferred_bytes = 0
        self.started_at = None

    def pause(self):
        self.pause_event.clear()

    def resume(self):
        self.pause_event.set()

    def _file_size(self, path):
        try:
            return path.stat().st_size
        except OSError:
            return 0

    def run(self):
        try:
            if not self.files:
                self.finished.emit(False, "No files selected")
                return

            destination_dir = Path(self.destination)
            destination_dir.mkdir(parents=True, exist_ok=True)

            valid_files = [Path(path) for path in self.files if Path(path).exists()]
            self.total_bytes = sum(self._file_size(path) for path in valid_files)
            self.transferred_bytes = 0
            self.started_at = time.monotonic()

            total = len(valid_files)
            for index, source in enumerate(valid_files, start=1):
                self.pause_event.wait()
                if not self.pause_event.is_set():
                    self.pause_event.wait(0.2)

                while not self.pause_event.is_set():
                    self.pause_event.wait(0.2)

                target = destination_dir / source.name
                if target.exists():
                    target = destination_dir / f"{source.stem}_{index}{source.suffix}"

                shutil.copy2(source, target)

                self.transferred_bytes += self._file_size(source)
                elapsed = max(time.monotonic() - self.started_at, 0.001)
                speed_mb_s = self.transferred_bytes / elapsed / (1024 * 1024) if elapsed else 0.0
                remaining_bytes = max(self.total_bytes - self.transferred_bytes, 0)
                eta_seconds = remaining_bytes / (self.transferred_bytes / elapsed) if self.transferred_bytes and elapsed and remaining_bytes else 0.0
                percent = int((self.transferred_bytes / self.total_bytes * 100) if self.total_bytes else 100)
                self.progress.emit(percent, f"Copied {source.name}", speed_mb_s, eta_seconds)

            self.finished.emit(True, f"Transfer completed ({total} file(s))")
        except Exception as exc:  # pragma: no cover - UI safety
            self.finished.emit(False, f"Transfer failed: {exc}")


class FileTransferWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Advanced File Transfer UI")
        self.resize(900, 650)
        self.setAcceptDrops(True)

        self.files = []
        self.thread = None
        self.worker = None
        self.paused = False
        self.transfer_active = False
        self.current_status = "Ready to transfer"
        self.loading_timer = QTimer(self)
        self.loading_timer.timeout.connect(self.update_loader_text)
        self.loader_step = 0

        self.build_ui()

    def build_ui(self):
        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title = QLabel("Smart File Transfer")
        title.setStyleSheet("font-size: 24px; font-weight: 700; color: #1f2937;")
        layout.addWidget(title)

        subtitle = QLabel("Drag and drop files, choose a destination, and transfer them smoothly.")
        subtitle.setStyleSheet("font-size: 12px; color: #4b5563;")
        layout.addWidget(subtitle)

        form_group = QGroupBox("Transfer Settings")
        form_layout = QFormLayout(form_group)

        self.source_edit = QLabel("No files selected")
        self.source_edit.setStyleSheet("padding: 8px; background: #f3f4f6; border: 1px solid #d1d5db; border-radius: 6px;")

        choose_files_btn = QPushButton("Choose Files")
        choose_files_btn.clicked.connect(self.pick_files)

        self.destination_edit = QLabel("No destination selected")
        self.destination_edit.setStyleSheet("padding: 8px; background: #f3f4f6; border: 1px solid #d1d5db; border-radius: 6px;")

        choose_dest_btn = QPushButton("Choose Folder")
        choose_dest_btn.clicked.connect(self.pick_destination)

        form_layout.addRow("Selected Files", self.source_edit)
        form_layout.addRow("", choose_files_btn)
        form_layout.addRow("Destination", self.destination_edit)
        form_layout.addRow("", choose_dest_btn)
        layout.addWidget(form_group)

        self.file_list = QListWidget()
        self.file_list.setMinimumHeight(200)
        self.file_list.setStyleSheet("QListWidget { border: 1px solid #d1d5db; border-radius: 8px; padding: 6px; }")
        layout.addWidget(self.file_list)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                text-align: center;
                height: 18px;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #10b981, stop:1 #34d399);
                border-radius: 8px;
            }
        """)
        layout.addWidget(self.progress_bar)

        self.status_label = QLabel("Ready to transfer")
        self.status_label.setStyleSheet("color: #374151; font-size: 12px;")
        layout.addWidget(self.status_label)

        self.speed_label = QLabel("Speed: -- | ETA: --")
        self.speed_label.setStyleSheet("color: #4b5563; font-size: 12px;")
        layout.addWidget(self.speed_label)

        self.log_box = QTextEdit()
        self.log_box.setMaximumHeight(140)
        self.log_box.setReadOnly(True)
        self.log_box.setPlaceholderText("Transfer logs will appear here...")
        self.log_box.setStyleSheet("border: 1px solid #d1d5db; border-radius: 8px; padding: 8px;")
        layout.addWidget(self.log_box)

        buttons = QHBoxLayout()
        self.start_btn = QPushButton("Start Transfer")
        self.start_btn.clicked.connect(self.start_transfer)
        self.start_btn.setStyleSheet("background: #2563eb; color: white; padding: 8px 16px; border-radius: 8px;")

        self.pause_btn = QPushButton("Pause Transfer")
        self.pause_btn.clicked.connect(self.toggle_pause_resume)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setStyleSheet("background: #f59e0b; color: white; padding: 8px 16px; border-radius: 8px;")

        cancel_btn = QPushButton("Clear")
        cancel_btn.clicked.connect(self.clear_transfer)
        cancel_btn.setStyleSheet("background: #ef4444; color: white; padding: 8px 16px; border-radius: 8px;")

        buttons.addStretch()
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.pause_btn)
        buttons.addWidget(cancel_btn)
        layout.addLayout(buttons)

        self.destination = ""

    def pick_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files")
        if files:
            self.files = files
            self.file_list.clear()
            self.file_list.addItems(files)
            self.source_edit.setText(f"{len(files)} file(s) selected")
            self.log_box.append("Selected files ready for transfer.")

    def pick_destination(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Destination Folder")
        if folder:
            self.destination = folder
            self.destination_edit.setText(folder)
            self.log_box.append(f"Destination set: {folder}")

    def start_transfer(self):
        if not self.files:
            QMessageBox.information(self, "No Files", "Please choose at least one file first.")
            return
        if not self.destination:
            QMessageBox.information(self, "No Destination", "Please choose a destination folder first.")
            return

        self.paused = False
        self.transfer_active = True
        self.current_status = "Transfer in progress..."
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.pause_btn.setText("Pause Transfer")
        self.progress_bar.setValue(0)
        self.speed_label.setText("Speed: -- | ETA: --")
        self.status_label.setText("Transfer in progress...")
        self.log_box.append("Starting transfer...")
        self.loading_timer.start(400)

        self.thread = QThread(self)
        self.worker = TransferWorker(self.files, self.destination)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.finished.connect(self.thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.thread.deleteLater)
        self.thread.start()

    def toggle_pause_resume(self):
        if self.worker is None or self.thread is None or not self.thread.isRunning():
            return

        if self.paused:
            self.worker.resume()
            self.paused = False
            self.pause_btn.setText("Pause Transfer")
            self.current_status = "Transfer resumed"
            self.log_box.append("Transfer resumed.")
        else:
            self.worker.pause()
            self.paused = True
            self.pause_btn.setText("Resume Transfer")
            self.current_status = "Transfer paused"
            self.log_box.append("Transfer paused.")

        self.status_label.setText(self.current_status)

    def on_progress(self, percent, message, speed_mb_s, eta_seconds):
        self.progress_bar.setValue(percent)
        self.current_status = f"{message}"
        self.status_label.setText(self.current_status)
        self.speed_label.setText(f"Speed: {speed_mb_s:.2f} MB/s | ETA: {self._format_eta(eta_seconds)}")
        self.log_box.append(f"{message} | Speed: {speed_mb_s:.2f} MB/s | ETA: {self._format_eta(eta_seconds)}")

    def on_finished(self, success, message):
        self.loading_timer.stop()
        self.transfer_active = False
        self.paused = False
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pause Transfer")
        self.status_label.setText(message)
        self.progress_bar.setValue(100 if success else 0)
        self.speed_label.setText("Speed: -- | ETA: --")
        self.log_box.append(message)
        self.start_btn.setEnabled(True)

    def update_loader_text(self):
        frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.loader_step = (self.loader_step + 1) % len(frames)
        if self.transfer_active:
            self.status_label.setText(f"{frames[self.loader_step]} {self.current_status}")
        else:
            self.status_label.setText(self.current_status)

    def _format_eta(self, seconds):
        if seconds <= 0:
            return "--"
        if seconds < 60:
            return f"{int(seconds)}s"
        minutes, secs = divmod(int(seconds), 60)
        if minutes < 60:
            return f"{minutes}m {secs}s"
        hours, mins = divmod(minutes, 60)
        return f"{hours}h {mins}m"

    def clear_transfer(self):
        self.files = []
        self.file_list.clear()
        self.source_edit.setText("No files selected")
        self.destination = ""
        self.destination_edit.setText("No destination selected")
        self.progress_bar.setValue(0)
        self.paused = False
        self.transfer_active = False
        self.current_status = "Ready to transfer"
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText("Pause Transfer")
        self.start_btn.setEnabled(True)
        self.status_label.setText("Ready to transfer")
        self.speed_label.setText("Speed: -- | ETA: --")
        self.log_box.clear()
        self.loading_timer.stop()

    def dragEnterEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile()]
        if urls:
            self.files = urls
            self.file_list.clear()
            self.file_list.addItems(urls)
            self.source_edit.setText(f"{len(urls)} file(s) selected")
            self.log_box.append("Files dropped into the transfer window.")
            event.acceptProposedAction()


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = FileTransferWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()