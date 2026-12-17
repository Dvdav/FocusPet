"""User-initiated settings, task editor and focus controls."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from .voice import VoiceCapture
from .characters import CharacterCatalog
from .animation import PetState
from .application import FocusPetService
from .domain import FocusMode, Point, Schedule, Settings, Target, Task
from .settings_input import parse_optional_date, parse_time

DAYS = ("Mon","Tue","Wed","Thu","Fri","Sat","Sun")


class SettingsWindow:
    def __init__(self, root: tk.Tk, service: FocusPetService,
                 pet_position: Callable[[], Point], changed: Callable[[], None],
                 show_pet: Callable[[], None], characters: CharacterCatalog):
        self.characters = characters
        self.root, self.service, self.pet_position, self.changed = root, service, pet_position, changed
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.title("FocusPet • Settings")
        self.window.geometry("780x660")
        self.window.minsize(670,600)
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self.show_pet = show_pet
        self.selected_id: str | None = None
        self.anchor: Point | None = None
        self.status = tk.StringVar(value="Choose a task to get started.")
        outer = ttk.Frame(self.window,padding=15)
        outer.pack(fill="both",expand=True)
        ttk.Label(outer,text="FocusPet",font=("Segoe UI",22,"bold")).pack(anchor="w")
        ttk.Label(outer,text="A little help with your next step.",font=("Segoe UI",10)).pack(anchor="w",pady=(0,12))
        self.tabs = ttk.Notebook(outer)
        self.tabs.pack(fill="both",expand=True)
        self.tasks_tab = ttk.Frame(self.tabs,padding=12)
        self.focus_tab = ttk.Frame(self.tabs,padding=12)
        self.preferences_tab = ttk.Frame(self.tabs,padding=12)
        self.tabs.add(self.tasks_tab,text="Tasks")
        self.tabs.add(self.focus_tab,text="Focus")
        self.tabs.add(self.preferences_tab,text="Preferences")
        self.ideas_tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(self.ideas_tab, text="Ideas")
        self._build_ideas()
        self.plan_tab = ttk.Frame(self.tabs, padding=12)
        self.tabs.add(self.plan_tab, text="Work plan")
        self._build_plan()
        self._build_tasks()
        self._build_focus()
        self._build_preferences()
        footer = ttk.Frame(outer)
        footer.pack(fill="x",pady=(10,0))
        ttk.Label(footer,textvariable=self.status,wraplength=485).pack(side="left",fill="x",expand=True)
        ttk.Button(footer,text="Show pet",command=self.show_pet).pack(side="right")
        self._refresh_task_list()
        self._load_preferences()
        for key in ("F6", "F8"):
            self.window.bind(f"<{key}>", self._quick_shortcut)

    def _quick_shortcut(self, event):
        if event.keysym == self.service.state.settings.quick_shortcut:
            self.quick_reminder()
            return "break"


    def quick_reminder(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Quick reminder")
        phrase = tk.StringVar()
        lead = tk.StringVar(value="0")
        volume = tk.StringVar(value="0")
        override = tk.BooleanVar()
        for label, variable in (("Task and time (Meeting in 10 minutes)", phrase),
                                ("Remind minutes before (optional)", lead),
                                ("Cue volume (0 = silent, up to 100)", volume)):
            ttk.Label(dialog, text=label).pack(anchor="w", padx=10)
            entry = ttk.Entry(dialog, textvariable=variable, width=48)
            entry.pack(fill="x", padx=10, pady=4)
            if variable is phrase:
                entry.focus_set()
        presets = ttk.Frame(dialog)
        presets.pack(anchor="w", padx=10)
        for minutes in (10, 30, 60):
            ttk.Button(presets, text=f"In {minutes} min", command=lambda m=minutes:
                       phrase.set(f"{phrase.get().strip()} in {m} minutes")).pack(side="left")
        ttk.Checkbutton(dialog, text="Allow during quiet, focus and outside work hours",
                        variable=override).pack(anchor="w", padx=10)
        status = tk.StringVar(value="Otherwise the reminder waits until reminders are allowed.")
        ttk.Label(dialog, textvariable=status, wraplength=360).pack(anchor="w", padx=10)
        capture = VoiceCapture()
        poll_timer = None
        original = ""
        def stop_capture():
            nonlocal poll_timer
            if poll_timer is not None:
                dialog.after_cancel(poll_timer)
                poll_timer = None
            capture.cancel()

        def poll_voice():
            nonlocal poll_timer
            poll_timer = None
            try:
                text = capture.poll()
                if text is None:
                    poll_timer = dialog.after(150, poll_voice)
                    return
                if phrase.get() == original:
                    phrase.set((original + " " + text).strip())
                    status.set("Review and edit the text before previewing.")
                else:
                    status.set("Your typed edits were kept. Dictate again to append.")
            except (ValueError, OSError) as exc:
                status.set(str(exc) if isinstance(exc, ValueError) else "Cannot access local dictation.")
            voice_button.configure(text="Dictate")

        def toggle_voice():
            nonlocal original
            if capture.process is not None:
                stop_capture()
                voice_button.configure(text="Dictate")
                status.set("Dictation cancelled.")
                return
            try:
                capture.start()
            except (ValueError, OSError) as exc:
                status.set(str(exc) if isinstance(exc, ValueError) else "Cannot start local dictation.")
                return
            original = phrase.get()
            status.set("Listening for one phrase…")
            voice_button.configure(text="Cancel dictation")
            poll_voice()

        if os.name == "nt":
            voice_button = ttk.Button(dialog, text="Dictate", command=toggle_voice)
            voice_button.pack(anchor="w", padx=10)
        dialog.bind("<Destroy>", lambda event: stop_capture() if event.widget is dialog else None)

        def preview():
            if capture.process is not None:
                status.set("Finish or cancel dictation before previewing.")
                return
            try:
                draft = self.service.preview_quick(phrase.get(), int(lead.get() or "0"))
                day, at = self.service.quick_local_time(draft)
                if messagebox.askyesno("Save reminder?", f"{draft.title}\n{day} {at:%H:%M:%S}",
                                       parent=dialog):
                    self.service.save_quick(draft, override.get(), int(volume.get()))
                    self._refresh_task_list()
                    dialog.destroy()
            except ValueError as exc:
                status.set(str(exc))
            except OSError:
                status.set("Cannot save the local reminder.")
        ttk.Button(dialog, text="Preview", command=preview).pack(side="left", padx=10, pady=8)
        ttk.Button(dialog, text="Cancel", command=dialog.destroy).pack(side="left")

    def _build_plan(self) -> None:
        panel = self.plan_tab
        self.plan_action = tk.StringVar()
        ttk.Label(panel, text="Current action").pack(anchor="w")
        ttk.Label(panel, textvariable=self.plan_action, wraplength=560,
                  font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=6)
        row = ttk.Frame(panel)
        row.pack(anchor="w")
        ttk.Button(row, text="Finish current action", command=lambda: self._change_plan(
            self.service.advance_plan)).pack(side="left")
        minutes = tk.StringVar(value=str(self.service.state.settings.focus_minutes))
        ttk.Entry(row, textvariable=minutes, width=5).pack(side="left", padx=5)
        ttk.Button(row, text="Start focus (minutes)", command=lambda: self._run(
            lambda: self.service.begin_focus(FocusMode.WORK, int(minutes.get())))).pack(side="left")
        ttk.Label(panel, text="Edit remaining actions, one per line").pack(anchor="w", pady=(16, 2))
        self.plan_editor = tk.Text(panel, height=8, wrap="word")
        self.plan_editor.pack(fill="x")
        row = ttk.Frame(panel)
        row.pack(anchor="w", pady=6)
        ttk.Button(row, text="Save plan", command=lambda: self._change_plan(
            lambda: self.service.replace_plan(tuple(self.plan_editor.get("1.0", "end-1c").splitlines())))).pack(side="left")
        ttk.Button(row, text="Clear plan", command=lambda: self._change_plan(
            lambda: self.service.replace_plan(()))).pack(side="left")
        self._load_plan()

    def _load_plan(self) -> None:
        actions = self.service.state.plan
        self.plan_action.set(actions[0] if actions else "No current action")
        self.plan_editor.delete("1.0", "end")
        self.plan_editor.insert("1.0", "\n".join(actions))

    def _change_plan(self, action: Callable[[], None]) -> None:
        if self._run(action):
            self._load_plan()

    def _build_ideas(self) -> None:
        panel = self.ideas_tab
        ttk.Label(panel, text="Idea (up to 240 characters)").pack(anchor="w")
        self.idea_entry = ttk.Entry(panel)
        self.idea_entry.pack(fill="x")
        self.idea_entry.bind("<Return>", lambda event: self._capture_idea())
        ttk.Button(panel, text="Save idea", command=self._capture_idea).pack(anchor="w", pady=6)
        self.idea_list = tk.Listbox(panel, exportselection=False)
        self.idea_list.pack(fill="both", expand=True)
        for text in self.service.state.thoughts:
            self.idea_list.insert("end", text)
        scroll = ttk.Scrollbar(panel, orient="horizontal", command=self.idea_list.xview)
        scroll.pack(fill="x")
        self.idea_list.configure(xscrollcommand=scroll.set)
        ttk.Button(panel, text="Remove selected idea", command=self._remove_idea).pack(anchor="w", pady=6)

    def show_ideas(self) -> None:
        self.tabs.select(self.ideas_tab)
        self.show()
        self.idea_entry.focus_set()

    def _capture_idea(self) -> None:
        try:
            self.service.capture_thought(self.idea_entry.get())
        except (ValueError, OSError) as exc:
            self.status.set(str(exc) if isinstance(exc, ValueError) else "Cannot save the idea locally.")
            return
        self.idea_list.insert("end", self.service.state.thoughts[-1])
        self.idea_list.see("end")
        self.idea_entry.delete(0, "end")
        self.status.set("Idea saved.")

    def _remove_idea(self) -> None:
        selection = self.idea_list.curselection()
        if not selection:
            self.status.set("Select an idea to remove.")
            return
        if messagebox.askyesno("Remove idea", "Remove the selected idea?", parent=self.window):
            try:
                self.service.remove_thought(selection[0])
            except OSError:
                self.status.set("Cannot remove the idea from local storage.")
                return
            self.idea_list.delete(selection[0])
            self.status.set("Idea removed.")

    def _build_tasks(self) -> None:
        panel = self.tasks_tab
        list_frame = ttk.Frame(panel)
        list_frame.pack(fill="x")
        self.tree = ttk.Treeview(list_frame,columns=("name","at","enabled"),show="headings",height=5,selectmode="browse")
        for key,label,width in (("name","Task",340),("at","Time",85),("enabled","On",65)):
            self.tree.heading(key,text=label)
            self.tree.column(key,width=width,stretch=key=="name")
        scroll = ttk.Scrollbar(list_frame,orient="vertical",command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left",fill="both",expand=True)
        scroll.pack(side="right",fill="y")
        self.tree.bind("<<TreeviewSelect>>",self._select)
        self.title = tk.StringVar()
        self.step = tk.StringVar()
        self.schedule = tk.StringVar(value="09:00")
        self.target = tk.StringVar()
        self.interval = tk.StringVar()
        self.until = tk.StringVar()
        self.once = tk.StringVar()
        self.enabled = tk.BooleanVar(value=True)
        self.days = [tk.BooleanVar(value=i<5) for i in range(7)]
        self.anchor_text = tk.StringVar(value="No saved position")
        form = ttk.Frame(panel)
        form.pack(fill="both",expand=True,pady=(12,0))
        form.columnconfigure(1,weight=1)
        for row,label,var in ((0,"Task name",self.title),(1,"First small step",self.step),
                              (2,"Time (HH:MM)",self.schedule),(5,"One-off date (YYYY-MM-DD)",self.once),(6,"Taskbar app name",self.target)):
            ttk.Label(form,text=label).grid(row=row,column=0,sticky="w",padx=(0,10),pady=4)
            ttk.Entry(form,textvariable=var).grid(row=row,column=1,sticky="ew",pady=4)
        ttk.Label(form,text="Repeat on").grid(row=3,column=0,sticky="w")
        day_row = ttk.Frame(form)
        day_row.grid(row=3,column=1,sticky="w")
        for name,var in zip(DAYS,self.days):
            ttk.Checkbutton(day_row,text=name,variable=var).pack(side="left",padx=2)
        ttk.Label(form,text="Repeat interval (optional)").grid(row=4,column=0,sticky="w")
        repeat_row = ttk.Frame(form)
        repeat_row.grid(row=4,column=1,sticky="w")
        ttk.Entry(repeat_row,textvariable=self.interval,width=7).pack(side="left")
        ttk.Label(repeat_row,text="minutes, until").pack(side="left",padx=5)
        ttk.Entry(repeat_row,textvariable=self.until,width=8).pack(side="left")
        ttk.Label(repeat_row,text="(HH:MM)").pack(side="left",padx=4)
        ttk.Label(form,text="Manual fallback").grid(row=7,column=0,sticky="w")
        anchor_row = ttk.Frame(form)
        anchor_row.grid(row=7,column=1,sticky="ew",pady=4)
        ttk.Label(anchor_row,textvariable=self.anchor_text).pack(side="left")
        ttk.Button(anchor_row,text="Use pet position",command=self._capture).pack(side="left",padx=5)
        ttk.Button(anchor_row,text="Clear",command=self._clear_anchor).pack(side="left")
        ttk.Checkbutton(form,text="Enable this reminder",variable=self.enabled).grid(row=8,column=1,sticky="w",pady=6)
        actions = ttk.Frame(panel)
        actions.pack(fill="x",pady=(8,0))
        ttk.Button(actions,text="New",command=self._new).pack(side="left")
        ttk.Button(actions,text="Save task",command=self._save).pack(side="left",padx=5)
        ttk.Button(actions,text="Delete",command=self._delete).pack(side="left")
        ttk.Button(actions,text="Test selected task",command=self._demo).pack(side="right")

    def _refresh_task_list(self, select: str | None = None) -> None:
        self.tree.delete(*self.tree.get_children())
        for task in self.service.state.tasks:
            self.tree.insert("","end",iid=task.id,
                             values=(task.title,task.schedule.at.strftime("%H:%M"),"Yes" if task.enabled else "No"))
        if select and self.tree.exists(select):
            self.tree.selection_set(select)
            self.tree.see(select)
        elif self.service.state.tasks:
            self.tree.selection_set(self.service.state.tasks[0].id)
        else:
            self._new()

    def _select(self,_event=None) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        task = next((t for t in self.service.state.tasks if t.id==selected[0]),None)
        if not task:
            return
        self.selected_id = task.id
        self.title.set(task.title)
        self.step.set(task.first_step)
        self.schedule.set(task.schedule.at.strftime("%H:%M"))
        self.target.set(task.target.application)
        self.interval.set(str(task.schedule.interval_minutes) if task.schedule.interval_minutes else "")
        self.until.set(task.schedule.until.strftime("%H:%M") if task.schedule.until else "")
        self.once.set(task.schedule.once_on.isoformat() if task.schedule.once_on else "")
        self.enabled.set(task.enabled)
        for i,var in enumerate(self.days):
            var.set(i in task.schedule.weekdays)
        self.anchor = task.target.anchor
        self._anchor_label()

    def _new(self) -> None:
        self.selected_id = None
        self.tree.selection_remove(*self.tree.selection())
        self.title.set("")
        self.step.set("")
        self.schedule.set("09:00")
        self.target.set("")
        self.interval.set("")
        self.until.set("")
        self.once.set("")
        self.enabled.set(True)
        for i,var in enumerate(self.days):
            var.set(i<5)
        self._clear_anchor()
        self.status.set("Enter one clear, achievable next step.")

    def _anchor_label(self) -> None:
        self.anchor_text.set(f"{self.anchor.x}, {self.anchor.y}" if self.anchor else "No saved position")

    def _capture(self) -> None:
        self.anchor = self.pet_position()
        self._anchor_label()
        self.status.set("Position captured. Save the task to keep it.")

    def _clear_anchor(self) -> None:
        self.anchor = None
        self._anchor_label()

    def _run(self, action: Callable[[], None], message: str = "") -> bool:
        try:
            action()
            if message:
                self.status.set(message)
            self.changed()
            return True
        except (ValueError,OSError) as exc:
            self.status.set(str(exc) if isinstance(exc,ValueError) else "Cannot save local settings. Check the data folder.")
            return False

    def _save(self) -> None:
        try:
            kwargs = dict(title=self.title.get().strip(),first_step=self.step.get().strip(),
                          schedule=Schedule(parse_time(self.schedule.get()),frozenset(
                              i for i,v in enumerate(self.days) if v.get()),
                              int(self.interval.get()) if self.interval.get().strip() else None,
                              parse_time(self.until.get()) if self.until.get().strip() else None,
                              parse_optional_date(self.once.get())),
                          target=Target(self.target.get().strip(),self.anchor),enabled=self.enabled.get())
            task = Task(**kwargs,id=self.selected_id) if self.selected_id else Task(**kwargs)
        except ValueError as exc:
            self.status.set(str(exc))
            return
        if self._run(lambda:self.service.save_task(task),"Task saved."):
            self.selected_id=task.id
            self._refresh_task_list(task.id)

    def _delete(self) -> None:
        if self.selected_id and messagebox.askyesno("Remove task","Remove this task and its local reminder state?",parent=self.window):
            if self._run(lambda:self.service.remove_task(self.selected_id),"Task removed."):
                self.selected_id=None
                self._refresh_task_list()

    def _demo(self) -> None:
        if self.selected_id:
            if self._run(lambda:self.service.demo(self.selected_id),"Test reminder requested."):
                self.show_pet()
        else:
            self.status.set("Save and select a task before testing.")

    def _build_focus(self) -> None:
        panel=self.focus_tab
        ttk.Label(panel,text="One thing at a time",font=("Segoe UI",15,"bold")).pack(anchor="w")
        ttk.Label(panel,text="Choose a work period or a movement break. You control the timer.",wraplength=600).pack(anchor="w",pady=(4,12))
        self.focus_status=tk.StringVar(value="No focus session")
        ttk.Label(panel,textvariable=self.focus_status,font=("Segoe UI",24,"bold")).pack(anchor="w",pady=10)
        self.focus_duration=tk.StringVar(value=str(self.service.state.settings.focus_minutes))
        row=ttk.Frame(panel)
        row.pack(fill="x",pady=6)
        ttk.Label(row,text="Minutes").pack(side="left")
        ttk.Entry(row,textvariable=self.focus_duration,width=6).pack(side="left",padx=8)
        ttk.Button(row,text="Start focus",command=lambda:self._begin_focus(FocusMode.WORK)).pack(side="left",padx=4)
        ttk.Button(row,text="Start break",command=lambda:self._begin_focus(FocusMode.BREAK)).pack(side="left")
        row2=ttk.Frame(panel)
        row2.pack(fill="x",pady=5)
        ttk.Button(row2,text="Pause / resume",command=lambda:self._run(self.service.pause_or_resume_focus)).pack(side="left")
        ttk.Button(row2,text="End session",command=lambda:self._run(self.service.stop_focus,"Session ended.")).pack(side="left",padx=6)
        ttk.Label(panel, text="Interruption checkpoint · current action").pack(anchor="w", pady=(12, 4))
        self.current_action = tk.StringVar(value=self.service.state.current_action)
        ttk.Entry(panel, textvariable=self.current_action).pack(fill="x")
        ttk.Label(panel,text="Next action or context (optional)").pack(anchor="w",pady=(18,4))
        self.note=tk.StringVar(value=self.service.state.return_note)
        ttk.Entry(panel,textvariable=self.note).pack(fill="x")
        checkpoint = ttk.Frame(panel)
        checkpoint.pack(anchor="w", pady=6)
        for label, pause in (("Save checkpoint", False), ("Save and pause work", True)):
            ttk.Button(checkpoint, text=label, command=lambda pause=pause: self._run(
                lambda: self.service.save_checkpoint(self.current_action.get(), self.note.get(), pause),
                "Checkpoint saved locally.")).pack(side="left", padx=2)
        ttk.Button(checkpoint, text="Erase checkpoint", command=self._erase_checkpoint).pack(side="left")

    def _erase_checkpoint(self) -> None:
        if self._run(lambda: self.service.save_checkpoint("", ""), "Checkpoint erased."):
            self.current_action.set("")
            self.note.set("")

    def _begin_focus(self,mode: FocusMode) -> None:
        def begin():
            duration=int(self.focus_duration.get()) if mode is FocusMode.WORK else self.service.state.settings.break_minutes
            self.service.begin_focus(mode,duration,self.note.get())
        self._run(begin,"Session started.")

    def _build_preferences(self) -> None:
        panel=self.preferences_tab
        self.start_var=tk.StringVar()
        self.end_var=tk.StringVar()
        self.snooze_var=tk.StringVar()
        self.focus_var=tk.StringVar()
        self.break_var=tk.StringVar()
        self.grace_var=tk.StringVar()
        self.motion_var=tk.BooleanVar()
        self.roam_var=tk.BooleanVar()
        self.locate_var=tk.BooleanVar()
        self.feedback_var=tk.BooleanVar()
        panel.columnconfigure(1,weight=1)
        preview_panel = ttk.Frame(panel)
        preview_panel.grid(row=0, column=2, rowspan=11, sticky="ne")
        ttk.Label(preview_panel, text="Character").pack()
        self.character = tk.StringVar()
        picker = ttk.Combobox(preview_panel, textvariable=self.character, values=self.characters.names,
                              state="readonly", width=12)
        picker.pack()
        self.shortcut = tk.StringVar()
        ttk.Label(preview_panel, text="Quick reminder shortcut in Settings").pack()
        ttk.Combobox(preview_panel, textvariable=self.shortcut, values=("Off", "F6", "F8"),
                     state="readonly", width=12).pack()
        self.speed_var = tk.StringVar()
        self.fps_var = tk.StringVar()
        for label, variable, low, high in (("Speed (pixels/sec)", self.speed_var, 150, 900),
                                           ("Frames/sec", self.fps_var, 10, 40)):
            ttk.Label(preview_panel, text=label).pack()
            ttk.Spinbox(preview_panel, textvariable=variable, from_=low, to=high, width=8).pack()
        self.preview = tk.Canvas(preview_panel, width=112, height=102, highlightthickness=0)
        self.preview.pack()
        picker.bind("<<ComboboxSelected>>", lambda event: self._preview_character())
        data=[("Work starts",self.start_var),("Work ends",self.end_var),
              ("Snooze (minutes)",self.snooze_var),("Default focus (minutes)",self.focus_var),
              ("Default break (minutes)",self.break_var),("Late reminder limit (minutes)",self.grace_var)]
        for idx,(label,var) in enumerate(data):
            ttk.Label(panel,text=label).grid(row=idx,column=0,sticky="w",pady=4,padx=(0,10))
            ttk.Entry(panel,textvariable=var,width=16).grid(row=idx,column=1,sticky="w")
        for idx,(label,var) in enumerate((("Animate pet movement",self.motion_var),
                ("Occasional idle walks",self.roam_var),
                ("Try taskbar application detection (optional Windows UI Automation)",self.locate_var),
                ("Enable optional local usefulness feedback",self.feedback_var)),start=len(data)):
            ttk.Checkbutton(panel,text=label,variable=var).grid(row=idx,column=0,columnspan=2,sticky="w",pady=4)
        self.large_pet = tk.BooleanVar()
        self.high_contrast = tk.BooleanVar()
        self.stationary = tk.BooleanVar()
        appearance = ttk.Frame(panel)
        appearance.grid(row=10, column=0, columnspan=2, sticky="w")
        for label, variable in (("Larger pet", self.large_pet),
                                ("High-contrast cards", self.high_contrast),
                                ("Keep pet in place for reminders", self.stationary)):
            ttk.Checkbutton(appearance, text=label, variable=variable).pack(side="left")
        self.hide_focus_character = tk.BooleanVar()
        self.completion_star = tk.BooleanVar()
        companion = ttk.Frame(panel)
        companion.grid(row=11, column=0, columnspan=2, sticky="w")
        for label, variable in (("Hide character during work", self.hide_focus_character),
                                ("Show a star after Done", self.completion_star)):
            ttk.Checkbutton(companion, text=label, variable=variable).pack(side="left")
        self.work_self_checks = tk.BooleanVar()
        ttk.Checkbutton(preview_panel, text="10-minute work check-ins",
                        variable=self.work_self_checks).pack()
        controls=ttk.Frame(panel)
        controls.grid(row=12,column=0,columnspan=2,sticky="ew",pady=6)
        ttk.Button(controls,text="Save preferences",command=self._save_preferences).pack(side="left")
        ttk.Button(controls,text="Quiet 30 min",command=lambda:self._run(lambda:self.service.quiet(30),"Quiet mode enabled.")).pack(side="left",padx=5)
        ttk.Button(controls,text="Resume reminders",command=lambda:self._run(lambda:self.service.quiet(None),"Quiet mode ended.")).pack(side="left")
        self.feedback_status=tk.StringVar(value="Feedback is off")
        ttk.Label(panel,textvariable=self.feedback_status).grid(row=13,column=0,columnspan=2,sticky="w",pady=(10,4))
        rating=ttk.Frame(panel)
        rating.grid(row=14,column=0,columnspan=2,sticky="w")
        ttk.Button(rating,text="Helpful",command=lambda:self._run(lambda:self.service.record_feedback(True),"Feedback saved.")).pack(side="left")
        ttk.Button(rating,text="Distracting",command=lambda:self._run(lambda:self.service.record_feedback(False),"Feedback saved.")).pack(side="left",padx=5)
        ttk.Button(rating,text="Start comparison",command=lambda:self._run(self.service.start_feedback_trial,
                   "Baseline saved. Trial counts start now.")).pack(side="left",padx=5)
        ttk.Button(rating,text="Clear feedback",command=lambda:self._run(self.service.clear_feedback,"Feedback cleared.")).pack(side="left")
        ttk.Label(panel,text="All settings remain on this computer. Feedback is optional and is not a clinical measure.",wraplength=590).grid(row=15,column=0,columnspan=2,sticky="w",pady=8)

    def _preview_character(self) -> None:
        self.preview_renderer = self.characters.create(self.character.get(), self.preview)
        self.preview_renderer.draw(PetState.IDLE)

    def _load_preferences(self) -> None:
        settings=self.service.state.settings
        self.start_var.set(settings.work_start.strftime("%H:%M"))
        self.end_var.set(settings.work_end.strftime("%H:%M"))
        for var,number in ((self.snooze_var,settings.snooze_minutes),(self.focus_var,settings.focus_minutes),
                           (self.break_var,settings.break_minutes),(self.grace_var,settings.grace_minutes)):
            var.set(str(number))
        self.speed_var.set(str(settings.movement_speed))
        self.fps_var.set(str(settings.frame_rate))
        self.shortcut.set(settings.quick_shortcut)
        self.character.set(self.characters.resolve(settings.character))
        self._preview_character()
        self.work_self_checks.set(settings.work_self_checks)
        self.hide_focus_character.set(settings.hide_focus_character)
        self.completion_star.set(settings.completion_star)
        self.large_pet.set(settings.large_pet)
        self.high_contrast.set(settings.high_contrast)
        self.stationary.set(settings.stationary_reminders)
        self.motion_var.set(settings.motion)
        self.roam_var.set(settings.idle_roam)
        self.locate_var.set(settings.auto_locate)
        self.feedback_var.set(settings.feedback_enabled)

    def _save_preferences(self) -> None:
        def save():
            settings=Settings(work_start=parse_time(self.start_var.get()),work_end=parse_time(self.end_var.get()),
                              snooze_minutes=int(self.snooze_var.get()),focus_minutes=int(self.focus_var.get()),
                              break_minutes=int(self.break_var.get()),grace_minutes=int(self.grace_var.get()),
                              motion=self.motion_var.get(),idle_roam=self.roam_var.get(),auto_locate=self.locate_var.get(),
                              hide_focus_character=self.hide_focus_character.get(),completion_star=self.completion_star.get(),
                              movement_speed=int(self.speed_var.get()),frame_rate=int(self.fps_var.get()),
                              quick_shortcut=self.shortcut.get(),work_self_checks=self.work_self_checks.get(),character=self.character.get(),large_pet=self.large_pet.get(),high_contrast=self.high_contrast.get(),
                              stationary_reminders=self.stationary.get(),feedback_enabled=self.feedback_var.get())
            self.service.configure(settings)
            self.focus_duration.set(str(settings.focus_minutes))
        self._run(save,"Preferences saved.")

    def update_status(self) -> None:
        session=self.service.state.focus
        if session:
            seconds=session.remaining(self.service.now)
            prefix="Paused" if session.end_at is None else session.mode.value.title()
            self.focus_status.set(f"{prefix} · {seconds//60:02}:{seconds%60:02}")
        else:
            self.focus_status.set("No focus session")
        state=self.service.state
        if state.settings.feedback_enabled:
            def summary(counts):
                return (f"{counts.done} done · {counts.later} later · {counts.skipped} skipped · "
                        f"{counts.helpful} helpful · {counts.distracting} distracting")
            lines = [summary(state.feedback)]
            if state.feedback_baseline is not None:
                lines = ["Baseline: " + summary(state.feedback_baseline), "Trial: " + lines[0]]
            self.feedback_status.set("\n".join(lines))
        else:
            self.feedback_status.set("Feedback is off")

    def show(self, tab: int | None=None) -> None:
        if tab is not None:
            self.tabs.select(tab)
        self.update_status()
        self.window.deiconify()
        self.window.lift()
        self.window.focus_set()

    def hide(self) -> None:
        self.window.withdraw()
        self.show_pet()
