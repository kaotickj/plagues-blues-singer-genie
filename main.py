"""Plague's Music Studio, local-first multi-genre creation suite."""
import sys
import os
import hashlib
import threading
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QMainWindow, QMessageBox, QPushButton, QSpinBox,
    QProgressBar, QSizePolicy, QScrollArea, QSplitter, QTabWidget, QTextEdit, QVBoxLayout, QWidget, QFileDialog, QCheckBox, QListWidgetItem,
)

from blues_core import STYLES, Library, Ollama, load_settings, save_settings, paths
from name_engine import NameBank, GENDERS, KINDS
from model_manager import (ManagedRuntime, app_models_dir, known_executables, known_model_stores, offline_model_tags, check_ollama_api,
                           executable_version, install_managed_runtime, import_local_gguf,
                           pull_model, verify_model)
from curation import ROLES, run_curation, OUTPUT_CONTRACTS, extract_json
from suno import SunoPackage, export_suno
from audio_checks import preflight, caption_timing, render_summary
from music_engine import (FORMATS, STINGER_STYLES, STINGER_TARGETS, MusicConfig, generate_song,
                          generate_metal_stinger, verify_audio_engine, audio_preflight, check_tool)
from genre_presets import make_variation, variation_prompt, canonical_genre, is_metal
from minimax_session import MiniMaxSession



class Signals(QObject):
    done = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(str)


class Work(QRunnable):
    def __init__(self, function, with_progress=False):
        super().__init__()
        self.function = function
        self.with_progress = with_progress
        self.signals = Signals()

    def run(self):
        try:
            self.signals.done.emit(self.function(self.signals.progress.emit) if self.with_progress else self.function())
        except Exception as exc:
            self.signals.error.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.db = Library()
        self.name_bank = NameBank(self.db.location)
        self.managed_runtime = ManagedRuntime()
        self.suno_package = None
        self.song_approved = False
        self.reviewed_song_digest = None
        self.pending_variation = None
        self.active_variation = None
        self.settings = load_settings()
        self.pool = QThreadPool.globalInstance()
        self.workers = []
        self.setWindowTitle("Plague's Music Studio · v0.3.8")
        self.resize(1150, 770)
        self.tabs = QTabWidget()
        self.activities = {}
        self.minimax_session = MiniMaxSession()
        self.last_text_device = "not yet observed"
        outer=QWidget(); outer_layout=QVBoxLayout(outer)
        outer_layout.setContentsMargins(0,0,0,0); outer_layout.setSpacing(0)
        bar=QWidget(); row=QHBoxLayout(bar); row.setContentsMargins(12,4,12,4)
        self.activity_label=QLabel('Ready'); self.activity_label.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.activity_label.setAccessibleName('Current process')
        self.activity_elapsed=QLabel(''); self.activity_elapsed.setMinimumWidth(90)
        self.activity_progress=QProgressBar(); self.activity_progress.setRange(0,0)
        self.activity_progress.setTextVisible(False); self.activity_progress.setFixedWidth(80); self.activity_progress.hide()
        self.activity_cancel=self.button('Cancel',self.cancel_active); self.activity_cancel.setEnabled(False)
        row.addWidget(self.activity_label,1); row.addWidget(self.activity_elapsed)
        row.addWidget(self.activity_progress); row.addWidget(self.activity_cancel)
        outer_layout.addWidget(bar); outer_layout.addWidget(self.tabs,1); self.setCentralWidget(outer)
        self.activity_timer=QTimer(self); self.activity_timer.setInterval(250)
        self.activity_timer.timeout.connect(self.update_activity)
        self.init_names()
        self.init_studio()
        self.init_library()
        self.init_settings()
        self.init_word_bank()
        self.init_model_manager()
        self.init_audio()
        self.refresh_artists()
        self.model_summary = QLabel()
        self.model_summary.setWordWrap(True)
        self.centralWidget().setToolTip("Songwriting, library, and secondary tools")
        self.tabs.widget(1).layout().insertWidget(1, self.model_summary)
        def model_summary(*_):
            self.model_summary.setText("Draft model: " + (self.role_models['draft'].currentText() or "not selected") + "  ·  Last text device: " + self.last_text_device)
        self.role_models['draft'].currentTextChanged.connect(model_summary)
        model_summary()
        self.tabs.setCurrentIndex(1)
        self.statusBar().showMessage("Offline name generation is ready. Connect Ollama in Settings for AI.")

    def scroll_panel(self, widget):
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(widget)
        return scroll

    def panel(self):
        outer = QWidget()
        layout = QVBoxLayout(outer)
        layout.setSpacing(8)
        layout.setContentsMargins(20, 20, 20, 20)
        return outer, layout

    def button(self, caption, action):
        b = QPushButton(caption)
        b.clicked.connect(action)
        return b

    def init_names(self):
        tab, layout = self.panel()
        form = QFormLayout()
        self.name_gender = QComboBox(); self.name_gender.addItems(GENDERS)
        self.name_style = QComboBox(); self.name_style.addItems(STYLES)
        self.name_count = QSpinBox(); self.name_count.setRange(1, 50); self.name_count.setValue(10)
        self.name_idea = QLineEdit(); self.name_idea.setPlaceholderText("Optional: blues or metal persona, band or stage nickname")
        form.addRow("Presentation", self.name_gender)
        form.addRow("Artist genre", self.name_style)
        form.addRow("How many", self.name_count)
        form.addRow("Direction", self.name_idea)
        layout.addLayout(form)
        controls = QHBoxLayout()
        controls.addWidget(self.button("Generate stage names", self.generate_names))
        controls.addWidget(self.button("Save highlighted artist", self.save_name))
        layout.addLayout(controls)
        self.name_list = QListWidget()
        self.name_list.itemDoubleClicked.connect(lambda _: self.save_name())
        layout.addWidget(self.name_list, 1)
        layout.addWidget(QLabel("Database permutations, no AI required. Edit prefixes, surnames, nicknames, bands and name patterns in Word Bank."))
        layout.addWidget(QLabel("Names are suggestions: check stage names and trademarks before publishing."))
        self.tabs.addTab(self.scroll_panel(tab), "Stage Name Lab")

    def init_studio(self):
        tab, layout = self.panel()
        title = QLabel("Songwriting studio")
        title.setObjectName("heading")
        layout.addWidget(title)
        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget(); setup = QVBoxLayout(left)
        setup.setContentsMargins(0, 0, 12, 0)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.artist_pick = QComboBox()
        self.task_pick = QComboBox(); self.task_pick.addItems([
            "Song lyrics", "Artist biography", "Artist style guide", "Album concept",
            "Three album concepts", "Suno style prompt", "Website promo"])
        self.studio_style = QComboBox(); self.studio_style.addItems(STYLES)
        for label, widget in (("&Artist", self.artist_pick), ("&Create", self.task_pick), ("&Genre / style", self.studio_style)):
            form.addRow(label, widget)
        setup.addLayout(form)
        brief_label = QLabel("Creative &brief")
        self.studio_idea = QTextEdit(); self.studio_idea.setMinimumHeight(40); self.studio_idea.setAcceptRichText(False)
        self.studio_idea.setPlaceholderText("Who is speaking? What happened? Give the song a place, a conflict, and a detail worth remembering.")
        brief_label.setBuddy(self.studio_idea); setup.addWidget(brief_label)
        setup.addWidget(self.studio_idea, 3)
        setup.addWidget(self.button("Shuffle direction", self.shuffle_variation))
        self.variation_preview = QTextEdit(); self.variation_preview.setMinimumHeight(40); self.variation_preview.setReadOnly(True)
        self.variation_preview.setPlaceholderText("Optional: shuffle a fresh story, groove and arrangement.")
        setup.addWidget(self.variation_preview, 2)
        setup.addWidget(self.button("Models and AI settings…", lambda: self.tabs.setCurrentIndex(3)))
        self.studio_idea.textChanged.connect(self.refresh_variation_brief)
        self.studio_style.currentTextChanged.connect(self.clear_variation)
        self.studio_style.currentTextChanged.connect(self.apply_genre_audio_defaults)
        right = QWidget(); editor = QVBoxLayout(right); editor.setContentsMargins(8, 0, 0, 0)
        controls = QHBoxLayout()
        self.generate_button = self.button("&Generate", self.generate_studio)
        self.generate_button.setObjectName("primary")
        self.generate_button.setShortcut("Ctrl+Return")
        self.cancel_button = self.button("Cancel", self.cancel_generation); self.cancel_button.setEnabled(False)
        controls.addWidget(self.generate_button); controls.addWidget(self.cancel_button); controls.addStretch()
        editor.addLayout(controls)
        self.review_status = QLabel("Ready. Choose your models in AI Settings, then write a brief.")
        self.review_status.setWordWrap(True); self.review_status.setAccessibleName("Generation status")
        editor.addWidget(self.review_status)
        self.suno_tabs = QTabWidget()
        self.lyrics_output = QTextEdit(); self.studio_output = QTextEdit()
        self.style_output = QTextEdit(); self.exclude_output = QTextEdit()
        self.review_details = QTextEdit(); self.review_details.setReadOnly(True)
        for name, field in (("Lyrics", self.lyrics_output), ("Style", self.style_output), ("Excludes", self.exclude_output), ("Full draft", self.studio_output), ("Review", self.review_details)):
            field.setAcceptRichText(False); field.setAccessibleName(name + " editor")
            field.setPlaceholderText("Write here, or generate a draft. Your text stays editable.")
            self.suno_tabs.addTab(field, name)
        editor.addWidget(self.suno_tabs, 1)
        actions = QHBoxLayout()
        save = self.button("&Save to library", self.save_draft); save.setShortcut("Ctrl+S")
        actions.addWidget(save); actions.addWidget(self.button("Export text…", self.export_text))
        actions.addWidget(self.button("Copy tab", lambda: QApplication.clipboard().setText(self.suno_tabs.currentWidget().toPlainText())))
        editor.addLayout(actions)
        self.save_bio_button=self.button("Use full draft as artist biography",self.save_bio)
        editor.addWidget(self.save_bio_button)
        self.save_bio_button.setVisible(self.task_pick.currentText()=='Artist biography')
        self.task_pick.currentTextChanged.connect(self.update_task_context)
        split.addWidget(left); split.addWidget(right); split.setChildrenCollapsible(False)
        left.setMinimumWidth(260); right.setMinimumWidth(400)
        split.setSizes([320, 750]); split.setStretchFactor(1, 3)
        layout.addWidget(split, 1)
        self.tabs.addTab(tab, "Songwriting")
        self.cancel_event = threading.Event()
        self.generation_running = False

    def cancel_generation(self):
        for record in self.activities.values():
            if record['cancel']==self.cancel_generation:record['pending']=True
        self.cancel_event.set()
        self.cancel_button.setEnabled(False)
        self.review_status.setText("Cancel requested. Waiting for the current model request; no further stages will run.")
        self.update_activity()

    def export_text(self):
        text = self.suno_tabs.currentWidget().toPlainText()
        if not text.strip():
            self.statusBar().showMessage("The selected editor is empty."); return
        path, _ = QFileDialog.getSaveFileName(self, "Export selected editor", "song.txt", "Text (*.txt)")
        if path:
            try:
                Path(path).write_text(text, encoding="utf-8")
                self.statusBar().showMessage("Exported " + path)
            except OSError as exc:
                QMessageBox.warning(self, "Export failed", str(exc))

    def init_library(self):
        tab, layout = self.panel()
        split = QSplitter(Qt.Orientation.Horizontal)
        self.library_list = QListWidget()
        self.library_list.currentRowChanged.connect(self.show_library_entry)
        self.library_content = QTextEdit()
        self.library_content.setReadOnly(True)
        split.addWidget(self.library_list); split.addWidget(self.library_content)
        split.setStretchFactor(1, 2)
        layout.addWidget(self.button("Refresh library", self.refresh_library))
        layout.addWidget(split, 1)
        self.tabs.addTab(self.scroll_panel(tab), "Library")

    def init_settings(self):
        tab, layout = self.panel()
        form = QFormLayout()
        self.endpoint = QLineEdit(self.settings["url"])
        self.model = QComboBox(); self.model.setEditable(True)
        self.model.setCurrentText(self.settings.get("model", ""))
        form.addRow("Ollama server URL", self.endpoint)
        form.addRow("Model Manager selection (roles below write songs)", self.model)
        layout.addLayout(form)
        layout.addWidget(self.button("Discover available local models", self.refresh_models))
        layout.addWidget(self.button("Save settings", self.persist_settings))
        self.connection_status = QLabel("Discover queries the configured Ollama service.")
        self.connection_status.setWordWrap(True)
        layout.addWidget(self.connection_status)
        layout.addWidget(QLabel("Writing uses the four selected Ollama models."))
        layout.addWidget(QLabel("For your Goodneighbor Linux server, use an SSH tunnel to its loopback Ollama port, not the Windows PC model paths."))
        layout.addWidget(QLabel("Prompts are sent to the configured endpoint. Do not expose Ollama directly to the internet."))
        self.role_models = {}
        for role in ROLES:
            selector = QComboBox(); selector.setEditable(True)
            selector.setCurrentText(self.settings.get("roles", {}).get(role, self.settings.get("model", "")))
            self.role_models[role] = selector
            form.addRow(role.capitalize() + " model", selector)
        self.threshold = QSpinBox(); self.threshold.setRange(50, 100); self.threshold.setValue(int(self.settings.get("threshold", 85)))
        self.max_rewrites = QSpinBox(); self.max_rewrites.setRange(0, 3); self.max_rewrites.setValue(int(self.settings.get("max_rewrites", 2)))
        form.addRow("Minimum audit score", self.threshold)
        form.addRow("Maximum rewrites", self.max_rewrites)
        layout.addStretch()
        self.tabs.addTab(self.scroll_panel(tab), "AI Settings")

    def show_activity_text(self, text):
        self.activity_label.setToolTip(text)
        self.activity_label.setText(self.activity_label.fontMetrics().elidedText(text,Qt.TextElideMode.ElideRight,max(100,self.activity_label.width())))

    def track_activity(self, worker, label, cancel=None):
        self.activities[worker]={'start':time.monotonic(),'stage':label,'context':label,'cancel':cancel,'pending':False}
        worker.signals.progress.connect(lambda stage: self.set_activity_stage(worker,stage))
        self.activity_progress.show(); self.activity_timer.start(); self.update_activity()
        self.generate_button.setEnabled(False); self.audio_generate.setEnabled(False); self.stinger_generate.setEnabled(False); self.stinger_keep.setEnabled(False); self.stinger_unload.setEnabled(False)

    def set_activity_stage(self, worker, stage):
        if '[Device] ' in stage:
            self.last_text_device=stage.split('[Device] ',1)[1]
            self.model_summary.setText('Draft model: '+self.role_models['draft'].currentText()+'  ·  Last text device: '+self.last_text_device)
        if worker in self.activities:
            self.activities[worker]['stage']=stage; self.update_activity()

    def update_activity(self):
        if not self.activities:return
        record=next(iter(self.activities.values()))
        seconds=int(time.monotonic()-record['start'])
        stage=record['stage']
        if stage!=record['context']:stage+=' · '+record['context']
        text=('Cancel pending — ' if record['pending'] else 'Working — ')+stage
        if len(self.activities)>1:text+=f' (+{len(self.activities)-1} other operation)'
        self.show_activity_text(text);self.statusBar().showMessage(text)
        self.activity_elapsed.setText(f'Elapsed {seconds//60:02d}:{seconds%60:02d}')
        self.activity_cancel.setEnabled(bool(record['cancel']) and not record['pending'])
        self.activity_cancel.setToolTip('Request cancellation; current text request may need to finish first.' if record['cancel'] else 'This operation cannot be canceled from the app.')

    def cancel_active(self):
        if self.activities:
            record=next(iter(self.activities.values()))
            if record['cancel'] and not record['pending']:
                record['pending']=True;record['cancel']();self.update_activity()

    def finish_activity(self, worker, outcome):
        record=self.activities.pop(worker,None)
        if self.activities:
            self.generate_button.setEnabled(False);self.audio_generate.setEnabled(False);self.stinger_generate.setEnabled(False);self.stinger_keep.setEnabled(False);self.stinger_unload.setEnabled(False)
            self.update_activity();return
        self.activity_timer.stop();self.activity_progress.hide();self.activity_cancel.setEnabled(False)
        self.generate_button.setEnabled(True);self.audio_generate.setEnabled(True);self.stinger_generate.setEnabled(True);self.stinger_keep.setEnabled(True);self.stinger_unload.setEnabled(self.stinger_keep.isChecked())
        elapsed=int(time.monotonic()-record['start']) if record else 0
        self.activity_elapsed.setText(f'Took {elapsed//60:02d}:{elapsed%60:02d}')
        self.show_activity_text(outcome);self.statusBar().showMessage(outcome)

    def busy(self, work, callback, *, log=None, with_progress=False):
        origin=self.sender()
        if isinstance(origin,QPushButton):origin.setEnabled(False)
        label=origin.text() if isinstance(origin,QPushButton) else 'Checking local backend'
        worker = Work(work, with_progress=with_progress)
        if log is not None:
            worker.signals.progress.connect(log)
        def finish(output=None,error=None):
            self.workers.remove(worker)
            if isinstance(origin,QPushButton):origin.setEnabled(True)
            if error:
                self.finish_activity(worker,'Failed: '+error)
                QMessageBox.warning(self,'Operation failed',error)
            else:
                try:callback(output)
                except Exception as exc:self.finish_activity(worker,'Failed: '+str(exc))
                else:self.finish_activity(worker,'Finished: '+label)
        worker.signals.done.connect(lambda output:finish(output=output))
        worker.signals.error.connect(lambda error:finish(error=error))
        self.workers.append(worker);self.track_activity(worker,label);self.pool.start(worker)

    def selected_model(self):
        return self.model.currentText().strip()

    def persist_settings(self):
        self.settings = {**self.settings, "url": self.endpoint.text().strip(), "model": self.selected_model(),
                         "roles": {role: selector.currentText().strip() for role, selector in self.role_models.items()},
                         "threshold": self.threshold.value(), "max_rewrites": self.max_rewrites.value()}
        save_settings(self.settings)
        self.statusBar().showMessage("Settings saved")


    def refresh_models(self):
        url = self.endpoint.text().strip()
        def display(models):
            previous = self.selected_model()
            self.model.clear(); self.model.addItems(models)
            if previous: self.model.setCurrentText(previous)
            for role, combo in self.role_models.items():
                existing = combo.currentText()
                combo.clear(); combo.addItems(models)
                if existing: combo.setCurrentText(existing)
                elif models: combo.setCurrentText(models[0])
            self.connection_status.setText(f"Found {len(models)} available model entries: {', '.join(models) or '(none)'}")
        self.busy(lambda: check_ollama_api(url, timeout=15)['models'], display)

    def generate_names(self):
        try:
            existing = [a["name"] for a in self.db.artists()]
            names = self.name_bank.generate(self.name_count.value(), self.name_gender.currentText(),
                                            self.name_style.currentText(), excluded=existing)
            self.populate_names(names)
        except (ValueError, RuntimeError) as exc:
            QMessageBox.warning(self, "Name generator", str(exc))

    def populate_names(self, names):
        self.name_list.clear(); self.name_list.addItems(names)
        self.statusBar().showMessage(f"Generated {len(names)} unique suggestions")

    def save_name(self):
        item = self.name_list.currentItem()
        if item is None:
            QMessageBox.information(self, "Select a name", "Highlight a name first."); return
        self.db.add_artist(item.text(), self.name_style.currentText())
        self.refresh_artists()
        self.statusBar().showMessage(f"Saved {item.text()}")

    def refresh_artists(self):
        previous = self.artist_pick.currentData() if self.artist_pick.count() else None
        self.artist_pick.clear(); self.artist_pick.addItem("(No artist, standalone concept)", None)
        for artist in self.db.artists():
            self.artist_pick.addItem(artist["name"], artist["id"])
        index = self.artist_pick.findData(previous)
        self.artist_pick.setCurrentIndex(index if index >= 0 else 0)
        self.refresh_library()

    def artist_context(self):
        artist_id = self.artist_pick.currentData()
        return next((a for a in self.db.artists() if a["id"] == artist_id), None)

    def clear_variation(self, _=None):
        self.pending_variation = None
        self.variation_preview.clear()

    def update_task_context(self, task):
        self.save_bio_button.setVisible(task=='Artist biography')
        self.studio_idea.setPlaceholderText('Optional artist background, personality, career details or themes. Leave blank to develop a fictional biography.' if task=='Artist biography' else ('Who is speaking? What happened? Give the song a place, a conflict, and a detail worth remembering.' if task=='Song lyrics' else 'Optional direction for '+task.lower()+'.'))
        if task != 'Song lyrics':self.variation_preview.setPlainText(OUTPUT_CONTRACTS[task])
        elif self.pending_variation:self.refresh_variation_brief()
        else:self.variation_preview.clear()

    def refresh_variation_brief(self):
        if self.task_pick.currentText() != 'Song lyrics':return
        if self.pending_variation:
            self.variation_preview.setPlainText(variation_prompt(self.pending_variation,self.studio_idea.toPlainText()))

    def shuffle_variation(self):
        if self.task_pick.currentText() != 'Song lyrics':
            self.variation_preview.setPlainText(OUTPUT_CONTRACTS[self.task_pick.currentText()]);return
        genre = self.studio_style.currentText()
        artist = self.artist_context()
        artist_id = artist['id'] if artist else None
        recent = self.db.recent_variations(genre, artist_id)
        self.pending_variation = make_variation(genre, recent)
        self.variation_preview.setPlainText(variation_prompt(self.pending_variation, self.studio_idea.toPlainText()))

    def apply_genre_audio_defaults(self, style):
        # These widgets are initialized after Studio; early signals must be ignored.
        if hasattr(self, 'audio_scale'):
            self.audio_scale.setCurrentText('minor' if is_metal(style) else 'major')

    def generate_studio(self):
        if self.generation_running or self.activities:
            return
        if any(not w.currentText().strip() for w in self.role_models.values()):
            self.review_status.setText("Choose an installed model for every role in AI Settings.")
            self.tabs.setCurrentIndex(3)
            return
        if any(w.toPlainText().strip() for w in (self.studio_output, self.lyrics_output, self.style_output, self.exclude_output)):
            if QMessageBox.question(self, "Replace current draft?", "Save or export your edits first. Replace the current editors when generation succeeds?") != QMessageBox.StandardButton.Yes:
                return
        self.generation_running = True
        self.cancel_event.clear()
        self.generate_button.setEnabled(False); self.cancel_button.setEnabled(True)
        for widget in (self.artist_pick, self.task_pick, self.studio_style, self.studio_idea, self.suno_tabs):
            widget.setEnabled(False)
        task = self.task_pick.currentText()
        style = self.studio_style.currentText()
        idea = self.studio_idea.toPlainText()
        artist = self.artist_context()
        artist_id = artist['id'] if artist else None
        url = self.endpoint.text().strip()
        roles = {role: widget.currentText().strip() for role, widget in self.role_models.items()}
        threshold, attempts = self.threshold.value(), self.max_rewrites.value()
        plan = self.pending_variation or make_variation(style, self.db.recent_variations(style, artist_id))
        self.pending_variation = None
        self.active_variation = (style, artist_id, plan)
        self.variation_preview.setPlainText(variation_prompt(plan, idea) if task == "Song lyrics" else OUTPUT_CONTRACTS[task])
        self.review_status.setText("Curation in progress. Research → Draft → Edit → Independent Audit.")
        if task == "Song lyrics":
            self.song_approved = False
            self.reviewed_song_digest = None
            self.suno_package = None
        prior_songs = self.db.recent_song_samples(artist_id) if task == 'Song lyrics' else []
        worker = Work(lambda: run_curation(task, style, artist, idea, url, roles,
            threshold=threshold, max_rewrites=attempts, variation=plan, prior_songs=prior_songs,
            cancelled=self.cancel_event.is_set, notify=worker.signals.progress.emit))
        def finish(result=None, error=None):
            self.generation_running = False
            self.generate_button.setEnabled(True); self.cancel_button.setEnabled(False)
            for widget in (self.artist_pick, self.task_pick, self.studio_style, self.studio_idea, self.suno_tabs):
                widget.setEnabled(True)
            self.workers.remove(worker)
            if self.cancel_event.is_set():
                self.active_variation = None
                self.review_status.setText("Canceled. Previous draft preserved.")
            elif error:
                self.active_variation = None
                self.review_details.setPlainText(error)
                self.review_status.setText("Generation failed: " + error[:180] + (" — see Review" if len(error) > 180 else ""))
            else:
                self.display_curated(result)
            outcome='Canceled. Previous draft preserved.' if self.cancel_event.is_set() else ('Failed: '+error if error else 'Finished: '+self.review_status.text())
            if error and 'timed out' in error.lower():
                outcome='Timed out: '+error+' — Check this role in AI Settings. Prior draft preserved.'
                self.review_status.setText(outcome)
            self.finish_activity(worker,outcome)
        worker.signals.progress.connect(lambda status: None if self.cancel_event.is_set() else self.review_status.setText(status))
        worker.signals.done.connect(lambda result: finish(result=result))
        worker.signals.error.connect(lambda error: finish(error=error))
        self.workers.append(worker); self.track_activity(worker,'Songwriting via '+url,self.cancel_generation); self.pool.start(worker)


    def display_curated(self, result):
        if self.active_variation:
            style, artist_id, plan = self.active_variation
            self.db.record_variation(style, artist_id, plan)
            self.active_variation = None
        status = "APPROVED" if result.approved else "NEEDS REVISION"
        self.review_status.setText(f"{self.task_pick.currentText()} · {status} · {result.score}/100. Read the Review tab for feedback.")
        self.review_details.setPlainText(result.feedback)
        self.studio_output.setPlainText(result.content)
        if result.suno:
            self.suno_package = result.suno
            self.song_approved = bool(result.approved)
            self.reviewed_song_digest = hashlib.sha256(export_suno(result.suno).encode("utf-8")).hexdigest()
            self.suno_tabs.setCurrentIndex(0)
            self.lyrics_output.setPlainText(result.suno.lyrics)
            self.style_output.setPlainText(result.suno.style)
            self.exclude_output.setPlainText(result.suno.exclude_styles)
        else:
            # Non-song artifacts and rejected song formats retain existing song fields.
            self.suno_tabs.setCurrentIndex(3)
            if self.task_pick.currentText() == 'Song lyrics':
                self.review_status.setText('No new lyrics delivered. Raw response is in Full draft; see Review for the format error. Previous lyrics preserved.')

        for field in (self.studio_output, self.lyrics_output, self.style_output, self.exclude_output):
            field.document().setModified(bool(field.toPlainText()))

    def save_draft(self):
        if self.task_pick.currentText() == "Song lyrics" and self.suno_package:
            body = export_suno(self.current_suno())
        elif self.task_pick.currentText() == "Song lyrics":
            body = self.lyrics_output.toPlainText().strip() or self.studio_output.toPlainText().strip()
        else:
            body = self.studio_output.toPlainText().strip()
        if not body:
            QMessageBox.information(self, "Nothing to save", "Generate or write some content first."); return
        self.db.add_draft(self.artist_pick.currentData(), self.task_pick.currentText(), body)
        self.refresh_library()
        if self.task_pick.currentText() == "Song lyrics" and self.suno_package:
            saved_fields = (self.lyrics_output, self.style_output, self.exclude_output)
        elif self.task_pick.currentText() == "Song lyrics" and self.lyrics_output.toPlainText().strip():
            saved_fields = (self.lyrics_output,)
        else:
            saved_fields = (self.studio_output,)
        for field in saved_fields:
            field.document().setModified(False)
        self.statusBar().showMessage("Draft saved")

    def save_bio(self):
        artist_id = self.artist_pick.currentData()
        if not artist_id:
            QMessageBox.information(self, "Select artist", "Select a saved artist first."); return
        text = self.studio_output.toPlainText().strip()
        if not text:
            return
        if "lyrics" in extract_json(text):
            QMessageBox.warning(self,"Wrong artifact","The full draft contains song JSON, not an artist biography. It has not been saved as a biography."); return
        self.db.set_bio(artist_id, text)
        self.refresh_library()
        self.statusBar().showMessage("Artist biography updated")

    def refresh_library(self):
        self.entries = []
        self.library_list.clear()
        for artist in self.db.artists():
            self.library_list.addItem("ARTIST  ·  " + artist["name"])
            self.entries.append(f"{artist['name']}\nStyle: {artist['style']}\n\n{artist['bio']}")
        for draft in self.db.drafts():
            self.library_list.addItem(f"DRAFT  ·  {draft['task']} · #{draft['id']}")
            self.entries.append(draft["content"])

    def current_suno(self):
        original = self.suno_package
        if original is None:
            raise ValueError("Generate curated lyrics first")
        return SunoPackage(title=original.title, lyrics=self.lyrics_output.toPlainText(),
                           style=self.style_output.toPlainText(), exclude_styles=self.exclude_output.toPlainText())

    def init_word_bank(self):
        tab, layout = self.panel()
        layout.addWidget(QLabel("Edit weighted stage-name components for both blues and metal: first names, nicknames, prefixes, surnames, suffixes and bands."))
        form = QFormLayout()
        self.part_kind = QComboBox(); self.part_kind.addItems(KINDS)
        self.part_value = QLineEdit(); self.part_value.setPlaceholderText("e.g. Blue River")
        self.part_gender = QComboBox(); self.part_gender.addItems(GENDERS)
        self.part_style = QComboBox(); self.part_style.addItems(("Any", *STYLES))
        self.part_weight = QSpinBox(); self.part_weight.setRange(1, 20); self.part_weight.setValue(1)
        for title, w in (("Component type", self.part_kind), ("Text", self.part_value),
                         ("Presentation", self.part_gender), ("Blues tradition", self.part_style), ("Weight", self.part_weight)):
            form.addRow(title, w)
        layout.addLayout(form)
        controls = QHBoxLayout()
        controls.addWidget(self.button("Add component", self.add_component))
        controls.addWidget(self.button("Remove selected component", self.remove_component))
        layout.addLayout(controls)
        self.part_list = QListWidget(); layout.addWidget(self.part_list, 1)
        self.pattern_value = QLineEdit(); self.pattern_value.setPlaceholderText('{prefix} {first} "{nickname}" {last}')
        layout.addWidget(self.pattern_value)
        controls = QHBoxLayout()
        controls.addWidget(self.button("Add name pattern", self.add_pattern))
        controls.addWidget(self.button("Remove selected pattern", self.remove_pattern))
        layout.addLayout(controls)
        self.pattern_list = QListWidget(); layout.addWidget(self.pattern_list, 1)
        self.part_kind.currentIndexChanged.connect(self.refresh_word_bank)
        self.refresh_word_bank()
        self.tabs.addTab(self.scroll_panel(tab), "Word Bank")

    def refresh_word_bank(self, *_):
        self.part_list.clear()
        for item in self.name_bank.parts(self.part_kind.currentText()):
            text = f"{item['value']}  ·  {item['gender']} / {item['style']}  ·  weight {item['weight']}"
            self.part_list.addItem(text)
            self.part_list.item(self.part_list.count()-1).setData(Qt.ItemDataRole.UserRole, item['id'])
        self.pattern_list.clear()
        for item in self.name_bank.patterns():
            self.pattern_list.addItem(f"{item['pattern']}  ·  weight {item['weight']}")
            self.pattern_list.item(self.pattern_list.count()-1).setData(Qt.ItemDataRole.UserRole, item['id'])

    def add_component(self):
        try:
            self.name_bank.add(self.part_kind.currentText(), self.part_value.text(),
                               self.part_gender.currentText(), self.part_style.currentText(), self.part_weight.value())
            self.part_value.clear(); self.refresh_word_bank()
        except Exception as exc:
            QMessageBox.warning(self, "Component", str(exc))

    def remove_component(self):
        item = self.part_list.currentItem()
        if item and QMessageBox.question(self, "Remove word", "Delete this name component?") == QMessageBox.StandardButton.Yes:
            self.name_bank.remove(item.data(Qt.ItemDataRole.UserRole)); self.refresh_word_bank()

    def add_pattern(self):
        try:
            self.name_bank.add_pattern(self.pattern_value.text())
            self.pattern_value.clear(); self.refresh_word_bank()
        except Exception as exc:
            QMessageBox.warning(self, "Name pattern", str(exc))

    def remove_pattern(self):
        item = self.pattern_list.currentItem()
        if item and QMessageBox.question(self, "Remove pattern", "Delete this name template?") == QMessageBox.StandardButton.Yes:
            self.name_bank.remove_pattern(item.data(Qt.ItemDataRole.UserRole)); self.refresh_word_bank()

    def init_model_manager(self):
        tab, layout = self.panel()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.addWidget(QLabel("Discover existing models here or connect to an Ollama service over SSH. Ollama model files are not the same as running models."))
        box.addWidget(QLabel("Ollama executables on this computer:"))
        self.runtime_list = QListWidget()
        self.runtime_list.setMaximumHeight(105)
        box.addWidget(self.runtime_list)
        box.addWidget(QLabel("Available model directories (select an Ollama store for the private runtime):"))
        self.stores_list = QListWidget()
        self.stores_list.setMaximumHeight(145)
        box.addWidget(self.stores_list)
        row = QHBoxLayout()
        row.addWidget(self.button("Find models and runtimes", self.locate_models))
        row.addWidget(self.button("Choose model directory...", self.choose_model_directory))
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.button("Install verified Ollama", self.install_ollama))
        row.addWidget(self.button("Start Ollama with selected models", self.start_ollama))
        row.addWidget(self.button("Stop private Ollama", self.stop_ollama))
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(self.button("Connect to configured Ollama URL", self.connect_existing_ollama))
        row.addWidget(self.button("Try default localhost:11434", self.connect_default_ollama))
        box.addLayout(row)
        form = QFormLayout()
        self.pull_name = QLineEdit()
        self.pull_name.setPlaceholderText("qwen3:4b or gemma3:4b")
        self.gguf_path = QLineEdit()
        self.gguf_path.setPlaceholderText("Existing local GGUF file")
        self.import_name = QLineEdit()
        self.import_name.setPlaceholderText("name:tag")
        form.addRow("Model to download", self.pull_name)
        form.addRow("GGUF to import", self.gguf_path)
        form.addRow("Import model name", self.import_name)
        box.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(self.button("Download model", self.pull_new_model))
        row.addWidget(self.button("Verify selected model", self.verify_selected_model))
        row.addWidget(self.button("Browse GGUF...", self.pick_gguf))
        row.addWidget(self.button("Import GGUF", self.import_gguf))
        box.addLayout(row)
        self.runtime_log = QTextEdit()
        self.runtime_log.setReadOnly(True)
        self.runtime_log.setMinimumHeight(150)
        box.addWidget(self.runtime_log)
        box.addWidget(QLabel("App-managed Ollama runs at http://127.0.0.1:11535. Remote Goodneighbor models require a working server connection, not filesystem scanning."))
        scroll.setWidget(widget)
        layout.addWidget(scroll)
        self.tabs.addTab(tab, "Model Manager")
        self.extra_model_paths = []
        self.locate_models()

    def log_manager(self, message):
        self.runtime_log.append(str(message))

    def chosen_store(self):
        item = self.stores_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def choose_model_directory(self):
        chosen = QFileDialog.getExistingDirectory(self, "Choose model directory", str(Path.home()))
        if chosen:
            if chosen not in self.extra_model_paths:
                self.extra_model_paths.insert(0, chosen)
            self.locate_models(chosen)

    def locate_models(self, preferred=None):
        wanted = preferred if isinstance(preferred,str) else self.chosen_store()
        self.runtime_list.clear()
        self.stores_list.clear()
        for executable in known_executables():
            self.runtime_list.addItem(str(executable))
        for info in known_model_stores(self.extra_model_paths):
            tags = info.get('models',[])
            gguf = info.get('gguf',[])
            label = f"{info['path']} (Ollama: {len(tags)} tags, GGUF: {len(gguf)} files)"
            if not info['readable']:
                label += " [permission denied]"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, info['path'])
            item.setToolTip("\n".join((tags+gguf)[:30]) or "No recognized model manifests; this could be a different model format.")
            self.stores_list.addItem(item)
            if wanted == info['path']:
                self.stores_list.setCurrentItem(item)
            if tags:
                self.log_manager(f"Offline Ollama manifests at {info['path']}: {', '.join(tags[:15])}")
                for model_name in tags:
                    if self.model.findText(model_name)<0:
                        self.model.addItem(model_name)
            if gguf and not self.gguf_path.text():
                self.gguf_path.setText(gguf[0])
        self.log_manager(f"Detected {self.runtime_list.count()} runtime(s), {self.stores_list.count()} model store(s).")
        if not self.stores_list.count():
            self.log_manager("No local models found. Browse a folder or connect to Ollama running on the server.")
        if not self.runtime_list.count():
            self.log_manager("No local Ollama binary found. Install a managed runtime, or connect to a running Docker/server instance.")

    def selected_executable(self):
        item = self.runtime_list.currentItem()
        return item.text() if item else (str(known_executables()[0]) if known_executables() else '')

    def install_ollama(self):
        if QMessageBox.question(self, "Install Ollama", "Download the official SHA-256 verified Ollama runtime into your user directory? May exceed 1 GB.") != QMessageBox.StandardButton.Yes:
            return
        self.log_manager("Starting verified Ollama download...")
        def installed(path):
            self.log_manager("Installed Ollama: " + path)
            self.locate_models()
            for i in range(self.runtime_list.count()):
                if self.runtime_list.item(i).text() == path:
                    self.runtime_list.setCurrentRow(i)
                    break
            self.start_ollama()
        self.busy(lambda progress: install_managed_runtime(progress), installed,
                  log=self.log_manager, with_progress=True)

    def connect_existing_ollama(self):
        url = self.endpoint.text().strip()
        def connected(result):
            self.log_manager(f"Connected to {result['url']}: {len(result['models'])} model(s)")
            self.refresh_models()
        self.busy(lambda: check_ollama_api(url), connected, log=self.log_manager)

    def connect_default_ollama(self):
        self.endpoint.setText("http://127.0.0.1:11434")
        self.connect_existing_ollama()

    def start_ollama(self):
        exe = self.selected_executable()
        if not exe:
            QMessageBox.warning(self, "Ollama required", "No local Ollama executable. Install it, or connect to your existing server.")
            return
        store = self.chosen_store() or str(app_models_dir())
        if not self.chosen_store():
            Path(store).mkdir(parents=True, exist_ok=True)
        if self.chosen_store() and not ((Path(store)/'manifests').is_dir() or (Path(store)/'blobs').is_dir()):
            QMessageBox.warning(self, "Not an Ollama store", "That directory holds other model formats. Import a GGUF or select a real Ollama model store.")
            return
        if not os.access(store,os.W_OK):
            QMessageBox.warning(self, "Model permissions", f"Cannot write to {store}. Connect to the existing system/Docker Ollama API or choose a writable store.")
            return
        self.log_manager(f"Starting {exe} with models in {store}")
        def ready(url):
            self.endpoint.setText(url)
            self.log_manager("Private Ollama ready: " + url)
            self.refresh_models()
        self.busy(lambda: self.managed_runtime.start(exe,store), ready, log=self.log_manager)

    def stop_ollama(self):
        self.managed_runtime.stop()
        self.log_manager("Stopped only the private Ollama process; system and Docker processes are untouched.")

    def pull_new_model(self):
        name = self.pull_name.text().strip()
        url = self.endpoint.text().strip()
        if not name:
            QMessageBox.warning(self, "Model required", "Enter a model tag, such as qwen3:4b.")
            return
        if QMessageBox.question(self,"Download model",f"Pull {name} to {url}? This could require several GB of storage.") != QMessageBox.StandardButton.Yes:
            return
        self.log_manager(f"Downloading {name} from Ollama at {url}")
        self.busy(lambda progress: pull_model(url,name,progress),
                  lambda models: (self.log_manager("Downloaded model: "+name), self.refresh_models()),
                  log=self.log_manager, with_progress=True)

    def verify_selected_model(self):
        if not self.selected_model():
            QMessageBox.warning(self,"Select model","Choose a model in AI Settings first.")
            return
        self.busy(lambda: verify_model(self.endpoint.text().strip(),self.selected_model()),
                  lambda result: self.log_manager("Verified model: "+str(result)),log=self.log_manager)


    def pick_gguf(self):
        path, _ = QFileDialog.getOpenFileName(self, "Locate a GGUF model", str(Path.home()), "GGUF Models (*.gguf)")
        if path:
            self.gguf_path.setText(path)

    def import_gguf(self):
        exe = self.selected_executable()
        if not exe:
            QMessageBox.warning(self,"Ollama client needed","Install Ollama first to import a local GGUF. Existing server models only require a connection.")
            return
        url = self.endpoint.text().strip()
        src = self.gguf_path.text().strip()
        name = self.import_name.text().strip()
        if not src or not name:
            QMessageBox.warning(self,"Model details required","Choose a GGUF file and enter an import name.")
            return
        if QMessageBox.question(self,"Import model",f"Import {Path(src).name} as {name} into {url}?") != QMessageBox.StandardButton.Yes:
            return
        self.busy(lambda: import_local_gguf(url,exe,src,name),
                  lambda info: (self.log_manager("Imported "+str(info)),self.refresh_models()),log=self.log_manager)

    def init_audio(self):
        tab,layout=self.panel()
        stinger = QGroupBox("Short Metal Stinger")
        stinger_controls = QFormLayout(stinger)
        self.stinger_style = QComboBox()
        self.stinger_style.setAccessibleName("Metal stinger style")
        for key, (name, _, _, _) in STINGER_STYLES.items():
            self.stinger_style.addItem(name, key)
        self.stinger_seconds = QComboBox()
        self.stinger_seconds.setAccessibleName("Metal stinger target length")
        for seconds in STINGER_TARGETS:
            self.stinger_seconds.addItem("Up to 30 seconds" if seconds == 30 else f"About {seconds} seconds", seconds)
        self.stinger_seconds.setCurrentIndex(1)
        stinger_controls.addRow("Riff style", self.stinger_style)
        stinger_controls.addRow("Target length", self.stinger_seconds)
        self.stinger_generate = self.button("Generate instrumental stinger", self.render_stinger)
        stinger_note = QLabel("Uses local MiniMax and the output settings below, not your song draft. "
                              "Length is approximate with a 30-second cap. Listen before using.")
        stinger_note.setWordWrap(True)
        stinger_controls.addRow(stinger_note)
        stinger_controls.addRow(self.stinger_generate)
        self.stinger_keep = QCheckBox("Keep MiniMax loaded")
        self.stinger_keep.setToolTip("Keeps this app’s worker loaded until you unload it or exit. It may hold RAM and VRAM between renders.")
        self.stinger_keep.toggled.connect(self.toggle_minimax_standby)
        self.stinger_unload = self.button("Unload MiniMax",self.unload_minimax)
        self.stinger_unload.setEnabled(False)
        stinger_controls.addRow(self.stinger_keep,self.stinger_unload)
        layout.addWidget(stinger)

        layout.addWidget(QLabel("Full song: uses the Lyrics and Style tabs and the selected audio engine."))
        form=QFormLayout()
        self.audio_engine=QComboBox(); self.audio_engine.addItems(["ACE-Step 1.5","MiniMax Music 3 (local)"])
        self.audio_engine_note=QLabel(); self.audio_engine_note.setWordWrap(True)
        layout.addWidget(self.audio_engine_note)
        self.ace_mode=QComboBox(); self.ace_mode.addItems(["server","cli"])
        self.ace_url=QLineEdit("http://127.0.0.1:8080")
        self.ace_lm=QLineEdit("/opt/gnb-song-audio/ace-lm")
        self.ace_synth=QLineEdit("/opt/gnb-song-audio/ace-synth")
        self.ace_models=QLineEdit("/var/lib/gnb-song-audio/models")
        self.ace_device=QLineEdit("Vulkan0")
        self.audio_bpm=QSpinBox(); self.audio_bpm.setRange(45,260); self.audio_bpm.setValue(72)
        self.audio_meter=QComboBox(); self.audio_meter.addItems(["Auto from Style","2","3","4","6"])
        self.audio_meter.setToolTip("ACE stores only a numerator, not a denominator. Auto lets its language model resolve a supported value. Keep shuffle/12/8 detail in Style; exact adherence is not guaranteed.")
        self.audio_seconds=QSpinBox(); self.audio_seconds.setRange(30,600); self.audio_seconds.setValue(210)
        self.audio_key=QComboBox(); self.audio_key.addItems(["E","A","G","C","D","F","B"])
        self.audio_scale=QComboBox(); self.audio_scale.addItems(["major","minor"])
        self.audio_scale.setCurrentText('major')
        self.audio_format=QComboBox(); self.audio_format.addItems(FORMATS.keys())
        self.audio_folder=QLineEdit(str(paths()/"rendered-songs"))
        output_row=QWidget()
        output_layout=QHBoxLayout(output_row); output_layout.setContentsMargins(0,0,0,0)
        output_layout.addWidget(self.audio_folder,1)
        choose_output=self.button("Choose folder…",self.browse_audio_folder)
        choose_output.setToolTip("Change where new audio renders are saved")
        output_layout.addWidget(choose_output)
        self.audio_folder.setAccessibleName("Output directory")
        self.ffmpeg_path=QLineEdit("ffmpeg")
        self.ffprobe_path=QLineEdit("ffprobe")
        for title,w in (("Audio engine",self.audio_engine),("ACE backend",self.ace_mode),("ACE API (local SSH tunnel)",self.ace_url),
                       ("ACE language binary",self.ace_lm),("ACE synthesis binary",self.ace_synth),
                       ("ACE model directory",self.ace_models),("GPU device",self.ace_device),
                       ("BPM (numeric request)",self.audio_bpm),("Meter numerator",self.audio_meter),("Requested duration seconds",self.audio_seconds),
                       ("Key",self.audio_key),("Scale",self.audio_scale),("Export format",self.audio_format),
                       ("Output directory",output_row),("FFmpeg",self.ffmpeg_path),
                       ("FFprobe",self.ffprobe_path)):
            form.addRow(title,w)
        layout.addLayout(form)
        self.audio_form=form
        buttons=QHBoxLayout()
        self.style_timing_button=self.button("Use timing from Style", self.use_style_timing)
        buttons.addWidget(self.style_timing_button)
        open_output=self.button("Open output folder",self.open_audio_folder)
        open_output.setToolTip("Open the current output folder in your file manager")
        buttons.addWidget(open_output)
        buttons.addWidget(self.button("Verify selected engine + FFmpeg", self.verify_audio))
        self.audio_generate = self.button("Generate music + vocals", self.render_audio)
        buttons.addWidget(self.audio_generate)
        self.audio_cancel = self.button("Cancel render", self.cancel_audio)
        self.audio_cancel.setEnabled(False); buttons.addWidget(self.audio_cancel)
        buttons.addWidget(self.button("Save audio settings", self.save_audio_settings))
        layout.addLayout(buttons)
        self.audio_log=QTextEdit(); self.audio_log.setReadOnly(True); self.audio_log.setMaximumHeight(145)
        layout.addWidget(self.audio_log)
        self.tabs.addTab(self.scroll_panel(tab),"Music Production")
        self.audio_cancel_event = threading.Event()
        self.audio_fields = {
            'engine': self.audio_engine, 'mode': self.ace_mode, 'server_url': self.ace_url, 'lm_executable': self.ace_lm,
            'synth_executable': self.ace_synth, 'model_dir': self.ace_models, 'device': self.ace_device,
            'bpm': self.audio_bpm, 'timesignature':self.audio_meter, 'seconds': self.audio_seconds, 'key': self.audio_key,
            'scale': self.audio_scale, 'output_format': self.audio_format,
            'output_directory': self.audio_folder, 'ffmpeg': self.ffmpeg_path, 'ffprobe': self.ffprobe_path}
        defaults = {'mode':'cli', 'lm_executable':str(Path.home()/'.local/share/plagues-music-studio-app/audio-runtime/de858d8/ace-lm'),
            'synth_executable':str(Path.home()/'.local/share/plagues-music-studio-app/audio-runtime/de858d8/ace-synth'),
            'model_dir':'/srv/ai/models/music/ace-step-1.5', 'seconds':30}
        for key,value in {**defaults, **self.settings.get('audio',{})}.items():
            field=self.audio_fields.get(key)
            if isinstance(field,QSpinBox): field.setValue(int(value))
            elif isinstance(field,QComboBox): field.setCurrentText(str(value))
            elif isinstance(field,QLineEdit): field.setText(str(value))

        self.audio_engine.currentIndexChanged.connect(self.update_audio_engine)
        self.update_audio_engine()

    def update_audio_engine(self):
        minimax=self.audio_engine.currentIndex()==1
        for field in (self.ace_mode,self.ace_url,self.ace_lm,self.ace_synth,self.ace_models,self.ace_device,
                      self.audio_bpm,self.audio_meter,self.audio_key,self.audio_scale,self.style_timing_button):
            field.setEnabled(not minimax)
        self.audio_form.labelForField(self.audio_seconds).setText('Maximum duration seconds (30–360)' if minimax else 'Requested duration seconds')
        self.audio_engine_note.setText(
            'MiniMax Music 3: local ROCm full-song generation from Lyrics and Style, including section tags and arrangement. Duration is a maximum, not a guarantee: output can be much shorter. Put tempo, meter, key and exclusions in Style. Separate Exclude Styles, reference audio/stems and ACE controls are not supported. No automatic downloads.'
            if minimax else 'ACE-Step remains the default. Uses its numeric timing and local Vulkan settings.')

    def save_audio_settings(self):
        self.settings['audio'] = {**self.settings.get('audio',{}), **{key: field.value() if isinstance(field,QSpinBox)
            else field.currentText() if isinstance(field,QComboBox) else field.text()
            for key,field in self.audio_fields.items()}}
        save_settings(self.settings)
        self.statusBar().showMessage('Audio settings saved')

    def browse_audio_folder(self):
        folder=QFileDialog.getExistingDirectory(self,"Choose music output directory",self.audio_folder.text())
        if folder: self.audio_folder.setText(folder)

    def open_audio_folder(self):
        location=self.audio_folder.text().strip()
        if not location:
            QMessageBox.information(self,"No output folder","Choose an output folder first.")
            return
        try:
            folder=Path(location).expanduser().absolute()
            is_dir=folder.is_dir()
        except (OSError,RuntimeError,ValueError):
            is_dir=False
        if not is_dir:
            QMessageBox.information(self,"Output folder not found",
                "Choose an existing folder or generate a render to create the configured folder.")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            QMessageBox.warning(self,"Could not open output folder",
                "Your desktop did not accept the request to open the file manager.")

    def music_config(self):
        return MusicConfig(auto_filename=self.suno_package is None,engine='minimax' if self.audio_engine.currentIndex()==1 else 'ace',mode=self.ace_mode.currentText(),server_url=self.ace_url.text().strip(),
            lm_executable=self.ace_lm.text().strip(),synth_executable=self.ace_synth.text().strip(),
            model_dir=self.ace_models.text().strip(),device=self.ace_device.text().strip(),
            bpm=self.audio_bpm.value(),timesignature=self.audio_meter.currentText() if self.audio_meter.currentText().isdigit() else "",seconds=self.audio_seconds.value(),key=self.audio_key.currentText(),scale=self.audio_scale.currentText(),
            output_format=self.audio_format.currentText(),ffmpeg=self.ffmpeg_path.text().strip(),
            ffprobe=self.ffprobe_path.text().strip())

    def use_style_timing(self):
        if self.activities:return
        timing=caption_timing(self.style_output.toPlainText())
        if len(timing['bpms'])==1 and 45<=timing['bpms'][0]<=260:self.audio_bpm.setValue(timing['bpms'][0])
        else:
            self.audio_log.append('Style has no single supported BPM value. Numeric BPM unchanged.');return
        if len(timing['meters'])==1 and timing['meters'][0][0] in ('2','3','4','6'):
            self.audio_meter.setCurrentText(timing['meters'][0][0])
        else:self.audio_meter.setCurrentText('Auto from Style')
        self.audio_log.append('Timing controls updated from Style. Caption unchanged; compound meter detail remains in the caption. Save audio settings to persist.')

    def audio_preflight_choice(self, warnings):
        dialog=QMessageBox(self);dialog.setWindowTitle('Review audio duration and timing')
        dialog.setText('\n\n'.join(warnings))
        adjust=dialog.addButton('Adjust duration / timing',QMessageBox.ButtonRole.ActionRole)
        proceed=dialog.addButton('Proceed unchanged',QMessageBox.ButtonRole.AcceptRole)
        dialog.addButton(QMessageBox.StandardButton.Cancel);dialog.setDefaultButton(adjust);dialog.exec()
        return 'adjust' if dialog.clickedButton() is adjust else ('proceed' if dialog.clickedButton() is proceed else 'cancel')

    def verify_audio(self):
        conf=self.music_config()
        self.busy(lambda: (verify_audio_engine(conf),check_tool(conf.ffmpeg),check_tool(conf.ffprobe)),
                  lambda result: self.audio_log.append('Verified: '+str(result)))

    def cancel_audio(self):
        self.audio_cancel_event.set();self.audio_cancel.setEnabled(False)
        self.audio_log.append('Cancel requested; stopping this app’s current render before releasing its lock.')
        for record in self.activities.values():
            if record['cancel']==self.cancel_audio:record['pending']=True
        self.update_activity()

    def render_audio(self):
        if self.activities:return
        lyrics=self.lyrics_output.toPlainText().strip()
        style=self.style_output.toPlainText().strip()
        if not lyrics or not style:
            QMessageBox.warning(self,"Lyrics and style required","Fill in the Lyrics and Style tabs before generating music and vocals.")
            return
        pkg=SunoPackage(title=self.suno_package.title if self.suno_package else 'Studio song',
            lyrics=lyrics,style=style,exclude_styles=self.exclude_output.toPlainText())
        if not self.song_approved or hashlib.sha256(export_suno(pkg).encode('utf-8')).hexdigest()!=self.reviewed_song_digest:
            if QMessageBox.question(self,'Review lyrics and style','These fields have not passed the model audit. Have you reviewed them and want to render this version?')!=QMessageBox.StandardButton.Yes:
                return
        conf=self.music_config(); folder=self.audio_folder.text().strip()
        if conf.engine=='ace' and conf.mode!='cli':
            QMessageBox.warning(self,'Use CLI backend','The recovered runtime uses CLI mode. The server protocol is not qualified for this release.')
            return
        checks=audio_preflight(pkg,conf)
        if checks['warnings']:
            choice=self.audio_preflight_choice(checks['warnings'])
            if choice!='proceed':
                if choice=='adjust':
                    self.tabs.setCurrentIndex(self.tabs.count()-1);self.audio_seconds.setFocus()
                    self.audio_log.append('Render not started. Adjust duration/timing, or edit the lyrics/Style, then generate again.')
                return
            self.audio_log.append('Preflight warnings acknowledged; lyrics and controls sent unchanged: '+' | '.join(checks['warnings']))
        if not self.allow_competing_render("the full-song render"):
            return
        self.start_audio_work(lambda progress, canceled: generate_song(pkg,conf,folder,progress,canceled),
                              'Rendering music and vocals.',
                              'MiniMax Music 3 / ROCm' if conf.engine=='minimax' else 'ACE-Step / '+conf.device)

    def render_stinger(self):
        if self.activities:
            return
        folder = self.audio_folder.text().strip()
        if not folder:
            QMessageBox.information(self, "No output folder", "Choose an output folder first.")
            return
        style = self.stinger_style.currentData()
        seconds = self.stinger_seconds.currentData()
        conf = self.music_config()
        warm = self.minimax_session if self.stinger_keep.isChecked() else None
        self.start_audio_work(lambda progress, canceled: generate_metal_stinger(style,seconds,conf,folder,progress,canceled,
                                                                                **({'warm_session':warm} if warm else {})),
                              'Rendering an instrumental stinger. Song draft and settings are unchanged.',
                              'MiniMax metal stinger / ROCm', warm=bool(warm))

    def toggle_minimax_standby(self, checked):
        if not checked and not self.activities:
            self.minimax_session.close()
        self.stinger_unload.setEnabled(checked and not self.activities)

    def unload_minimax(self):
        if not self.activities:
            self.stinger_keep.setChecked(False)
            self.audio_log.append('MiniMax standby unloaded.')

    def allow_competing_render(self, operation):
        if not self.minimax_session.has_worker():
            return True
        decision = QMessageBox.question(
            self, "MiniMax is still loaded",
            f"Unload MiniMax and start {operation}? Choose Cancel to leave it loaded.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if decision != QMessageBox.StandardButton.Yes:
            return False
        self.unload_minimax()
        return True

    def start_audio_work(self, render, message, label, *, warm=False):
        self.audio_cancel_event.clear()
        self.audio_cancel.setEnabled(True)
        self.audio_log.append(message + ' Maximum work time: 15 minutes. Cancel stops this app’s render only.')
        worker=Work(lambda: render(worker.signals.progress.emit,self.audio_cancel_event.is_set))
        def finish(message):
            self.audio_log.append(message)
            self.audio_cancel.setEnabled(False)
            self.workers.remove(worker)
            self.finish_activity(worker,'Canceled: audio render stopped.' if self.audio_cancel_event.is_set() else message)
        worker.signals.progress.connect(self.audio_log.append)
        def done(result):
            available = result.get('stinger',{}).get('warm_next_take',False)
            if warm and (not available or self.audio_cancel_event.is_set()):
                self.minimax_session.close()
                self.stinger_keep.setChecked(False)
            if warm and available and not self.audio_cancel_event.is_set():
                self.audio_log.append('MiniMax kept loaded. Use Unload MiniMax to free its memory.')
            finish(render_summary(result))
        def error(message):
            if warm:
                self.stinger_keep.setChecked(False)
            finish('Render stopped: '+message)
        worker.signals.done.connect(done)
        worker.signals.error.connect(error)
        self.workers.append(worker); self.track_activity(worker,label,self.cancel_audio); self.pool.start(worker)

    def closeEvent(self, event):
        if self.workers:
            self.statusBar().showMessage("Wait for the active operation to finish; cancel songwriting first if needed.")
            event.ignore(); return
        if any(w.document().isModified() for w in (self.studio_output, self.lyrics_output, self.style_output, self.exclude_output)):
            if QMessageBox.question(self, "Unsaved edits", "Close without saving your editor changes?") != QMessageBox.StandardButton.Yes:
                event.ignore(); return
        self.minimax_session.close()
        self.managed_runtime.stop()
        self.name_bank.close()
        super().closeEvent(event)

    def show_library_entry(self, index):
        self.library_content.setPlainText(self.entries[index] if 0 <= index < len(self.entries) else "")


STYLE = """
QWidget { background: #0d1117; color: #f3f6fc; font-size: 14px; }
QLabel#heading { font-size: 23px; font-weight: bold; }
QLineEdit, QTextEdit, QListWidget, QComboBox, QSpinBox {
 background: #151e2b; border: 1px solid #35465f; border-radius: 5px;
 padding: 6px; selection-background-color: #246ac7; }
QTextEdit { padding: 12px; }
QPushButton { background: #1b2b40; border: 1px solid #365372;
 border-radius: 5px; padding: 8px 12px; }
QPushButton#primary { background: #2268cb; border-color: #5498f3; font-weight: bold; }
QPushButton:hover { background: #285384; }
QPushButton:disabled { color: #8290a4; background: #17202d; }
QPushButton:focus, QComboBox:focus, QTextEdit:focus, QLineEdit:focus { border: 2px solid #7db4ff; }
QTabBar::tab { background: #141e2c; padding: 10px 12px; }
QTabBar::tab:selected { background: #244b7b; color: white; }
QTabWidget::pane { border: 1px solid #26384f; }
QSplitter::handle { background: #2b405b; width: 5px; }
QStatusBar { color: #adbed5; }
"""

def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow()
    if "--smoke-test" in sys.argv:
        window.close()
        return
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
