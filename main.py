#!/usr/bin/env python3
"""
CAP GTM Handout Generator (Colorful TUI)

This script builds printable PDF handouts for Civil Air Patrol (CAP) members
focused on Ground Team Member (GTM) training tasks. It provides a colorful TUI
for:
  • Managing member info (CAPID, grade, name, etc.)
  • Programming "Sections" and "Tasks" (ID, Title, Description, URL)
  • Selecting which tasks each member needs and generating PDFs that include
    QR codes for each task link.

Author: (you)
License: MIT
Python: 3.9+

Dependencies (install first):
  pip install rich questionary reportlab qrcode[pil]

Folders used (auto-created):
  ./gtm_tool_data/        -> local data store for sections/tasks and members
  ./output/               -> default export directory for PDFs

Notes:
  • All data stays local (JSON files) next to the script.
  • You can customize Sections & Tasks at runtime from the TUI.
  • Output PDFs are per-member and include: Task ID, Title, Description, URL, QR code.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, asdict, field
import csv
import zipfile
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import qrcode
from qrcode.image.pil import PilImage
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QFileDialog,
    QMessageBox,
    QDialog,
    QFormLayout,
    QComboBox,
    QTextEdit,
    QListWidget,
    QListWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QCheckBox,
    QScrollArea,
    QGroupBox,
    QGridLayout,
    QTabWidget,
)

# ReportLab for PDF production
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table as RLTable,
    TableStyle,
)

# ----------------------------- Globals & Constants -----------------------------
APP_NAME = "CAP GTM Handout Generator"
DATA_DIR = Path("./gtm_tool_data")
OUTPUT_DIR_DEFAULT = Path("./output")
SECTIONS_FILE = DATA_DIR / "sections.json"
MEMBERS_FILE = DATA_DIR / "members.json"
IMPORT_MAPPING_FILE = DATA_DIR / "import_mapping.json"

DEFAULT_SECTIONS = [
    {
        "name": "FEMA Independent Study (ICS)",
        "tasks": [
            {
                "id": "IS-100.c",
                "title": "Introduction to Incident Command System",
                "description": "Complete FEMA IS-100.c online course and final exam.",
                "url": "https://training.fema.gov/is/courseoverview.aspx?code=IS-100.c",
            },
            {
                "id": "IS-700.b",
                "title": "National Incident Management System (NIMS)",
                "description": "Complete FEMA IS-700.b course covering NIMS overview.",
                "url": "https://training.fema.gov/is/courseoverview.aspx?code=IS-700.b",
            },
        ],
    },
    {
        "name": "CAP Ground Team Skills",
        "tasks": [
            {
                "id": "GTM-Task-L-0001",
                "title": "Uniform & Equipment Prep",
                "description": "Assemble GT gear to current SQTR requirements and label items.",
                "url": "https://www.gocivilairpatrol.com/",
            },
            {
                "id": "GTM-Task-L-0002",
                "title": "Safety & ORM Review",
                "description": "Review CAP ORM principles prior to field activity.",
                "url": "https://www.gocivilairpatrol.com/members/cap-national-hq/safety",
            },
        ],
    },
]

GRADE_CHOICES = [
    "C/AB", "C/Amn", "C/A1C", "C/SrA", "C/SSgt", "C/TSgt", "C/MSgt", "C/SMSgt", "C/CMSgt", "C/2d Lt", "C/1st Lt", "C/Capt", "C/Maj", "C/Lt Col", "C/Col",
    "SM", "2d Lt", "1st Lt", "Capt", "Maj", "Lt Col", "Col", "Other…",
]

GENDER_CHOICES = ["Male", "Female", "Non-binary", "Prefer not to say", "Other…"]

EYE_COLOR_CHOICES = [
    "Brown", "Blue", "Green", "Hazel", "Grey", "Amber", "Other…",
]
HAIR_COLOR_CHOICES = [
    "Black", "Brown", "Blonde", "Red", "Grey", "White", "Other…",
]

# ----------------------------- Data Models -----------------------------
@dataclass
class Task:
    id: str
    title: str
    description: str
    url: str

    @staticmethod
    def from_dict(d: dict) -> "Task":
        return Task(
            id=d.get("id", ""),
            title=d.get("title", ""),
            description=d.get("description", ""),
            url=d.get("url", ""),
        )


@dataclass
class Section:
    name: str
    tasks: List[Task] = field(default_factory=list)

    @staticmethod
    def from_dict(d: dict) -> "Section":
        return Section(name=d.get("name", "Unnamed Section"), tasks=[Task.from_dict(t) for t in d.get("tasks", [])])

    def to_dict(self) -> dict:
        return {"name": self.name, "tasks": [asdict(t) for t in self.tasks]}


@dataclass
class Member:
    capid: str
    grade: str
    first_name: str
    last_name: str
    squadron_charter: str
    gender: str
    height: str
    weight: str
    eye_color: str
    hair_color: str

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @staticmethod
    def from_dict(d: dict) -> "Member":
        return Member(
            capid=d.get("capid", ""),
            grade=d.get("grade", ""),
            first_name=d.get("first_name", ""),
            last_name=d.get("last_name", ""),
            squadron_charter=d.get("squadron_charter", ""),
            gender=d.get("gender", ""),
            height=d.get("height", ""),
            weight=d.get("weight", ""),
            eye_color=d.get("eye_color", ""),
            hair_color=d.get("hair_color", ""),
        )


# ----------------------------- Storage Layer -----------------------------
class Store:
    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not SECTIONS_FILE.exists():
            self.save_sections([Section.from_dict(s) for s in DEFAULT_SECTIONS])
        if not MEMBERS_FILE.exists():
            self.save_members([])

    def load_sections(self) -> List[Section]:
        try:
            data = json.loads(SECTIONS_FILE.read_text(encoding="utf-8"))
            return [Section.from_dict(s) for s in data]
        except Exception:
            return [Section.from_dict(s) for s in DEFAULT_SECTIONS]

    def save_sections(self, sections: List[Section]) -> None:
        data = [s.to_dict() for s in sections]
        SECTIONS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def load_members(self) -> List[Member]:
        try:
            data = json.loads(MEMBERS_FILE.read_text(encoding="utf-8"))
            return [Member.from_dict(m) for m in data]
        except Exception:
            return []

    def save_members(self, members: List[Member]) -> None:
        data = [asdict(m) for m in members]
        MEMBERS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ----------------------------- PDF Generation -----------------------------
class PDFBuilder:
    def __init__(self, output_dir: Path):
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.styles = getSampleStyleSheet()
        self.styles.add(
            ParagraphStyle(
                name="SectionHeader",
                parent=self.styles["Heading2"],
                spaceBefore=12,
                spaceAfter=6,
                textColor=colors.HexColor("#003366"),
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="TaskHeader",
                parent=self.styles["Heading4"],
                spaceBefore=6,
                spaceAfter=2,
                textColor=colors.HexColor("#0a558c"),
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="Body",
                parent=self.styles["BodyText"],
                leading=14,
            )
        )
        self.styles.add(
            ParagraphStyle(
                name="SmallGrey",
                parent=self.styles["BodyText"],
                fontSize=8,
                textColor=colors.grey,
            )
        )

    def _qr_image_flowable(self, url: str, size: float = 1.2 * inch) -> Image:
        qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=8, border=2)
        qr.add_data(url)
        qr.make(fit=True)
        img: PilImage = qr.make_image(fill_color="black", back_color="white")
        bio = BytesIO()
        img.save(bio, format="PNG")
        bio.seek(0)
        return Image(bio, width=size, height=size)

    def build_member_pdf(
        self,
        member: Member,
        selected: List[Tuple[str, List[Task]]],
    ) -> Path:
        """selected: list of (section_name, [tasks]) for this member"""
        safe_name = f"{member.last_name}_{member.first_name}".replace(" ", "_") or "member"
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        pdf_path = self.output_dir / f"{safe_name}_GTM-Handout_{timestamp}.pdf"

        doc = SimpleDocTemplate(
            str(pdf_path),
            pagesize=letter,
            rightMargin=0.6 * inch,
            leftMargin=0.6 * inch,
            topMargin=0.6 * inch,
            bottomMargin=0.6 * inch,
            title=f"GTM Handout — {member.full_name}",
            author="CAP",
        )

        elements = []

        # Header
        header_tbl = RLTable(
            [
                [
                    Paragraph(
                        f"""<para alignment='left'><b>Ground Team Training Checklist</b><br/>
                        <font size=9>Handout generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}</font></para>""",
                        self.styles["Body"],
                    ),
                    Paragraph(
                        f"""<para alignment='right'>
                        <b>{member.full_name}</b><br/>
                        CAPID: {member.capid} • {member.grade}<br/>
                        Sqdn: {member.squadron_charter}<br/>
                        {member.gender} • {member.height} • {member.weight}<br/>
                        Eyes: {member.eye_color} • Hair: {member.hair_color}
                        </para>""",
                        self.styles["Body"],
                    ),
                ]
            ],
            colWidths=[3.4 * inch, 3.4 * inch],
            hAlign="LEFT",
        )
        header_tbl.setStyle(
            TableStyle(
                [
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.75, colors.HexColor("#003366")),
                ]
            )
        )
        elements.append(header_tbl)
        elements.append(Spacer(1, 12))

        # Sections & Tasks
        for idx, (section_name, tasks) in enumerate(selected):
            elements.append(Paragraph(section_name, self.styles["SectionHeader"]))
            for task in tasks:
                # Task header
                elements.append(
                    Paragraph(f"{task.id} — {task.title}", self.styles["TaskHeader"]) 
                )
                # Task body + QR side-by-side
                qr = self._qr_image_flowable(task.url)
                text_paras = [
                    Paragraph(task.description, self.styles["Body"]),
                    Spacer(1, 2),
                    Paragraph(f"<u>{task.url}</u>", self.styles["SmallGrey"]),
                ]
                task_tbl = RLTable(
                    [
                        [text_paras, qr],
                    ],
                    colWidths=[5.2 * inch, 1.6 * inch],
                )
                task_tbl.setStyle(
                    TableStyle(
                        [
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                elements.append(task_tbl)
                elements.append(Spacer(1, 10))

            if idx < len(selected) - 1:
                elements.append(Spacer(1, 6))

        # Footer line
        elements.append(Spacer(1, 6))
        elements.append(
            Paragraph(
                "<font size=8 color='#666666'>This handout is for training support only and does not substitute official CAP regulations or SQTR sign-offs.</font>",
                self.styles["Body"],
            )
        )

        doc.build(elements)
        return pdf_path


# ----------------------------- GUI Application (PyQt5) -----------------------------


class MemberDialog(QDialog):
    def __init__(self, parent=None, member: Optional[Member] = None):
        super().__init__(parent)
        self.setWindowTitle("Member")
        self.setModal(True)
        self.member = member
        layout = QFormLayout()

        self.capid = QLineEdit(member.capid if member else "")
        self.grade = QComboBox()
        self.grade.addItems(GRADE_CHOICES)
        if member and member.grade in GRADE_CHOICES:
            self.grade.setCurrentText(member.grade)
        else:
            if member and member.grade:
                self.grade.addItem(member.grade)
                self.grade.setCurrentText(member.grade)

        self.first_name = QLineEdit(member.first_name if member else "")
        self.last_name = QLineEdit(member.last_name if member else "")
        self.squadron_charter = QLineEdit(member.squadron_charter if member else "")
        self.gender = QComboBox()
        self.gender.addItems(GENDER_CHOICES)
        if member and member.gender in GENDER_CHOICES:
            self.gender.setCurrentText(member.gender)
        else:
            if member and member.gender:
                self.gender.addItem(member.gender)
                self.gender.setCurrentText(member.gender)

        self.height = QLineEdit(member.height if member else "")
        self.weight = QLineEdit(member.weight if member else "")
        self.eye_color = QComboBox()
        self.eye_color.addItems(EYE_COLOR_CHOICES)
        if member and member.eye_color in EYE_COLOR_CHOICES:
            self.eye_color.setCurrentText(member.eye_color)
        else:
            if member and member.eye_color:
                self.eye_color.addItem(member.eye_color)
                self.eye_color.setCurrentText(member.eye_color)

        self.hair_color = QComboBox()
        self.hair_color.addItems(HAIR_COLOR_CHOICES)
        if member and member.hair_color in HAIR_COLOR_CHOICES:
            self.hair_color.setCurrentText(member.hair_color)
        else:
            if member and member.hair_color:
                self.hair_color.addItem(member.hair_color)
                self.hair_color.setCurrentText(member.hair_color)

        layout.addRow("CAPID:", self.capid)
        layout.addRow("Grade:", self.grade)
        layout.addRow("First name:", self.first_name)
        layout.addRow("Last name:", self.last_name)
        layout.addRow("Squadron Charter:", self.squadron_charter)
        layout.addRow("Gender:", self.gender)
        layout.addRow("Height:", self.height)
        layout.addRow("Weight:", self.weight)
        layout.addRow("Eye color:", self.eye_color)
        layout.addRow("Hair color:", self.hair_color)

        btns = QHBoxLayout()
        ok = QPushButton("OK")
        cancel = QPushButton("Cancel")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)

        main = QVBoxLayout()
        main.addLayout(layout)
        main.addLayout(btns)
        self.setLayout(main)

    def to_member(self) -> Member:
        return Member(
            capid=self.capid.text().strip(),
            grade=self.grade.currentText(),
            first_name=self.first_name.text().strip(),
            last_name=self.last_name.text().strip(),
            squadron_charter=self.squadron_charter.text().strip(),
            gender=self.gender.currentText(),
            height=self.height.text().strip(),
            weight=self.weight.text().strip(),
            eye_color=self.eye_color.currentText(),
            hair_color=self.hair_color.currentText(),
        )


class TaskDialog(QDialog):
    def __init__(self, parent=None, task: Optional[Task] = None):
        super().__init__(parent)
        self.setWindowTitle("Task")
        self.setModal(True)
        layout = QFormLayout()
        self.tid = QLineEdit(task.id if task else "")
        self.title = QLineEdit(task.title if task else "")
        self.desc = QTextEdit(task.description if task else "")
        self.url = QLineEdit(task.url if task else "")
        layout.addRow("Task ID:", self.tid)
        layout.addRow("Title:", self.title)
        layout.addRow("Description:", self.desc)
        layout.addRow("URL:", self.url)
        btns = QHBoxLayout()
        ok = QPushButton("OK")
        cancel = QPushButton("Cancel")
        ok.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        btns.addWidget(ok)
        btns.addWidget(cancel)
        main = QVBoxLayout()
        main.addLayout(layout)
        main.addLayout(btns)
        self.setLayout(main)

    def to_task(self) -> Task:
        return Task(
            id=self.tid.text().strip(),
            title=self.title.text().strip(),
            description=self.desc.toPlainText().strip(),
            url=self.url.text().strip(),
        )


class SectionsWidget(QWidget):
    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        layout = QVBoxLayout()
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Section / Task", "URL"])
        layout.addWidget(self.tree)

        btns = QHBoxLayout()
        add_sec = QPushButton("Add Section")
        add_task = QPushButton("Add Task")
        edit = QPushButton("Edit")
        delete = QPushButton("Delete")
        add_sec.clicked.connect(self.add_section)
        add_task.clicked.connect(self.add_task)
        edit.clicked.connect(self.edit_item)
        delete.clicked.connect(self.delete_item)
        btns.addWidget(add_sec)
        btns.addWidget(add_task)
        btns.addWidget(edit)
        btns.addWidget(delete)

        layout.addLayout(btns)
        self.setLayout(layout)
        self.reload()

    def reload(self):
        self.tree.clear()
        self.sections = self.store.load_sections()
        for s in self.sections:
            si = QTreeWidgetItem([s.name, ""])
            for t in s.tasks:
                ti = QTreeWidgetItem([f"{t.id} — {t.title}", t.url])
                si.addChild(ti)
            self.tree.addTopLevelItem(si)
        self.tree.expandAll()

    def add_section(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "New section", "Section name:")
        if ok and name.strip():
            secs = self.store.load_sections()
            secs.append(Section(name=name.strip(), tasks=[]))
            self.store.save_sections(secs)
            self.reload()

    def add_task(self):
        item = self.tree.currentItem()
        if not item:
            QMessageBox.warning(self, "Select section", "Please select a section to add the task into.")
            return
        # If selected child, get its parent
        if item.parent():
            item = item.parent()
        idx = self.tree.indexOfTopLevelItem(item)
        if idx < 0:
            return
        d = TaskDialog(self)
        if d.exec_():
            t = d.to_task()
            secs = self.store.load_sections()
            secs[idx].tasks.append(t)
            self.store.save_sections(secs)
            self.reload()

    def edit_item(self):
        item = self.tree.currentItem()
        if not item:
            return
        parent = item.parent()
        secs = self.store.load_sections()
        if parent is None:
            # edit section name
            idx = self.tree.indexOfTopLevelItem(item)
            new_name, ok = QtWidgets.QInputDialog.getText(self, "Rename section", "New name:", text=secs[idx].name)
            if ok and new_name.strip():
                secs[idx].name = new_name.strip()
                self.store.save_sections(secs)
                self.reload()
        else:
            sidx = self.tree.indexOfTopLevelItem(parent)
            tidx = parent.indexOfChild(item)
            t = secs[sidx].tasks[tidx]
            d = TaskDialog(self, t)
            if d.exec_():
                secs[sidx].tasks[tidx] = d.to_task()
                self.store.save_sections(secs)
                self.reload()

    def delete_item(self):
        item = self.tree.currentItem()
        if not item:
            return
        parent = item.parent()
        secs = self.store.load_sections()
        if parent is None:
            idx = self.tree.indexOfTopLevelItem(item)
            if QMessageBox.question(self, "Delete section", f"Delete section '{secs[idx].name}'?") == QMessageBox.Yes:
                del secs[idx]
                self.store.save_sections(secs)
                self.reload()
        else:
            sidx = self.tree.indexOfTopLevelItem(parent)
            tidx = parent.indexOfChild(item)
            if QMessageBox.question(self, "Delete task", f"Delete task '{secs[sidx].tasks[tidx].id}'?") == QMessageBox.Yes:
                del secs[sidx].tasks[tidx]
                self.store.save_sections(secs)
                self.reload()


class GenerateWidget(QWidget):
    def __init__(self, store: Store, output_dir: Path, parent=None):
        super().__init__(parent)
        self.store = store
        self.output_dir = output_dir
        layout = QHBoxLayout()
        left = QVBoxLayout()
        right = QVBoxLayout()

        left.addWidget(QLabel("Select members (multi-select):"))
        self.members_list = QListWidget()
        self.members_list.setSelectionMode(QListWidget.MultiSelection)
        left.addWidget(self.members_list)

        gen_btn = QPushButton("Generate PDFs")
        gen_btn.clicked.connect(self.generate)
        left.addWidget(gen_btn)

        right.addWidget(QLabel("Select tasks by section:"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.tasks_container = QWidget()
        self.tasks_layout = QVBoxLayout()
        self.tasks_container.setLayout(self.tasks_layout)
        scroll.setWidget(self.tasks_container)
        right.addWidget(scroll)

        layout.addLayout(left, 1)
        layout.addLayout(right, 2)
        self.setLayout(layout)
        self.reload()

    def reload(self):
        self.members_list.clear()
        self.members = self.store.load_members()
        for m in self.members:
            it = QListWidgetItem(f"{m.full_name} ({m.capid})")
            self.members_list.addItem(it)

        # rebuild tasks checkboxes
        for i in reversed(range(self.tasks_layout.count())):
            w = self.tasks_layout.itemAt(i).widget()
            if w:
                w.setParent(None)

        self.sections = self.store.load_sections()
        self.section_checkboxes: List[Tuple[str, List[QCheckBox]]] = []
        for s in self.sections:
            gb = QGroupBox(s.name)
            gl = QVBoxLayout()
            boxes: List[QCheckBox] = []
            for t in s.tasks:
                cb = QCheckBox(f"{t.id} — {t.title}")
                cb.setToolTip(t.url)
                gl.addWidget(cb)
                boxes.append(cb)
            gb.setLayout(gl)
            self.tasks_layout.addWidget(gb)
            self.section_checkboxes.append((s.name, boxes))

    def generate(self):
        selected_items = self.members_list.selectedIndexes()
        if not selected_items:
            QMessageBox.warning(self, "No members", "Select at least one member.")
            return
        builder = PDFBuilder(self.output_dir)
        created = []
        for idx in selected_items:
            m = self.members[idx.row()]
            selected_by_section: List[Tuple[str, List[Task]]] = []
            for sidx, (sname, boxes) in enumerate(self.section_checkboxes):
                tasks = []
                sec = self.sections[sidx]
                for tidx, cb in enumerate(boxes):
                    if cb.isChecked():
                        tasks.append(sec.tasks[tidx])
                if tasks:
                    selected_by_section.append((sname, tasks))
            if not selected_by_section:
                continue
            path = builder.build_member_pdf(m, selected_by_section)
            created.append(str(path))
        if created:
            QMessageBox.information(self, "Done", "PDF(s) created:\n" + "\n".join(created))
        else:
            QMessageBox.information(self, "No output", "No PDFs created (no tasks selected).")


class MembersWidget(QWidget):
    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        layout = QVBoxLayout()
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["CAPID", "Name", "Grade", "Charter", "Gender"])
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)

        btns = QHBoxLayout()
        add = QPushButton("Add")
        edit = QPushButton("Edit")
        delete = QPushButton("Delete")
        import_btn = QPushButton("Import CSV")
        add.clicked.connect(self.add_member)
        edit.clicked.connect(self.edit_member)
        delete.clicked.connect(self.delete_member)
        import_btn.clicked.connect(self.import_csv)
        btns.addWidget(add)
        btns.addWidget(edit)
        btns.addWidget(delete)
        btns.addWidget(import_btn)
        layout.addLayout(btns)
        self.setLayout(layout)
        self.reload()

    def reload(self):
        self.members = self.store.load_members()
        self.table.setRowCount(0)
        for m in self.members:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.table.setItem(r, 0, QTableWidgetItem(m.capid))
            self.table.setItem(r, 1, QTableWidgetItem(m.full_name))
            self.table.setItem(r, 2, QTableWidgetItem(m.grade))
            self.table.setItem(r, 3, QTableWidgetItem(m.squadron_charter))
            self.table.setItem(r, 4, QTableWidgetItem(m.gender))

    def add_member(self):
        d = MemberDialog(self)
        if d.exec_():
            m = d.to_member()
            ms = self.store.load_members()
            ms.append(m)
            self.store.save_members(ms)
            self.reload()

    def edit_member(self):
        r = self.table.currentRow()
        if r < 0:
            return
        ms = self.store.load_members()
        m = ms[r]
        d = MemberDialog(self, m)
        if d.exec_():
            ms[r] = d.to_member()
            self.store.save_members(ms)
            self.reload()

    def delete_member(self):
        r = self.table.currentRow()
        if r < 0:
            return
        ms = self.store.load_members()
        if QMessageBox.question(self, "Delete", f"Delete {ms[r].full_name}?") == QMessageBox.Yes:
            del ms[r]
            self.store.save_members(ms)
            self.reload()

    def import_csv(self):
        p, _ = QFileDialog.getOpenFileName(self, "Open CSV", "", "CSV Files (*.csv);;All Files (*)")
        if not p:
            return
        with open(p, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            if not headers:
                QMessageBox.warning(self, "CSV", "No headers found in CSV.")
                return

            # load previous mapping
            if IMPORT_MAPPING_FILE.exists():
                try:
                    mapping = json.loads(IMPORT_MAPPING_FILE.read_text(encoding="utf-8"))
                except Exception:
                    mapping = {}
            else:
                mapping = {}

            required_fields = [
                ("capid", ["CAPID", "CAP ID", "CapID", "ID"]),
                ("first_name", ["First Name", "First", "FName"]),
                ("last_name", ["Last Name", "Last", "LName", "Surname"]),
                ("grade", ["Grade", "Rank"]),
                ("squadron_charter", ["Charter", "Unit Charter", "OrgID", "Organization", "Unit"]),
            ]
            optional_fields = [
                ("gender", ["Gender", "Sex"]),
                ("height", ["Height"]),
                ("weight", ["Weight"]),
                ("eye_color", ["Eye Color", "Eyes"]),
                ("hair_color", ["Hair Color", "Hair"]),
            ]

            # mapping dialog
            map_d = QDialog(self)
            map_d.setWindowTitle("Map CSV Columns")
            form = QFormLayout()
            widgets: Dict[str, QComboBox] = {}
            for key, guesses in required_fields + optional_fields:
                cb = QComboBox()
                cb.addItem("<Skip>")
                cb.addItems(headers)
                preset = mapping.get(key, "")
                if preset and preset in headers:
                    cb.setCurrentText(preset)
                else:
                    for g in guesses:
                        if g in headers:
                            cb.setCurrentText(g)
                            break
                widgets[key] = cb
                form.addRow(key, cb)
            ok = QPushButton("OK")
            ok.clicked.connect(map_d.accept)
            cancel = QPushButton("Cancel")
            cancel.clicked.connect(map_d.reject)
            hb = QHBoxLayout()
            hb.addWidget(ok)
            hb.addWidget(cancel)
            v = QVBoxLayout()
            v.addLayout(form)
            v.addLayout(hb)
            map_d.setLayout(v)
            if not map_d.exec_():
                return

            field_map = {k: widgets[k].currentText() for k in widgets}
            IMPORT_MAPPING_FILE.write_text(json.dumps(field_map, indent=2), encoding="utf-8")

            members = self.store.load_members()
            by_capid = {m.capid: m for m in members if m.capid}
            added = 0
            updated = 0
            for row in reader:
                def val(k: str) -> str:
                    col = field_map.get(k, "<Skip>")
                    return row.get(col, "").strip() if col and col != "<Skip>" else ""

                capid = val("capid")
                if not capid:
                    continue
                member = by_capid.get(capid)
                if not member:
                    member = Member(
                        capid=capid,
                        grade=val("grade"),
                        first_name=val("first_name"),
                        last_name=val("last_name"),
                        squadron_charter=val("squadron_charter"),
                        gender=val("gender"),
                        height=val("height"),
                        weight=val("weight"),
                        eye_color=val("eye_color"),
                        hair_color=val("hair_color"),
                    )
                    members.append(member)
                    by_capid[capid] = member
                    added += 1
                else:
                    def upd(attr: str, newv: str):
                        if newv and not getattr(member, attr, ""):
                            setattr(member, attr, newv)
                    upd("grade", val("grade"))
                    upd("first_name", val("first_name"))
                    upd("last_name", val("last_name"))
                    upd("squadron_charter", val("squadron_charter"))
                    upd("gender", val("gender"))
                    upd("height", val("height"))
                    upd("weight", val("weight"))
                    upd("eye_color", val("eye_color"))
                    upd("hair_color", val("hair_color"))
                    updated += 1

            self.store.save_members(members)
            QMessageBox.information(self, "Import Complete", f"Added: {added} • Updated: {updated}")
            self.reload()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1000, 700)
        self.store = Store()
        self.output_dir = OUTPUT_DIR_DEFAULT

        tabs = QTabWidget()
        self.members_widget = MembersWidget(self.store)
        self.sections_widget = SectionsWidget(self.store)
        self.generate_widget = GenerateWidget(self.store, self.output_dir)

        tabs.addTab(self.members_widget, "Members")
        tabs.addTab(self.sections_widget, "Sections & Tasks")
        tabs.addTab(self.generate_widget, "Generate PDFs")

        # Settings / Help area
        settings = QWidget()
        s_layout = QVBoxLayout()
        out_btn = QPushButton("Choose output folder")
        out_btn.clicked.connect(self.choose_output)
        self.out_label = QLabel(str(self.output_dir))
        s_layout.addWidget(self.out_label)
        s_layout.addWidget(out_btn)
        settings.setLayout(s_layout)
        tabs.addTab(settings, "Settings")

        help_w = QWidget()
        h_layout = QVBoxLayout()
        help_text = QTextEdit()
        help_text.setReadOnly(True)
        help_text.setPlainText(
            "This tool creates printable PDF handouts for CAP GTM training.\n\nWorkflow:\n  1. Manage Members\n  2. Program Sections & Tasks\n  3. Generate PDFs\n  4. Output Folder\n"
        )
        h_layout.addWidget(help_text)
        help_w.setLayout(h_layout)
        tabs.addTab(help_w, "Help")

        self.setCentralWidget(tabs)

    def choose_output(self):
        p = QFileDialog.getExistingDirectory(self, "Select output folder", str(self.output_dir))
        if p:
            self.output_dir = Path(p)
            self.output_dir.mkdir(parents=True, exist_ok=True)
            self.out_label.setText(str(self.output_dir))
            # update generate widget output dir
            self.generate_widget.output_dir = self.output_dir


def main():
    Store()  # ensure defaults
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    try:
        sys.exit(app.exec_())
    except KeyboardInterrupt:
        print("Interrupted")


if __name__ == "__main__":
    main()
