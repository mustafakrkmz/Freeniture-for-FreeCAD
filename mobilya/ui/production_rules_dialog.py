"""Production rules (Üretim kuralları): the workshop's rules, its rule sets, applying a set and its preview.

Four tabs: **My rules** (new, edit, copy, delete, on/off), **Rule sets** (which rules a set has, new, copy, delete,
import, export, the project's own rules), **Apply** (a set to the part chosen, the cabinet chosen or the whole project)
and **Preview** (every part a rule matches: its value now and the new one, kept, conflicts, what cannot be applied).
A rule is built from lists — target, condition, action — never typed as a formula. The library is saved at every
change (``services.production_rules``); an unreadable library is shown and never written over. Applying goes through
the command layer: ``units_change`` (every cabinet in one Undo step) and ``bound_update`` (each bound part).
"""
from dataclasses import replace
from pathlib import Path
from typing import Any

from mobilya.domain import production_rules as model
from mobilya.domain.production_rules import Condition, Library, Rule, RuleSet, Step
from mobilya.errors import FurnitureError
from mobilya.i18n import tr
from mobilya.services import production_rules as service
from mobilya.ui.fields import NoWheelCombo, NumberBox, Segmented, hint_label
from mobilya.ui.qt import (
    QAbstractItemView, QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QSpinBox, Qt, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

OPERATOR_TEXTS = (("lt", "less than"), ("le", "at most"), ("gt", "more than"), ("ge", "at least"), ("eq", "equal to"),
                  ("between", "from–to (both in)"))
SCOPES = (("part", "The part chosen in the panel"), ("cabinet", "The cabinet chosen"), ("project", "The whole project"))
STATUS_COLORS = {"change": "#1d6b2f", "same": "#697b8f", "kept": "#205d90", "conflict": "#b35c00", "refused": "#b00020"}
CHOICE_TEXTS = {"minifix": "Minifix", "confirmat": "Confirmat", "dowel": "Dowels", "pocket": "Pocket screws", "angle": "Angle connectors",
                "pins": "Adjustable (pins)", "fixed": "Fixed (jointed)", "rafix": "Rafix connectors",
                "hidden": "Hidden shelf supports", "shelf": "Shelf", "partition": "Partition",
                "divider": "Divider"}


def _value_widget(target: str, action: str, value: Any = None) -> QWidget:
    spec = model.ACTIONS[target][action]
    if spec[0] == "int":
        box = QSpinBox()
        box.setRange(spec[1], spec[2])
        box.setValue(int(value) if value is not None else spec[1])
        return box
    combo = NoWheelCombo()
    if spec[0] == "choice":
        for choice in spec[1]:
            combo.addItem(tr(CHOICE_TEXTS.get(choice, choice)), choice)
    else:                       # a joint rule set of the bound parts
        combo.setEditable(False)
    if value is not None:
        index = combo.findData(value)
        if index < 0:
            combo.addItem(str(value), value)
            index = combo.count() - 1
        combo.setCurrentIndex(index)
    return combo


def _value_of(widget: QWidget) -> Any:
    return widget.value() if isinstance(widget, QSpinBox) else widget.currentData()


class ConditionRow(QWidget):
    """One condition: a value of the target, a comparison and a number (two for a range) or a choice."""

    def __init__(self, target: str, condition: Condition | None = None) -> None:
        super().__init__()
        self.target = target
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.field = NoWheelCombo()
        for key in model.FIELDS[target]:
            self.field.addItem(tr(model.FIELD_NAMES[key]), key)
        self.op = NoWheelCombo()
        for key, text in OPERATOR_TEXTS:
            self.op.addItem(tr(text), key)
        self.low = NumberBox(0, 100000, 10, 1, " mm")
        self.high = NumberBox(0, 100000, 10, 1, " mm")
        self.choice = NoWheelCombo()
        for widget in (self.field, self.op, self.low, self.high, self.choice):
            layout.addWidget(widget)
        self.field.currentIndexChanged.connect(lambda *_: self._sync())
        self.op.currentIndexChanged.connect(lambda *_: self._sync())
        if condition is not None:
            self.field.setCurrentIndex(max(self.field.findData(condition.field), 0))
            self.op.setCurrentIndex(max(self.op.findData(condition.op), 0))
            if isinstance(condition.value, tuple):
                self.low.setValue(condition.value[0])
                self.high.setValue(condition.value[1])
            elif isinstance(condition.value, str):
                self._sync()
                self.choice.setCurrentIndex(max(self.choice.findData(condition.value), 0))
            else:
                self.low.setValue(float(condition.value))
        self._sync()

    def _sync(self) -> None:
        key = self.field.currentData()
        choice = model.FIELDS[self.target].get(key) == "choice"
        if choice and self.choice.count() == 0:
            for value in model.CHOICES[key]:
                self.choice.addItem(tr(CHOICE_TEXTS.get(value, value)), value)
        self.op.setVisible(not choice)
        self.low.setVisible(not choice)
        self.high.setVisible(not choice and self.op.currentData() == "between")
        self.choice.setVisible(choice)

    def condition(self) -> Condition:
        key = self.field.currentData()
        if model.FIELDS[self.target][key] == "choice":
            return Condition(key, "eq", self.choice.currentData())
        op = self.op.currentData()
        value = (self.low.value(), self.high.value()) if op == "between" else self.low.value()
        return Condition(key, op, value)


class RuleDialog(QDialog):
    """A rule as target → condition → action, from lists only."""

    def __init__(self, library: Library, rule: Rule | None, joint_sets: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.library, self.rule, self.joint_sets = library, rule, joint_sets
        self.result_rule: Rule | None = None
        self.setWindowTitle(tr("Production rule"))
        self.resize(640, 460)
        layout = QVBoxLayout(self)
        layout.addWidget(hint_label(tr("A rule says what it looks at (target), when it applies (condition) and what it "
                                       "sets (action). Lengths are in mm.")))
        form = QFormLayout()
        self.name = QLineEdit(rule.name if rule else "")
        self.name.setMaxLength(model.MAX_NAME)
        form.addRow(tr("Name"), self.name)
        self.target = NoWheelCombo()
        for key in model.TARGETS:
            self.target.addItem(tr(model.TARGET_NAMES[key]), key)
        form.addRow(tr("Target"), self.target)
        self.joints = {}
        joints_row = QWidget()
        joints_layout = QHBoxLayout(joints_row)
        joints_layout.setContentsMargins(0, 0, 0, 0)
        for key in model.JOINT_CLASSES:
            box = QCheckBox(tr(model.JOINT_NAMES[key]))
            self.joints[key] = box
            joints_layout.addWidget(box)
        self.joints_row = joints_row
        form.addRow(tr("Joints"), joints_row)
        self.kind = Segmented()
        for key in model.KINDS:
            self.kind.addItem(tr(model.KIND_NAMES[key]), key)
        form.addRow(tr("Kind"), self.kind)
        self.action = NoWheelCombo()
        form.addRow(tr("Action"), self.action)
        layout.addLayout(form)
        self.conditions_box = QVBoxLayout()
        layout.addWidget(QLabel(tr("Conditions (all of them)")))
        layout.addLayout(self.conditions_box)
        self.add_condition = QPushButton(tr("＋ Condition"))
        self.add_condition.clicked.connect(lambda: self._add_condition())
        layout.addWidget(self.add_condition)
        steps_row = QHBoxLayout()
        self.step_field = NoWheelCombo()
        steps_row.addWidget(QLabel(tr("Steps along")))
        steps_row.addWidget(self.step_field, 1)
        layout.addLayout(steps_row)
        self.steps = QTableWidget(3, 2)
        self.steps.setHorizontalHeaderLabels([tr("Up to (mm; empty = above)"), tr("Value")])
        self.steps.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.steps)
        steps_buttons = QHBoxLayout()
        self.add_step = QPushButton(tr("＋ Band"))
        self.add_step.clicked.connect(lambda: self.steps.insertRow(self.steps.rowCount()))
        self.remove_step = QPushButton(tr("− Band"))
        self.remove_step.clicked.connect(lambda: self.steps.removeRow(self.steps.rowCount() - 1)
                                         if self.steps.rowCount() > 2 else None)
        steps_buttons.addWidget(self.add_step)
        steps_buttons.addWidget(self.remove_step)
        steps_buttons.addStretch(1)
        layout.addLayout(steps_buttons)
        value_row = QHBoxLayout()
        self.value_label = QLabel(tr("Value"))
        value_row.addWidget(self.value_label)
        self.value_host = QHBoxLayout()
        value_row.addLayout(self.value_host, 1)
        layout.addLayout(value_row)
        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        ok = QPushButton(tr("Save"))
        ok.setObjectName("primary")
        ok.clicked.connect(self.save)
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(ok)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        self.condition_rows: list[ConditionRow] = []
        self.value_widget: QWidget | None = None
        self.target.currentIndexChanged.connect(lambda *_: self._target_changed())
        self.kind.currentIndexChanged.connect(lambda *_: self._kind_changed())
        self.action.currentIndexChanged.connect(lambda *_: self._action_changed())
        if rule is not None:
            self.target.setCurrentIndex(self.target.findData(rule.target))
        self._target_changed(rule)
        if rule is not None:
            self.kind.setCurrentIndex(self.kind.findData(rule.kind))
            self.action.setCurrentIndex(self.action.findData(rule.action))
            for key, box in self.joints.items():
                box.setChecked(key in rule.joints)
            for condition in rule.conditions:
                self._add_condition(condition)
            if rule.kind == "steps":
                self.step_field.setCurrentIndex(max(self.step_field.findData(rule.field), 0))
                self.steps.setRowCount(len(rule.steps))
                for index, step in enumerate(rule.steps):
                    self.steps.setItem(index, 0, QTableWidgetItem("" if step.upto is None else f"{step.upto:g}"))
                    self.steps.setItem(index, 1, QTableWidgetItem(str(step.value)))
            self._action_changed(rule.value)
        self._kind_changed()

    def _clear_conditions(self) -> None:
        for row in self.condition_rows:
            row.setParent(None)
        self.condition_rows = []

    def _add_condition(self, condition: Condition | None = None) -> None:
        limit = 1 if self.kind.currentData() == "threshold" else model.MAX_CONDITIONS
        if len(self.condition_rows) >= limit:
            return
        row = ConditionRow(self.target.currentData(), condition)
        self.condition_rows.append(row)
        self.conditions_box.addWidget(row)

    def _target_changed(self, rule: Rule | None = None) -> None:
        target = self.target.currentData()
        self.action.blockSignals(True)
        self.action.clear()
        for key in model.ACTIONS[target]:
            self.action.addItem(tr(model.ACTION_NAMES[key]), key)
        self.action.blockSignals(False)
        self.step_field.clear()
        for key, kind in model.FIELDS[target].items():
            if kind == "length":
                self.step_field.addItem(tr(model.FIELD_NAMES[key]), key)
        self.joints_row.setVisible(target == "joint")
        if rule is None:
            self._clear_conditions()
            self._add_condition()
        self._action_changed()

    def _kind_changed(self) -> None:
        steps = self.kind.currentData() == "steps"
        for widget in (self.steps, self.add_step, self.remove_step, self.step_field):
            widget.setVisible(steps)
        for row in self.condition_rows:
            row.setVisible(not steps)
        self.add_condition.setVisible(self.kind.currentData() == "combined")
        self.value_label.setVisible(not steps)
        if self.value_widget is not None:
            self.value_widget.setVisible(not steps)
        if not steps and not self.condition_rows:
            self._add_condition()
        while self.kind.currentData() == "threshold" and len(self.condition_rows) > 1:
            self.condition_rows.pop().setParent(None)

    def _action_changed(self, value: Any = None) -> None:
        if self.value_widget is not None:
            self.value_widget.setParent(None)
        target, action = self.target.currentData(), self.action.currentData()
        if action is None:
            return
        self.value_widget = _value_widget(target, action, value)
        if action == "joint_set" and isinstance(self.value_widget, NoWheelCombo):
            for key in self.joint_sets:
                if self.value_widget.findData(key) < 0:
                    self.value_widget.addItem(key, key)
        self.value_host.addWidget(self.value_widget)
        self.value_widget.setVisible(self.kind.currentData() != "steps")

    def _steps(self) -> tuple:
        result = []
        for index in range(self.steps.rowCount()):
            upto = (self.steps.item(index, 0).text() if self.steps.item(index, 0) else "").strip().replace(",", ".")
            value = (self.steps.item(index, 1).text() if self.steps.item(index, 1) else "").strip()
            if not upto and not value:
                continue
            number = int(value) if value.lstrip("-").isdigit() else value
            result.append(Step(float(upto) if upto else None, number))
        return tuple(result)

    def built(self) -> Rule:
        target, kind = self.target.currentData(), self.kind.currentData()
        name = self.name.text().strip()
        rule_id = self.rule.id if self.rule is not None else model.new_id([r.id for r in self.library.rules], name)
        joints = tuple(k for k, box in self.joints.items() if box.isChecked()) if target == "joint" else ()
        enabled = self.rule.enabled if self.rule is not None else True
        if kind == "steps":
            try:
                steps = self._steps()
            except ValueError as exc:
                raise ValueError(tr("Production rules: the bands' ends are numbers in mm.")) from exc
            return Rule(rule_id, name, target, self.action.currentData(), "steps", (), None,
                        self.step_field.currentData(), steps, joints, enabled)
        return Rule(rule_id, name, target, self.action.currentData(), kind,
                    tuple(row.condition() for row in self.condition_rows), _value_of(self.value_widget), "", (),
                    joints, enabled)

    def save(self) -> None:
        try:
            self.result_rule = self.built()
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()


class ProductionRulesDialog(QDialog):
    def __init__(self, app: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.app = app
        self.setWindowTitle(tr("Production rules"))
        self.resize(980, 620)
        self.child: QDialog | None = None          # the rule editor open now (tests drive it)
        self.plan: service.Plan | None = None
        layout = QVBoxLayout(self)
        self.problem = QLabel("")
        self.problem.setObjectName("error")
        self.problem.setWordWrap(True)
        layout.addWidget(self.problem)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.tabs.addTab(self._rules_tab(), tr("My rules"))
        self.tabs.addTab(self._sets_tab(), tr("Rule sets"))
        self.tabs.addTab(self._apply_tab(), tr("Apply"))
        self.tabs.addTab(self._preview_tab(), tr("Preview"))
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)
        self.reload()

    # ------------------------------------------------------------------ the library
    def reload(self) -> None:
        try:
            self.library = service.load(self.app.settings.data_dir)
            self.problem.hide()
            readable = True
        except FurnitureError as exc:
            self.library = model.DEFAULT_LIBRARY
            self.problem.setText(str(exc) + " " + tr("Fix or move the file; nothing is written over it meanwhile."))
            self.problem.show()
            readable = False
        for widget in (self.rules_tab, self.sets_tab):
            for button in widget.findChildren(QPushButton):
                button.setEnabled(readable)
        self.readable = readable
        self._fill_rules()
        self._fill_sets()
        self._fill_apply_sets()

    def _store(self, library: Library) -> bool:
        if not self.readable:
            return False
        try:
            service.save(self.app.settings.data_dir, library)
        except OSError as exc:
            self.problem.setText(tr("The production rules could not be saved: {problem}", problem=str(exc)))
            self.problem.show()
            return False
        self.library = library
        self._fill_rules()
        self._fill_sets()
        self._fill_apply_sets()
        return True

    def _joint_sets(self) -> list[str]:
        from mobilya.services import bound_joints
        return [item.key for item in bound_joints.library(self.app.settings.data_dir)]

    # ------------------------------------------------------------------ My rules
    def _rules_tab(self) -> QWidget:
        tab = QWidget()
        self.rules_tab = tab
        layout = QVBoxLayout(tab)
        layout.addWidget(hint_label(tr("Your rules: target → condition → action. The example values are workshop "
                                       "starting points, not a maker's standard.")))
        self.rules_table = QTableWidget(0, 3)
        self.rules_table.setHorizontalHeaderLabels([tr("On"), tr("Name"), tr("Rule")])
        self.rules_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.rules_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.rules_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.rules_table.verticalHeader().setVisible(False)
        self.rules_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.rules_table, 1)
        row = QHBoxLayout()
        for text, handler in ((tr("＋ New rule…"), self.new_rule), (tr("Edit…"), self.edit_rule),
                              (tr("Copy"), self.copy_rule), (tr("Delete"), self.delete_rule),
                              (tr("On / off"), self.toggle_rule)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, h=handler: h())
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        return tab

    def _fill_rules(self) -> None:
        rules = self.library.rules
        self.rules_table.setRowCount(len(rules))
        for index, rule in enumerate(rules):
            for column, text in enumerate(("✓" if rule.enabled else "—", rule.name, rule.text())):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, rule.id)
                self.rules_table.setItem(index, column, item)

    def chosen_rule(self) -> Rule | None:
        rows = self.rules_table.selectionModel().selectedRows() if self.rules_table.selectionModel() else []
        if not rows:
            return None
        return self.library.rule(self.rules_table.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole))

    def _edit(self, rule: Rule | None) -> Rule | None:
        dialog = RuleDialog(self.library, rule, self._joint_sets(), self)
        self.child = dialog
        try:
            accepted = (dialog.exec if hasattr(dialog, "exec") else dialog.exec_)()
        finally:
            self.child = None
        return dialog.result_rule if accepted else None

    def put_rule(self, rule: Rule) -> bool:
        """A new or changed rule into the library (every set that has it gets a new version)."""
        rules = [r for r in self.library.rules if r.id != rule.id]
        index = next((i for i, r in enumerate(self.library.rules) if r.id == rule.id), len(rules))
        rules.insert(index, rule)
        sets = tuple(model.changed_set(s) if rule.id in s.rules and self.library.rule(rule.id) != rule else s
                     for s in self.library.sets)
        return self._store(Library(tuple(rules), sets))

    def new_rule(self) -> bool:
        rule = self._edit(None)
        return self.put_rule(rule) if rule is not None else False

    def edit_rule(self) -> bool:
        rule = self.chosen_rule()
        if rule is None:
            return False
        changed = self._edit(rule)
        return self.put_rule(changed) if changed is not None else False

    def copy_rule(self) -> bool:
        rule = self.chosen_rule()
        if rule is None:
            return False
        name = tr("{name} (copy)", name=rule.name)[:model.MAX_NAME]
        return self.put_rule(replace(rule, id=model.new_id([r.id for r in self.library.rules], name), name=name))

    def toggle_rule(self) -> bool:
        rule = self.chosen_rule()
        return self.put_rule(replace(rule, enabled=not rule.enabled)) if rule is not None else False

    def delete_rule(self) -> bool:
        rule = self.chosen_rule()
        if rule is None:
            return False
        sets = tuple(model.changed_set(s, rules=tuple(r for r in s.rules if r != rule.id)) if rule.id in s.rules
                     else s for s in self.library.sets)
        return self._store(Library(tuple(r for r in self.library.rules if r.id != rule.id), sets))

    # ------------------------------------------------------------------ Rule sets
    def _sets_tab(self) -> QWidget:
        tab = QWidget()
        self.sets_tab = tab
        layout = QHBoxLayout(tab)
        left = QVBoxLayout()
        self.sets_list = QListWidget()
        self.sets_list.currentRowChanged.connect(lambda *_: self._fill_set_rules())
        left.addWidget(self.sets_list, 1)
        for text, handler in ((tr("＋ New set…"), self.new_set), (tr("Copy"), self.copy_set),
                              (tr("Delete"), self.delete_set), (tr("Import…"), self.import_sets),
                              (tr("Export…"), self.export_set),
                              (tr("Make it the project's own rules"), self.bind_project)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, h=handler: h())
            left.addWidget(button)
        layout.addLayout(left, 1)
        right = QVBoxLayout()
        self.set_title = QLabel("")
        self.set_title.setStyleSheet("font-weight: 600;")
        right.addWidget(self.set_title)
        right.addWidget(hint_label(tr("Tick the rules of this set; they are looked at in this order. Every change makes "
                                      "a new version of the set (a cabinet keeps which version it was made with).")))
        self.set_rules = QListWidget()
        self.set_rules.itemChanged.connect(self._set_rule_ticked)
        right.addWidget(self.set_rules, 1)
        layout.addLayout(right, 2)
        return tab

    def _fill_sets(self) -> None:
        current = self.chosen_set()
        self.sets_list.blockSignals(True)
        self.sets_list.clear()
        own = service.project_library(self.app.project)
        for item in self.library.sets:
            text = f"{item.name}  ·  v{item.version}"
            if own is not None and own.sets[0].key == item.key:
                text += "  ·  " + tr("the project's own")
            entry = QListWidgetItem(text)
            entry.setData(Qt.ItemDataRole.UserRole, item.key)
            self.sets_list.addItem(entry)
        keys = [s.key for s in self.library.sets]
        self.sets_list.setCurrentRow(keys.index(current.key) if current is not None and current.key in keys else 0)
        self.sets_list.blockSignals(False)
        self._fill_set_rules()

    def chosen_set(self) -> RuleSet | None:
        entry = self.sets_list.currentItem() if hasattr(self, "sets_list") else None
        return self.library.set(entry.data(Qt.ItemDataRole.UserRole)) if entry is not None else None

    def _fill_set_rules(self) -> None:
        chosen = self.chosen_set()
        self.set_rules.blockSignals(True)
        self.set_rules.clear()
        self.set_title.setText(f"{chosen.name} · {chosen.stamp}" if chosen else "")
        for rule in self.library.rules:
            entry = QListWidgetItem(f"{rule.name} — {rule.text()}")
            entry.setFlags(entry.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            entry.setCheckState(Qt.CheckState.Checked if chosen and rule.id in chosen.rules else Qt.CheckState.Unchecked)
            entry.setData(Qt.ItemDataRole.UserRole, rule.id)
            self.set_rules.addItem(entry)
        self.set_rules.blockSignals(False)

    def _set_rule_ticked(self, *_: Any) -> None:
        chosen = self.chosen_set()
        if chosen is None:
            return
        ticked = tuple(self.set_rules.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.set_rules.count())
                       if self.set_rules.item(i).checkState() == Qt.CheckState.Checked)
        self.tick_rules(chosen.key, ticked)

    def tick_rules(self, key: str, rule_ids: tuple) -> bool:
        chosen = self.library.set(key)
        if chosen is None or tuple(rule_ids) == chosen.rules:
            return False
        sets = tuple(model.changed_set(s, rules=tuple(rule_ids)) if s.key == key else s for s in self.library.sets)
        return self._store(Library(self.library.rules, sets))

    def _ask_name(self, title: str, text: str = "") -> str:
        name, ok = QInputDialog.getText(self, title, tr("Name"), text=text)
        return name.strip() if ok else ""

    def new_set(self, name: str | None = None) -> bool:
        name = name if name is not None else self._ask_name(tr("New rule set"))
        if not name:
            return False
        key = model.new_id([s.key for s in self.library.sets], name).replace("-", "_")
        return self._store(Library(self.library.rules, self.library.sets + (RuleSet(key, name[:model.MAX_NAME]),)))

    def copy_set(self) -> bool:
        chosen = self.chosen_set()
        if chosen is None:
            return False
        name = tr("{name} (copy)", name=chosen.name)[:model.MAX_NAME]
        key = model.new_id([s.key for s in self.library.sets], name).replace("-", "_")
        return self._store(Library(self.library.rules, self.library.sets + (RuleSet(key, name, chosen.rules),)))

    def delete_set(self) -> bool:
        chosen = self.chosen_set()
        if chosen is None:
            return False
        return self._store(Library(self.library.rules, tuple(s for s in self.library.sets if s.key != chosen.key)))

    def import_sets(self, path: str | None = None) -> list[str]:
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, tr("Import rule sets"), "", "JSON (*.json)")
            if not path:
                return []
        try:
            added = service.import_file(self.app.settings.data_dir, Path(path))
        except FurnitureError as exc:
            self.problem.setText(str(exc))
            self.problem.show()
            return []
        self.reload()
        self.app._message(tr("{count} rule sets imported.", count=len(added)) if added else
                          tr("Nothing new in the file."), True)
        return added

    def export_set(self, path: str | None = None) -> str:
        chosen = self.chosen_set()
        if chosen is None:
            return ""
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Export rule set"), f"{chosen.key}.json", "JSON (*.json)")
            if not path:
                return ""
        written = service.export_file(self.library, [chosen.key], Path(path))
        self.app._message(tr("Rule set exported: {path}", path=written), True)
        return written

    def bind_project(self) -> bool:
        chosen = self.chosen_set()
        if chosen is None or not self.app.document:
            self.app._message(tr("Open or create a project first."), False)
            return False
        ok = self.app._dispatch("rules_project", {**self.app._context(), "args": {"set": chosen.key}})
        if ok:
            self._fill_sets()
        return ok

    # ------------------------------------------------------------------ Apply and Preview
    def _apply_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addWidget(hint_label(tr(
            "Choose a set and what it applies to, look at the preview, then apply. A part's own setting (This part) "
            "wins over every rule; conflicts and values that cannot be built are left as they are. One Undo step for "
            "the cabinets.")))
        form = QFormLayout()
        self.apply_set = NoWheelCombo()
        form.addRow(tr("Rule set"), self.apply_set)
        self.scope = Segmented(vertical=True)
        for key, text in SCOPES:
            self.scope.addItem(tr(text), key)
        self.scope.setCurrentIndex(1)
        form.addRow(tr("Apply to"), self.scope)
        layout.addLayout(form)
        row = QHBoxLayout()
        self.preview_button = QPushButton(tr("Preview"))
        self.preview_button.clicked.connect(lambda: self.preview())
        self.apply_button = QPushButton(tr("Apply"))
        self.apply_button.setObjectName("primary")
        self.apply_button.clicked.connect(lambda: self.apply())
        row.addWidget(self.preview_button)
        row.addWidget(self.apply_button)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        return tab

    def _fill_apply_sets(self) -> None:
        current = self.apply_set.currentData()
        self.apply_set.clear()
        for item in self.library.sets:
            self.apply_set.addItem(f"{item.name} ({item.stamp})", item.key)
        index = self.apply_set.findData(current)
        if index < 0:
            own = service.project_library(self.app.project)
            index = self.apply_set.findData(own.sets[0].key) if own else 0
        self.apply_set.setCurrentIndex(max(index, 0))

    def _preview_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.summary = QLabel(tr("Press Preview on the Apply tab."))
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        headers = [tr("Cabinet"), tr("Part"), tr("Setting"), tr("Now"), tr("New"), tr("Rule"), tr("Status"),
                   tr("Why")]
        self.preview_table = QTableWidget(0, len(headers))
        self.preview_table.setHorizontalHeaderLabels(headers)
        self.preview_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.preview_table, 1)
        return tab

    def _scope(self) -> tuple[list[str] | None, list[str] | None]:
        scope = self.scope.currentData()
        if scope == "project":
            return None, None
        if not self.app.selected:
            raise FurnitureError(tr("Choose a cabinet in the panel first."))
        if scope == "cabinet":
            return [self.app.selected], None
        roles = list(getattr(self.app, "_part_roles", ()) or ())
        if not roles:
            raise FurnitureError(tr("Open the part with \"This part\" in the panel first (click it in 3D)."))
        return [self.app.selected], roles

    def preview(self) -> service.Plan | None:
        from mobilya.services import bound_joints
        if not self.app.project or not self.app.document:
            self.app._message(tr("Open or create a project first."), False)
            return None
        try:
            names, roles = self._scope()
            self.plan = service.plan(self.app.project, self.library, self.apply_set.currentData(), names, roles,
                                     joint_sets=bound_joints.library(self.app.settings.data_dir))
        except FurnitureError as exc:
            self.app._message(str(exc), False)
            return None
        plan = self.plan
        self.preview_table.setRowCount(len(plan.proposals))
        for index, item in enumerate(plan.proposals):
            cells = (item.unit, item.part, tr(model.ACTION_NAMES[item.key]), str(item.current), str(item.proposed),
                     item.rule_name + (f" ({tr('project')})" if item.source == "project" else ""),
                     service.status_text(item), item.reason)
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if column == 6:
                    from mobilya.ui.qt import QColor
                    cell.setForeground(QColor(STATUS_COLORS[item.status]))
                self.preview_table.setItem(index, column, cell)
        self.summary.setText(tr(
            "{set}: {change} to change, {same} already so, {kept} kept (own setting), {conflict} conflicts, {refused} "
            "cannot be applied; {cabinets} cabinets and {bound} bound parts change.", set=plan.stamp,
            change=plan.count("change"), same=plan.count("same"), kept=plan.count("kept"),
            conflict=plan.count("conflict"), refused=plan.count("refused"), cabinets=len(plan.units),
            bound=len(plan.bound)) + ("\n" + "\n".join(plan.notes) if plan.notes else ""))
        self.tabs.setCurrentIndex(3)
        return plan

    def apply(self) -> bool:
        plan = self.preview()
        if plan is None:
            return False
        if plan.empty:
            self.app._message(tr("Nothing to change: the parts are as the rules want them."), True)
            return False
        ok = True
        if plan.units:
            ok = self.app._dispatch("units_change", {**self.app._context(), "units": plan.units,
                                                     "title": service.TITLE})
        for item in plan.bound if ok else ():
            ok = self.app._dispatch("bound_update", {**self.app._context(), "bound": item["name"],
                                                     "spec": item["spec"]}) and ok
        if ok:
            self.app._message(tr("Production rules applied: {set}.", set=plan.stamp), True)
            self.preview()
        return ok


__all__ = ["OPERATOR_TEXTS", "ProductionRulesDialog", "RuleDialog", "SCOPES"]
