"""Desktop studio. Keep LCEDA and geometry work off the Tk event loop."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import webbrowser
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

from .imaging import load_rgb, two_tone_masks
from .planner import build_plan
from .presets import get_preset


def run_cli(out, *args):
    result = subprocess.run([sys.executable, "-m", "pcb_artboard.cli", *map(str, args)],
                            capture_output=True, encoding="utf-8", env=dict(os.environ, PYTHONUTF8="1"))
    with (out / "studio.log").open("a", encoding="utf-8") as log:
        log.write(result.stdout + result.stderr)
    if result.returncode not in (0, 2):
        raise ValueError((result.stderr or result.stdout)[-450:] or "执行失败，请查看 studio.log")
    return result


def build(out, source, preset, dimensions, live):
    args = ["build", source, "--preset", preset, "--out", out]
    for key, value in dimensions.items():
        args.extend(["--" + key.replace("_", "-"), value])
    if not live:
        args.append("--dry-run")
    status = run_cli(out, *args)
    if not (out / "build_plan.json").is_file() or (live and not (out / "artboard_gerber.zip").is_file()):
        raise ValueError("输出不完整，请查看 studio.log")
    return status.returncode == 0


def review(folder, out, project=None, repair=None):
    archive = (repair / "after" if repair else folder) / "artboard_gerber.zip"
    args = [archive, "--plan", folder / "build_plan.json"]
    if project:
        args.extend(["--color-project", project])
    check = run_cli(out, "check", *args, "--geometry-out", out, "--json")
    report = json.loads(check.stdout)
    (out / "checks.json").write_text(check.stdout, encoding="utf-8")
    if repair:
        args.extend(["--repair-dir", repair])
    run_cli(out, "preview", *args, "--out", out)
    return report["ok"] and check.returncode == 0


def render(image, preset, plan, metal=True, ink=True):
    w, h = plan["board_mm"]
    if min(w, h) <= 0:
        raise ValueError("板框尺寸过小")
    scale = min(530 / w, 410 / h)
    size = tuple(max(1, round(v * scale)) for v in (w, h))
    board = Image.new("RGB", size, "#151b21" if preset == "gold" else "#f6f5ee")
    art = image.copy()
    inset = round(plan["art"]["start_x_mil"] * .0254 * scale)
    art = art.resize(tuple(max(1, v - 2 * inset) for v in size), Image.Resampling.LANCZOS)
    if preset == "gold":
        masks = two_tone_masks(art, get_preset(preset))
        for layer, color in (("gold", "#efc36c"), ("silk", "#fffaf0")):
            if not (metal if layer == "gold" else ink):
                continue
            board.paste(color, (inset, inset, inset + art.width, inset + art.height),
                        masks[layer].convert("L"))
    else:
        if ink:
            board.paste(art, (inset, inset))
        frame = plan.get("frame")
        if frame and metal:
            points = [(round(x * scale), round(y * scale)) for x, y in frame["points_mm"]]
            ImageDraw.Draw(board).line(points + points[:1], fill="#efc36c",
                                       width=max(1, round(frame["width_mm"] * scale)))
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0]-1, size[1]-1),
                                          radius=plan["corner_radius_mm"] * scale, fill=255)
    board.putalpha(mask)
    return board


def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    from PIL import ImageTk

    root = tk.Tk()
    root.title("PCB Artboard   /   艺术板工作台")
    root.configure(bg="#111921")
    pool = ThreadPoolExecutor(1)
    busy = False
    image = source = output = last_build = None
    preset = tk.StringVar(value="gold")
    status = tk.StringVar(value="选择一张 PNG 或 JPEG，或直接复验已有工程的导出目录。")
    left = tk.Frame(root, bg="#f4f6f7", padx=24, pady=20)
    left.pack(side="left", fill="y")
    right = tk.Frame(root, bg="#111921", padx=22, pady=20)
    right.pack(side="left", expand=True, fill="both")

    def label(text, size=10):
        tk.Label(left, text=text, bg="#f4f6f7", fg="#20313b",
                 font=("Microsoft YaHei UI", size, "bold")).pack(anchor="w", pady=(8, 4))

    def button(text, fn):
        b = ttk.Button(left, text=text, command=fn, width=32)
        b.pack(fill="x", ipady=4, pady=3)
        return b

    def show(img):
        canvas.photo = ImageTk.PhotoImage(img)
        canvas.delete("art")
        canvas.create_image(280, 218, image=canvas.photo, tags="art")

    def params():
        return {k: float(v.get()) for k, v in fields.items()}

    def refresh(*_):
        if image is None or busy:
            return
        try:
            plan = build_plan(preset.get(), *original, **params())
            show(render(image, preset.get(), plan, metal.get(), ink.get()))
            w, h = plan["board_mm"]
            caption.set(f"工艺示意    /    {w:g} × {h:g} mm    ·    {plan['effective_dpi']} dpi")
            status.set("  ".join(plan["warnings"]) or "示意图按缩略图分色，实际层叠请以 Gerber 复验为准。")
        except (ValueError, OverflowError) as exc:
            canvas.delete("art")
            caption.set("等待有效尺寸")
            status.set(f"请检查尺寸  {exc}")

    def defaults():
        p = get_preset(preset.get())
        for key, var in fields.items():
            var.set(str(getattr(p, key)))

    def choose():
        nonlocal source, image, original
        name = filedialog.askopenfilename(filetypes=[("图片", "*.png *.jpg *.jpeg")])
        if name:
            try:
                im = load_rgb(name)
                original = im.size
                im.thumbnail((1060, 820))
                source, image = Path(name), im
                filename.set(source.name)
                refresh()
            except Exception as exc:
                messagebox.showerror("读图失败", str(exc))

    def start(mode):
        nonlocal busy, output, last_build
        if busy:
            return
        if mode in ("review", "compare"):
            name = filedialog.askdirectory(initialdir=str(last_build or Path.cwd()),
                                           title="选择包含 build_plan.json 和 artboard_gerber.zip 的目录")
            if not name:
                return
            folder = Path(name)
            try:
                color = json.loads((folder / "build_plan.json").read_text("utf-8"))["mode"] == "full_color"
            except (OSError, ValueError, KeyError, TypeError):
                return messagebox.showerror("目录无效", "请选择建板输出目录")
            project = repair = None
            if mode == "compare":
                if color:
                    return messagebox.showerror("工艺不符", "请选择黑金原始建板目录")
                result = filedialog.askdirectory(title="再选择含 repair.json、before 和 after 的修复结果目录")
                if not result:
                    return
                repair = Path(result)
            if color:
                project = filedialog.askopenfilename(filetypes=[("彩印工程", "*.eprj3")])
                if not project:
                    return
        else:
            if not source:
                return choose()
            try:
                dims = params()
                style = preset.get()
                plan = build_plan(style, *original, **dims)
                if min(plan["board_mm"]) <= 0:
                    raise ValueError("板框尺寸过小")
                if style == "color":
                    w, h = plan["art"]["print_px"]
                    if w * h > 50000000:
                        raise ValueError("彩印超过工作台的 5000 万像素限制，请缩小图案宽度")
                refresh()
            except (ValueError, OverflowError) as exc:
                return messagebox.showerror("尺寸无效", str(exc))
            if mode == "live" and not messagebox.askyesno("真实建板", "将启动嘉立创 EDA 并新建工程，是否继续？"):
                return
        base = Path.cwd() / "artboard-runs"
        try:
            base.mkdir(exist_ok=True)
            output = Path(tempfile.mkdtemp(prefix="studio-", dir=base))
        except OSError as exc:
            return messagebox.showerror("输出目录不可写", str(exc))
        busy = True
        for widget in controls:
            widget.configure(state="disabled")
        status.set("正在处理，请保留此窗口…")
        progress.start()
        if mode in ("review", "compare"):
            job = pool.submit(review, folder, output, project, repair)
        else:
            job = pool.submit(build, output, source, style, dims, mode == "live")

        def finish():
            nonlocal busy, last_build
            if not job.done():
                root.after(180, finish)
                return
            busy = False
            progress.stop()
            for widget in controls:
                widget.configure(state="normal")
            try:
                ok = job.result()
                if mode == "live":
                    last_build = output
                if mode in ("review", "compare"):
                    with Image.open(output / "preview.png") as im:
                        im.thumbnail((530, 410))
                        show(im)
                    checks = json.loads((output / "checks.json").read_text("utf-8"))["checks"]
                    evidence = next((item["evidence"] for item in checks if item["id"] == "geometry"), {})
                    coverage = evidence.get("coverage_pct")
                    caption.set("Gerber 复验    /    " + (f"覆盖率 {coverage:.6f}%" if coverage is not None else "几何未知"))
                    webbrowser.open((output / "review.html").as_uri())
                status.set(({"compare": "修复对比已打开", "review": "复验通过", "dry": "已生成方案与脚本", "live": "已导出，请选择输出目录复验"}[mode]
                            if ok else "检查未通过，请查看报告") + "  ·  " + output.name)
            except Exception as exc:
                status.set("执行失败，诊断保存在输出目录")
                messagebox.showerror("处理失败", str(exc))
        finish()

    original = None
    label("PCB Artboard", 18)
    ttk.Label(left, text="艺术板工作台    /    STUDIO  0.4").pack(anchor="w", pady=(0, 8))
    filename = tk.StringVar(value="未选择素材")
    button("选择图片", choose)
    ttk.Label(left, textvariable=filename, wraplength=234).pack(anchor="w")
    label("01    制作工艺")
    for key, title in (("gold", "黑金版画"), ("color", "彩色丝印")):
        ttk.Radiobutton(left, text=title, variable=preset, value=key, command=defaults).pack(anchor="w", pady=3)
    label("02    尺寸  /  mm")
    fields = {}
    for key, title in (("art_width_mm", "图案宽度"), ("margin_mm", "四周留边"), ("corner_radius_mm", "圆角半径")):
        row = ttk.Frame(left)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=title).pack(side="left")
        fields[key] = tk.StringVar()
        ttk.Entry(row, textvariable=fields[key], width=12).pack(side="right")
        fields[key].trace_add("write", refresh)
    defaults()
    label("03    输出与验证")
    button("离线生成方案", lambda: start("dry"))
    button("在 EDA 新建工程", lambda: start("live"))
    button("复验已有输出目录", lambda: start("review"))
    button("修复前后对比", lambda: start("compare"))

    def open_output():
        if not output:
            status.set("尚无输出")
        elif os.name == "nt":
            os.startfile(output)
        else:
            webbrowser.open(output.as_uri())

    button("打开本次输出", open_output)
    metal, ink = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    toolbar = tk.Frame(right, bg="#111921")
    toolbar.pack()
    toggles = []
    for text, state in (("沉金图案 / 金框", metal), ("白丝印 / 彩印", ink)):
        toggle = tk.Checkbutton(toolbar, text=text, variable=state, command=refresh,
                                bg="#111921", fg="#e4ebed", activeforeground="#efc36c",
                                activebackground="#111921", selectcolor="#284047", padx=12)
        toggle.pack(side="left")
        toggles.append(toggle)
    controls = toggles + [w for group in left.winfo_children() for w in [group, *group.winfo_children()]
                if isinstance(w, (ttk.Entry, ttk.Button, ttk.Radiobutton))]
    caption = tk.StringVar(value="ARTBOARD    /    工艺预览")
    for var in (caption, status):
        tk.Label(right, textvariable=var, bg="#111921", fg="#eac77c", wraplength=550,
                 font=("Microsoft YaHei UI", 11)).pack(pady=8)
        if var is caption:
            canvas = tk.Canvas(right, width=560, height=436, bg="#192731", highlightthickness=0)
            canvas.pack(expand=True)
            for x in range(10, 560, 20):
                for y in range(8, 436, 20):
                    canvas.create_line(x, y, x+2, y, fill="#354651")
    progress = ttk.Progressbar(right, mode="indeterminate")
    progress.pack(fill="x")
    root.protocol("WM_DELETE_WINDOW", lambda: status.set("请等待任务结束后关闭") if busy else root.destroy())
    root.mainloop()
    pool.shutdown()


if __name__ == "__main__":
    main()
