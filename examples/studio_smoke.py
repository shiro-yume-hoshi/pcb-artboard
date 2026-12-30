"""Exercise actual Tk buttons with the checked-in sample generators and no EDA."""
import json
import shutil
import tempfile
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from pcb_artboard import studio


def main():
    root = tk.Tk()
    root.withdraw()
    errors = []
    pages = []
    root.report_callback_exception = lambda kind, exc, tb: (errors.append(exc), root.destroy())

    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        sample = Path("examples/samples/card_900x1800.png").resolve(strict=True)
        fixture = Path("runs/exposure-demo").resolve(strict=True)
        board = base / "fixture"
        shutil.copytree(fixture / "assets", board / "assets")
        shutil.copy(fixture / "build_plan.json", board)
        shutil.copy(fixture / "shifted/synthetic.zip", board / "artboard_gerber.zip")

        def exercise():
            widgets = root.winfo_children()[0].winfo_children()
            buttons = {w.cget("text"): w for w in widgets if isinstance(w, ttk.Button)}
            buttons["选择图片"].invoke()
            for w in widgets:
                if isinstance(w, ttk.Radiobutton):
                    w.invoke()
            dry = buttons["离线生成方案"]
            dry.invoke()

            def poll(reviewing=False):
                if dry.instate(["disabled"]):
                    root.after(100, poll, reviewing)
                elif not reviewing:
                    buttons["复验已有输出目录"].invoke()
                    root.after(100, poll, True)
                else:
                    root.destroy()
            poll()

        root.after(50, exercise)
        root.after(45000, root.destroy)
        with patch.object(tk, "Tk", return_value=root), \
             patch.object(filedialog, "askopenfilename", return_value=str(sample)), \
             patch.object(filedialog, "askdirectory", return_value=str(board)), \
             patch.object(messagebox, "showerror", side_effect=lambda *a: errors.append(a)), \
             patch.object(studio.webbrowser, "open", side_effect=pages.append), \
             patch.object(Path, "cwd", return_value=base):
            studio.main()
        assert not errors, errors
        assert len(pages) == 1, pages
        outputs = base / "artboard-runs"
        plan, = outputs.glob("*/build_plan.json")
        report, = outputs.glob("*/checks.json")
        assert json.loads(plan.read_text("utf-8"))["preset"] == "color"
        assert not json.loads(report.read_text("utf-8"))["ok"]
        assert report.with_name("review.html").as_uri() == pages[0]
        print("Studio buttons passed")


if __name__ == "__main__":
    main()
