from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from config import WorkstationConfig, load_config
from db.database import init_db, get_connection
from db import models
from logic.packing import PackingConfig, scan_barcode, close_box as logic_close_box
from logic.shift_balance import close_shift_with_balance
from hardware.scales import ScalesPoller


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.ws_config: WorkstationConfig = load_config()
        self.title(f"Упаковка — РМ {self.ws_config.workstation_id}")
        self.geometry("960x720")
        self.resizable(True, True)
        init_db()
        self._build_ui()
        self.refresh()
        self._start_scales()
        # автофокус на поле штрихкода при старте
        self.after(100, self.entry_barcode.focus_set)

    def _start_scales(self):
        def on_weight(w: float):
            self.after(0, lambda: self.lbl_scales_weight.config(
                text=f"Весы: {w:.3f} кг", fg="#2471a3"
            ))
        self._poller = ScalesPoller(on_weight=on_weight)
        self._poller.start()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        self._poller.stop()
        self.destroy()

    def _packing_config(self) -> PackingConfig:
        return PackingConfig(
            mode=self.ws_config.mode,
            target_weight=self.ws_config.target_weight,
            tolerance=self.ws_config.tolerance,
        )

    # ------------------------------------------------------------------
    # Главный UI: две вкладки
    # ------------------------------------------------------------------

    def _build_ui(self):
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        tab_op = tk.Frame(self.notebook)
        self.notebook.add(tab_op, text="  Рабочее место  ")
        self._build_operator_tab(tab_op)

        tab_adm = tk.Frame(self.notebook)
        self.notebook.add(tab_adm, text="  Управление  ")
        self._build_admin_tab(tab_adm)

        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_change)

    def _on_tab_change(self, _event=None):
        self.refresh()
        if self.notebook.index(self.notebook.select()) == 0:
            self.after(100, self.entry_barcode.focus_set)

    # ------------------------------------------------------------------
    # Вкладка «Рабочее место»
    # ------------------------------------------------------------------

    def _build_operator_tab(self, parent: tk.Frame):
        # --- строка состояния смены ---
        top = tk.Frame(parent, pady=6, padx=12)
        top.pack(fill=tk.X)

        tk.Label(top, text="Смена:", font=("", 10, "bold")).pack(side=tk.LEFT)
        self.lbl_op_shift = tk.Label(top, text="—", font=("", 10))
        self.lbl_op_shift.pack(side=tk.LEFT, padx=6)

        ttk.Separator(top, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        mode_text = (
            "свободный"
            if self.ws_config.mode == "free"
            else f"фиксированный  {self.ws_config.target_weight} ± {self.ws_config.tolerance} кг"
        )
        tk.Label(
            top,
            text=f"РМ: {self.ws_config.workstation_id}   |   Режим: {mode_text}",
            font=("", 10),
        ).pack(side=tk.LEFT)

        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=8)

        # --- ввод штрихкода ---
        scan_row = tk.Frame(parent, pady=10, padx=12)
        scan_row.pack(fill=tk.X)

        tk.Label(scan_row, text="Штрихкод:", font=("", 14)).pack(side=tk.LEFT)
        self.entry_barcode = tk.Entry(scan_row, font=("Courier", 16), width=32)
        self.entry_barcode.pack(side=tk.LEFT, padx=8)
        self.entry_barcode.bind("<Return>", self._on_scan)
        self.entry_barcode.bind("<KP_Enter>", self._on_scan)

        tk.Button(
            scan_row, text="Сканировать", font=("", 11), command=self._on_scan
        ).pack(side=tk.LEFT, padx=4)

        # --- список упаковок текущего ящика ---
        box_frame = tk.LabelFrame(parent, text="Текущий ящик", padx=8, pady=8)
        box_frame.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 4))

        self.tree_scan = ttk.Treeview(
            box_frame, columns=("штрихкод", "вес (кг)"), show="headings", height=12
        )
        self.tree_scan.heading("штрихкод", text="Штрихкод")
        self.tree_scan.heading("вес (кг)", text="Вес (кг)")
        self.tree_scan.column("штрихкод", width=350, anchor=tk.W)
        self.tree_scan.column("вес (кг)", width=130, anchor=tk.CENTER)

        sb = ttk.Scrollbar(box_frame, orient=tk.VERTICAL, command=self.tree_scan.yview)
        self.tree_scan.configure(yscrollcommand=sb.set)
        self.tree_scan.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

        # --- итоги + кнопка закрытия ---
        bottom = tk.Frame(parent, pady=8, padx=12)
        bottom.pack(fill=tk.X)

        self.lbl_pkg_count = tk.Label(bottom, text="Упаковок: 0", font=("", 14))
        self.lbl_pkg_count.pack(side=tk.LEFT, padx=12)

        self.lbl_total_weight = tk.Label(bottom, text="Вес: 0.000 кг", font=("", 18, "bold"))
        self.lbl_total_weight.pack(side=tk.LEFT, padx=12)

        ttk.Separator(bottom, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y, padx=10)

        self.lbl_scales_weight = tk.Label(
            bottom, text="Весы: —", font=("", 13), fg="gray"
        )
        self.lbl_scales_weight.pack(side=tk.LEFT, padx=4)

        if self.ws_config.mode == "fixed":
            self.lbl_target = tk.Label(
                bottom,
                text=f"Цель: {self.ws_config.target_weight} ± {self.ws_config.tolerance} кг",
                font=("", 11),
                fg="navy",
            )
            self.lbl_target.pack(side=tk.LEFT, padx=12)

        close_btn = tk.Label(
            bottom,
            text="  ЗАКРЫТЬ ЯЩИК  ",
            font=("", 13, "bold"),
            bg="#c0392b",
            fg="white",
            padx=8,
            pady=6,
            cursor="hand2",
            relief=tk.RAISED,
        )
        close_btn.pack(side=tk.RIGHT, padx=8)
        close_btn.bind("<Button-1>", lambda e: self._on_close_box())
        close_btn.bind("<Enter>", lambda e: close_btn.config(bg="#e74c3c"))
        close_btn.bind("<Leave>", lambda e: close_btn.config(bg="#c0392b"))

        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=8)

        # --- строка статуса ---
        self.lbl_status = tk.Label(
            parent, text="Готов к сканированию", font=("", 10), anchor=tk.W, padx=12, pady=4
        )
        self.lbl_status.pack(fill=tk.X)

    # --- действия оператора ---

    def _on_scan(self, _event=None):
        barcode = self.entry_barcode.get().strip()
        if not barcode:
            return
        self.entry_barcode.delete(0, tk.END)

        try:
            result = scan_barcode(
                barcode=barcode,
                workstation_id=self.ws_config.workstation_id,
                config=self._packing_config(),
            )
        except (RuntimeError, ValueError, NotImplementedError) as exc:
            self._set_status(str(exc), error=True)
            self.bell()
            self.after(100, self.entry_barcode.focus_set)
            return

        if not result.accepted:
            self._set_status(f"Отклонено: {result.reject_reason}", error=True)
            self.bell()
        else:
            msg = f"Принято: {barcode}  {result.package.weight:.3f} кг"
            if result.box_ready:
                msg += "   ✓ ящик готов к закрытию"
            self._set_status(msg, error=False)

        self._refresh_operator_box()
        self.after(100, self.entry_barcode.focus_set)

    def _on_close_box(self):
        try:
            box = logic_close_box(workstation_id=self.ws_config.workstation_id)
        except RuntimeError as exc:
            messagebox.showwarning("Закрыть ящик", str(exc))
            return
        messagebox.showinfo(
            "Ящик закрыт",
            f"Ящик #{box.id} закрыт\nУпаковок: {box.package_count}\nВес: {box.total_weight:.3f} кг",
        )
        self._clear_scan_tree()
        self._set_status(f"Ящик #{box.id} закрыт. Следующий откроется при первом сканировании.")
        self.after(100, self.entry_barcode.focus_set)

    def _refresh_operator_box(self):
        box = models.get_open_box(self.ws_config.workstation_id)
        self._clear_scan_tree()
        if box is None:
            return
        for pkg in models.get_packages_in_box(box.id):
            self.tree_scan.insert("", tk.END, values=(pkg.barcode, f"{pkg.weight:.3f}"))
        self.lbl_pkg_count.config(text=f"Упаковок: {box.package_count}")
        self.lbl_total_weight.config(text=f"Вес: {box.total_weight:.3f} кг")

    def _clear_scan_tree(self):
        for item in self.tree_scan.get_children():
            self.tree_scan.delete(item)
        self.lbl_pkg_count.config(text="Упаковок: 0")
        self.lbl_total_weight.config(text="Вес: 0.000 кг")

    def _set_status(self, msg: str, error: bool = False):
        self.lbl_status.config(text=msg, fg="#c0392b" if error else "#27ae60")

    # ------------------------------------------------------------------
    # Вкладка «Управление»
    # ------------------------------------------------------------------

    def _build_admin_tab(self, parent: tk.Frame):
        # --- верхняя панель: смена ---
        top = tk.Frame(parent, pady=8, padx=12)
        top.pack(fill=tk.X)

        tk.Label(top, text="Смена:", font=("", 11, "bold")).pack(side=tk.LEFT)
        self.lbl_shift = tk.Label(top, text="—", font=("", 11))
        self.lbl_shift.pack(side=tk.LEFT, padx=8)

        tk.Button(top, text="Открыть смену", command=self._open_shift).pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="Закрыть смену", command=self._close_shift).pack(side=tk.LEFT, padx=4)
        tk.Button(
            top, text="↩ Отменить закрытие смены", command=self._reopen_shift, fg="darkred"
        ).pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="История смен", command=self._show_history).pack(side=tk.LEFT, padx=12)
        tk.Button(top, text="Обновить", command=self.refresh).pack(side=tk.RIGHT)
        tk.Button(top, text="⚙ Настройки", command=self._show_settings).pack(side=tk.RIGHT, padx=4)

        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=12)

        # --- таблица ящиков ---
        frame_boxes = tk.LabelFrame(parent, text="Ящики текущей смены", padx=8, pady=8)
        frame_boxes.pack(fill=tk.BOTH, expand=True, padx=12, pady=8)

        columns = ("id", "магазин", "статус", "упаковок", "вес (кг)", "открыт", "закрыт")
        self.tree = ttk.Treeview(
            frame_boxes, columns=columns, show="headings", height=12, selectmode="browse"
        )
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=100, anchor=tk.CENTER)
        self.tree.column("магазин", width=150)
        self.tree.column("открыт", width=150)
        self.tree.column("закрыт", width=150)

        scrollbar = ttk.Scrollbar(frame_boxes, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # --- кнопки для ящика ---
        frame_box_actions = tk.Frame(parent, padx=12, pady=4)
        frame_box_actions.pack(fill=tk.X)

        tk.Label(frame_box_actions, text="Выбранный ящик:").pack(side=tk.LEFT)
        tk.Button(
            frame_box_actions, text="↩ Переоткрыть ящик", command=self._reopen_box, fg="darkred"
        ).pack(side=tk.LEFT, padx=8)
        tk.Button(
            frame_box_actions, text="📦 Показать упаковки", command=self._show_packages
        ).pack(side=tk.LEFT, padx=4)
        tk.Button(
            frame_box_actions, text="✏️ Изменить магазин", command=self._change_store
        ).pack(side=tk.LEFT, padx=4)
        tk.Button(
            frame_box_actions, text="📊 Отчёт по магазинам", command=self._show_store_report
        ).pack(side=tk.LEFT, padx=16)

        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, padx=12)

        # --- баланс смены ---
        frame_balance = tk.LabelFrame(parent, text="Баланс смены", padx=8, pady=8)
        frame_balance.pack(fill=tk.X, padx=12, pady=(0, 12))

        self.lbl_scale = tk.Label(frame_balance, text="Вес с весов: —")
        self.lbl_scale.grid(row=0, column=0, padx=16)
        self.lbl_packed = tk.Label(frame_balance, text="Упаковано: —")
        self.lbl_packed.grid(row=0, column=1, padx=16)
        self.lbl_remainder = tk.Label(frame_balance, text="Остаток в линии: —")
        self.lbl_remainder.grid(row=0, column=2, padx=16)
        self.lbl_diff = tk.Label(frame_balance, text="Разница: —", font=("", 10, "bold"))
        self.lbl_diff.grid(row=0, column=3, padx=16)

    # ------------------------------------------------------------------
    # Действия — смена
    # ------------------------------------------------------------------

    def _open_shift(self):
        if models.get_open_shift():
            messagebox.showwarning("Смена", "Смена уже открыта")
            return
        operator = simpledialog.askstring("Открыть смену", "Имя оператора (необязательно):")
        models.open_shift(operator=operator or None)
        self.refresh()

    def _close_shift(self):
        shift = models.get_open_shift()
        if not shift:
            messagebox.showwarning("Смена", "Нет активной смены")
            return
        closed_by = simpledialog.askstring("Закрыть смену", "Кто закрывает смену (имя):")
        if closed_by is None:
            return
        remainder_str = simpledialog.askstring(
            "Закрыть смену", "Остаток в линии (кг):", initialvalue="0.0"
        )
        if remainder_str is None:
            return
        try:
            remainder = float(remainder_str.replace(",", "."))
        except ValueError:
            messagebox.showerror("Ошибка", "Введите число")
            return
        try:
            _, balance = close_shift_with_balance(
                line_remainder=remainder, closed_by=closed_by or None
            )
        except RuntimeError as exc:
            messagebox.showerror("Ошибка", str(exc))
            return
        messagebox.showinfo(
            "Смена закрыта",
            f"Упаковано: {balance.total_packed_weight:.3f} кг\n"
            f"Вес с весов: {balance.total_scale_weight:.3f} кг\n"
            f"Остаток: {balance.line_remainder:.3f} кг\n"
            f"Разница: {balance.difference:.3f} кг",
        )
        self.refresh()

    def _reopen_shift(self):
        if models.get_open_shift():
            messagebox.showwarning("Смена", "Смена уже открыта")
            return
        if not messagebox.askyesno(
            "Отменить закрытие смены",
            "Переоткрыть последнюю закрытую смену?\nБаланс смены будет удалён.",
        ):
            return
        with get_connection() as conn:
            row = conn.execute(
                "SELECT id FROM shifts WHERE status = 'closed' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        if not row:
            messagebox.showwarning("Смена", "Нет закрытых смен")
            return
        models.reopen_shift(row["id"])
        self.refresh()

    # ------------------------------------------------------------------
    # Действия — ящик
    # ------------------------------------------------------------------

    def _selected_box_id(self) -> int | None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Ящик", "Выберите ящик в таблице")
            return None
        return int(self.tree.item(sel[0])["values"][0])

    def _reopen_box(self):
        box_id = self._selected_box_id()
        if box_id is None:
            return
        box = models.get_box(box_id)
        if box.status == "open":
            messagebox.showwarning("Ящик", "Ящик уже открыт")
            return
        if not messagebox.askyesno("Переоткрыть ящик", f"Переоткрыть ящик #{box_id}?"):
            return
        models.reopen_box(box_id)
        self.refresh()

    def _show_packages(self):
        box_id = self._selected_box_id()
        if box_id is None:
            return
        packages = models.get_packages_in_box(box_id)
        if not packages:
            messagebox.showinfo("Упаковки", f"В ящике #{box_id} нет упаковок")
            return
        PackagesWindow(self, box_id, packages)

    def _show_history(self):
        HistoryWindow(self)

    def _change_store(self):
        box_id = self._selected_box_id()
        if box_id is None:
            return
        store = simpledialog.askstring("Магазин", "Название магазина:")
        if store is None:
            return
        with get_connection() as conn:
            conn.execute("UPDATE boxes SET store = ? WHERE id = ?", (store or None, box_id))
        self.refresh()

    def _show_store_report(self):
        StoreReportWindow(self)

    def _show_settings(self):
        SettingsWindow(self)

    # ------------------------------------------------------------------
    # Refresh
    # ------------------------------------------------------------------

    def refresh(self):
        shift = models.get_open_shift()

        # вкладка оператора
        if shift:
            self.lbl_op_shift.config(
                text=f"#{shift.id}  с {shift.started_at}  оп: {shift.operator or '—'}",
                fg="green",
            )
        else:
            self.lbl_op_shift.config(text="нет активной смены", fg="gray")
        self._refresh_operator_box()

        # вкладка управления
        if shift:
            self.lbl_shift.config(
                text=f"#{shift.id}  открыта с {shift.started_at}  оператор: {shift.operator or '—'}",
                fg="green",
            )
            self._load_boxes(shift.id)
            self._load_balance(shift.id)
        else:
            self.lbl_shift.config(text="нет активной смены", fg="gray")
            self._clear_boxes()
            self._clear_balance()

    def _load_boxes(self, shift_id: int):
        self._clear_boxes()
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT id, store, status, package_count, total_weight, created_at, closed_at "
                "FROM boxes WHERE shift_id = ? ORDER BY id",
                (shift_id,),
            ).fetchall()
        for row in rows:
            self.tree.insert(
                "",
                tk.END,
                values=(
                    row["id"],
                    row["store"] or "—",
                    "открыт" if row["status"] == "open" else "закрыт",
                    row["package_count"],
                    f"{row['total_weight']:.3f}",
                    row["created_at"] or "—",
                    row["closed_at"] or "—",
                ),
            )

    def _load_balance(self, shift_id: int):
        with get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM shift_balance WHERE shift_id = ?", (shift_id,)
            ).fetchone()
        if row:
            self.lbl_scale.config(text=f"Вес с весов: {row['total_scale_weight']:.3f} кг")
            self.lbl_packed.config(text=f"Упаковано: {row['total_packed_weight']:.3f} кг")
            self.lbl_remainder.config(text=f"Остаток в линии: {row['line_remainder']:.3f} кг")
            diff = row["difference"]
            self.lbl_diff.config(
                text=f"Разница: {diff:.3f} кг",
                fg="red" if abs(diff) > 0.5 else "black",
            )

    def _clear_boxes(self):
        for item in self.tree.get_children():
            self.tree.delete(item)

    def _clear_balance(self):
        self.lbl_scale.config(text="Вес с весов: —")
        self.lbl_packed.config(text="Упаковано: —")
        self.lbl_remainder.config(text="Остаток в линии: —")
        self.lbl_diff.config(text="Разница: —", fg="black")


# ------------------------------------------------------------------
# Окно упаковок ящика
# ------------------------------------------------------------------


class PackagesWindow(tk.Toplevel):
    def __init__(self, parent: App, box_id: int, packages):
        super().__init__(parent)
        self.parent = parent
        self.box_id = box_id
        self.title(f"Упаковки ящика #{box_id}")
        self.geometry("600x400")
        self._build_ui(packages)

    def _build_ui(self, packages):
        columns = ("id", "штрихкод", "вес (кг)", "время")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=15)
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=130, anchor=tk.CENTER)
        self.tree.column("штрихкод", width=180)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        for pkg in packages:
            self.tree.insert(
                "", tk.END, values=(pkg.id, pkg.barcode, f"{pkg.weight:.3f}", pkg.scanned_at)
            )

        btn_frame = tk.Frame(self, pady=6)
        btn_frame.pack()
        tk.Button(
            btn_frame,
            text="↩ Удалить выбранную упаковку",
            command=self._remove_package,
            fg="darkred",
        ).pack()

    def _remove_package(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showwarning("Упаковка", "Выберите упаковку")
            return
        pkg_id = int(self.tree.item(sel[0])["values"][0])
        barcode = self.tree.item(sel[0])["values"][1]
        if not messagebox.askyesno(
            "Удалить упаковку",
            f"Удалить упаковку {barcode}?\nВес ящика пересчитается автоматически.",
        ):
            return
        models.remove_package(pkg_id)
        self.tree.delete(sel[0])
        self.parent.refresh()


# ------------------------------------------------------------------
# Окно истории смен
# ------------------------------------------------------------------


class HistoryWindow(tk.Toplevel):
    def __init__(self, parent: App):
        super().__init__(parent)
        self.title("История смен")
        self.geometry("1000x450")
        self._build_ui()
        self._load()

    def _build_ui(self):
        columns = (
            "id", "открыта", "закрыта", "открыл", "закрыл",
            "ящиков", "упаковано (кг)", "с весов (кг)", "остаток (кг)", "разница (кг)", "статус",
        )
        self.tree = ttk.Treeview(self, columns=columns, show="headings")
        widths = {
            "открыта": 150, "закрыта": 150, "открыл": 110, "закрыл": 110,
            "упаковано (кг)": 110, "с весов (кг)": 110, "остаток (кг)": 100, "разница (кг)": 100,
        }
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=widths.get(col, 70), anchor=tk.CENTER)

        scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8, pady=8)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y, pady=8)

        self.tree.tag_configure("loss", foreground="red")
        self.tree.tag_configure("ok", foreground="black")

    def _load(self):
        with get_connection() as conn:
            rows = conn.execute("""
                SELECT
                    s.id, s.started_at, s.ended_at, s.operator, s.closed_by, s.status,
                    COUNT(DISTINCT b.id)                AS box_count,
                    COALESCE(sb.total_packed_weight, 0) AS packed,
                    COALESCE(sb.total_scale_weight, 0)  AS scale,
                    COALESCE(sb.line_remainder, 0)      AS remainder,
                    COALESCE(sb.difference, 0)          AS diff
                FROM shifts s
                LEFT JOIN boxes b ON b.shift_id = s.id
                LEFT JOIN shift_balance sb ON sb.shift_id = s.id
                GROUP BY s.id
                ORDER BY s.id DESC
            """).fetchall()

        for row in rows:
            diff = row["diff"]
            tag = "loss" if abs(diff) > 0.5 else "ok"
            self.tree.insert(
                "", tk.END, tags=(tag,),
                values=(
                    row["id"],
                    row["started_at"] or "—",
                    row["ended_at"] or "—",
                    row["operator"] or "—",
                    row["closed_by"] or "—",
                    row["box_count"],
                    f"{row['packed']:.3f}",
                    f"{row['scale']:.3f}",
                    f"{row['remainder']:.3f}",
                    f"{diff:.3f}",
                    "открыта" if row["status"] == "open" else "закрыта",
                ),
            )


# ------------------------------------------------------------------
# Окно отчёта по магазинам
# ------------------------------------------------------------------


class StoreReportWindow(tk.Toplevel):
    def __init__(self, parent: App):
        super().__init__(parent)
        self.title("Отчёт по магазинам")
        self.geometry("800x500")
        self._build_ui()
        self._load()

    def _build_ui(self):
        filter_frame = tk.Frame(self, padx=12, pady=8)
        filter_frame.pack(fill=tk.X)

        tk.Label(filter_frame, text="С:").pack(side=tk.LEFT)
        self.entry_from = tk.Entry(filter_frame, width=12)
        self.entry_from.pack(side=tk.LEFT, padx=4)
        tk.Label(filter_frame, text="По:").pack(side=tk.LEFT, padx=(8, 0))
        self.entry_to = tk.Entry(filter_frame, width=12)
        self.entry_to.pack(side=tk.LEFT, padx=4)
        tk.Label(filter_frame, text="(формат: 2026-05-01)").pack(side=tk.LEFT, padx=4)
        tk.Button(filter_frame, text="Применить", command=self._load).pack(side=tk.LEFT, padx=8)

        lf = tk.LabelFrame(self, text="Итого по магазинам", padx=8, pady=8)
        lf.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

        columns = ("магазин", "смен", "ящиков", "упаковок", "вес (кг)")
        self.tree = ttk.Treeview(lf, columns=columns, show="headings")
        for col in columns:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=140, anchor=tk.CENTER)
        self.tree.column("магазин", width=200)

        sb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

    def _load(self):
        date_from = self.entry_from.get().strip() or "2000-01-01"
        date_to = self.entry_to.get().strip() or "2099-12-31"

        for item in self.tree.get_children():
            self.tree.delete(item)

        with get_connection() as conn:
            rows = conn.execute("""
                SELECT
                    COALESCE(b.store, '(не указан)') AS store,
                    COUNT(DISTINCT b.shift_id)        AS shift_count,
                    COUNT(DISTINCT b.id)              AS box_count,
                    COALESCE(SUM(b.package_count), 0) AS pkg_count,
                    COALESCE(SUM(b.total_weight), 0)  AS total_weight
                FROM boxes b
                JOIN shifts s ON s.id = b.shift_id
                WHERE DATE(s.started_at) BETWEEN ? AND ?
                GROUP BY store
                ORDER BY total_weight DESC
            """, (date_from, date_to)).fetchall()

        for row in rows:
            self.tree.insert(
                "", tk.END,
                values=(
                    row["store"],
                    row["shift_count"],
                    row["box_count"],
                    row["pkg_count"],
                    f"{row['total_weight']:.3f}",
                ),
            )


# ------------------------------------------------------------------
# Окно настроек рабочего места
# ------------------------------------------------------------------


class SettingsWindow(tk.Toplevel):
    def __init__(self, parent: App):
        super().__init__(parent)
        self.parent = parent
        self.title("Настройки рабочего места")
        self.geometry("380x260")
        self.resizable(False, False)
        self._build_ui()

    def _build_ui(self):
        cfg = self.parent.ws_config

        pad = {"padx": 16, "pady": 6}

        tk.Label(self, text="Настройки рабочего места", font=("", 12, "bold")).pack(pady=(16, 4))

        frame = tk.Frame(self)
        frame.pack(fill=tk.X, **pad)

        # Режим
        tk.Label(frame, text="Режим:", width=18, anchor=tk.W).grid(row=0, column=0, sticky=tk.W, pady=4)
        self.var_mode = tk.StringVar(value=cfg.mode)
        tk.Radiobutton(frame, text="Свободный", variable=self.var_mode, value="free").grid(row=0, column=1, sticky=tk.W)
        tk.Radiobutton(frame, text="Фиксированный", variable=self.var_mode, value="fixed").grid(row=0, column=2, sticky=tk.W)

        # Целевой вес
        tk.Label(frame, text="Целевой вес (кг):", width=18, anchor=tk.W).grid(row=1, column=0, sticky=tk.W, pady=4)
        self.entry_target = tk.Entry(frame, width=10)
        self.entry_target.insert(0, str(cfg.target_weight))
        self.entry_target.grid(row=1, column=1, columnspan=2, sticky=tk.W)

        # Допуск
        tk.Label(frame, text="Допуск ± (кг):", width=18, anchor=tk.W).grid(row=2, column=0, sticky=tk.W, pady=4)
        self.entry_tolerance = tk.Entry(frame, width=10)
        self.entry_tolerance.insert(0, str(cfg.tolerance))
        self.entry_tolerance.grid(row=2, column=1, columnspan=2, sticky=tk.W)

        # Номер рабочего места
        tk.Label(frame, text="Рабочее место №:", width=18, anchor=tk.W).grid(row=3, column=0, sticky=tk.W, pady=4)
        self.entry_ws = tk.Entry(frame, width=10)
        self.entry_ws.insert(0, str(cfg.workstation_id))
        self.entry_ws.grid(row=3, column=1, columnspan=2, sticky=tk.W)

        btn_frame = tk.Frame(self)
        btn_frame.pack(pady=12)
        tk.Button(btn_frame, text="Сохранить", font=("", 11), command=self._save).pack(side=tk.LEFT, padx=8)
        tk.Button(btn_frame, text="Отмена", command=self.destroy).pack(side=tk.LEFT, padx=8)

    def _save(self):
        try:
            target = float(self.entry_target.get().replace(",", "."))
            tolerance = float(self.entry_tolerance.get().replace(",", "."))
            ws_id = int(self.entry_ws.get())
        except ValueError:
            messagebox.showerror("Ошибка", "Проверьте введённые значения")
            return

        from config import WorkstationConfig, _save as save_config
        cfg = WorkstationConfig(
            workstation_id=ws_id,
            mode=self.var_mode.get(),
            target_weight=target,
            tolerance=tolerance,
        )
        save_config(cfg)
        self.parent.ws_config = cfg
        messagebox.showinfo("Настройки", "Сохранено. Перезапустите программу для применения.")
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
