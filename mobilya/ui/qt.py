"""One Qt import for FreeCAD 1.0 (Qt5/PySide2) and newer builds (Qt6/PySide6).

Inside FreeCAD the binding FreeCAD already loaded is reused, so two Qt versions are never
loaded into one process. Outside FreeCAD (tests, tools) PySide6 is preferred.
Every ``Q*`` class plus ``Qt``, ``Signal`` and ``Slot`` is re-exported from here.
"""
import sys

if "PySide6" in sys.modules or ("PySide2" not in sys.modules and "FreeCAD" not in sys.modules):
    try:
        from PySide6 import QtCore, QtGui, QtWidgets
        QT6 = True
    except ImportError:  # pragma: no cover - depends on the installation
        from PySide2 import QtCore, QtGui, QtWidgets
        QT6 = False
else:
    try:
        from PySide2 import QtCore, QtGui, QtWidgets
        QT6 = False
    except ImportError:  # pragma: no cover
        from PySide6 import QtCore, QtGui, QtWidgets
        QT6 = True

try:  # tests drive widgets with QTest; not needed at runtime
    QtTest = __import__(f"{QtCore.__name__.split('.')[0]}.QtTest", fromlist=["QtTest"])
except ImportError:  # pragma: no cover
    QtTest = None

# QAction/QShortcut live in QtWidgets on Qt5 and QtGui on Qt6: export whichever exists.
for _module in (QtWidgets, QtGui, QtCore, *([QtTest] if QtTest else [])):
    for _name in dir(_module):
        if (_name.startswith("Q") or _name == "Qt") and _name not in globals():
            globals()[_name] = getattr(_module, _name)
Signal = QtCore.Signal
Slot = QtCore.Slot
del _module, _name


def font_points(painter, points: float) -> float:
    """Point size that comes out as ``points`` on the painter's device.

    PySide2 (FreeCAD 1.0) reports 72 dpi for a QPdfWriter whatever its resolution, so text in PDFs
    would shrink by 72/resolution; geometry is unaffected.
    """
    device = painter.device()
    if isinstance(device, QtGui.QPdfWriter):
        reported = device.logicalDpiY()
        if reported and reported != device.resolution():
            return points * device.resolution() / reported
    return points
