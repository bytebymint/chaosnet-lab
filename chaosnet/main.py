from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import PySide6

_DLL_DIRECTORY = None
if os.name == "nt" and hasattr(os, "add_dll_directory"):
    _DLL_DIRECTORY = os.add_dll_directory(str(Path(PySide6.__file__).parent))

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from chaosnet.backends.windows_arp_lab import WindowsArpLabConfig
from chaosnet.backends.windows_divert import WindowsDivertConfig
from chaosnet.ui.bridge import DemoLabController
from chaosnet.ui.windows_bridge import WindowsLabController


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ChaosNet network chaos laboratory")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--demo",
        action="store_true",
        help="use the safe synthetic desktop backend",
    )
    mode.add_argument(
        "--windows-arp-lab-config",
        type=Path,
        metavar="PATH",
        help="use the allowlist-only isolated Windows ARP relay backend",
    )
    mode.add_argument(
        "--windows-real-config",
        type=Path,
        metavar="PATH",
        help="use the real Windows WinDivert gateway/bridge backend",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    QCoreApplication.setOrganizationName("ChaosNet")
    QCoreApplication.setApplicationName("ChaosNet")
    app = QGuiApplication(sys.argv[:1])
    app.setFont(QFont("Segoe UI", 10))
    try:
        if args.windows_real_config:
            controller = WindowsLabController(
                WindowsDivertConfig.from_json_file(args.windows_real_config)
            )
        elif args.windows_arp_lab_config:
            controller = WindowsLabController(
                WindowsArpLabConfig.from_json_file(args.windows_arp_lab_config)
            )
        elif args.demo or os.name != "nt":
            controller = DemoLabController()
        else:
            controller = WindowsLabController()
    except Exception as error:
        print(f"ChaosNet configuration error: {error}", file=sys.stderr)
        return 2
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("lab", controller)
    engine.rootContext().setContextProperty("setup", getattr(controller, "setup_controller", None))
    qml_path = Path(__file__).parent / "ui" / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        return 1
    if isinstance(controller, WindowsLabController):
        app.aboutToQuit.connect(controller.shutdown)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
