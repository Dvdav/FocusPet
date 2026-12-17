"""Tk orchestration; application rules remain in the application layer."""
from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import simpledialog
from typing import Callable

from .sound import play_cue
from .self_check import WorkSelfCheck
from .characters import CharacterCatalog
from .animation import PetState, companion_state
from .application import FocusPetService, Reminder
from .desktop import DesktopPlacement, WindowPositioner
from .domain import FocusMode, Point, Rect, Status
from .pet_view import PetWindow, ReminderWindow
from .ports import DesktopLocator
from .settings_view import SettingsWindow


class LookupWorker:
    """A single daemon worker with a bounded UI wait and stale-result rejection."""
    def __init__(self, locator: DesktopLocator):
        self.locator=locator
        self.results: queue.SimpleQueue[tuple[int,Rect|None]]=queue.SimpleQueue()
        self.thread: threading.Thread|None=None

    def start(self, token: int, name: str) -> bool:
        if self.thread is not None and self.thread.is_alive():
            return False
        def search():
            try:
                result=self.locator.locate(name)
            except Exception:
                result=None
            self.results.put((token,result))
        self.thread=threading.Thread(target=search,daemon=True,name="taskbar-location")
        self.thread.start()
        return True

    def poll(self):
        try:
            return self.results.get_nowait()
        except queue.Empty:
            return None


class DesktopController:
    TICK_MS=1000
    LOOKUP_LIMIT=2.0

    def __init__(self,root:tk.Tk,service:FocusPetService,desktop:DesktopLocator,characters:CharacterCatalog):
        self.root,self.service,self.desktop=root,service,desktop
        self.worker=LookupWorker(desktop)
        self.bubble:ReminderWindow|None=None
        self.pet=PetWindow(root,desktop,self._menu,lambda:self.settings.show(),
                           self._position_changed, characters)
        self.bubble=ReminderWindow(root,desktop,self.pet)
        self.settings=SettingsWindow(root,service,lambda:self.pet.point,self.refresh,self.show_pet,characters)
        self.current:Reminder|None=None
        self._shown:tuple|None=None
        self._pending:tuple[int,Reminder,float]|None=None
        self._token=0
        self.self_check = WorkSelfCheck()
        self._check_shown = False
        self._completion_until = 0.0
        self._hidden=False
        self._notice=False
        self._last_roam=time.monotonic()
        self._roam_direction=-1
        self._tick_timer=None
        self._lookup_timer=None
        self._closing=False
        self._error_reported=False
        self.refresh()
        self._schedule_tick()
        # First-run guidance is available on double-click without opening a window
        # across the user's ongoing work.

    def _position_changed(self):
        if self.bubble:
            self.bubble.reposition()

    def _menu(self,event):
        menu=tk.Menu(self.root,tearoff=False)
        menu.add_command(label="Settings / tasks",command=lambda:self.settings.show(0))
        menu.add_command(label="Focus / break",command=lambda:self.settings.show(1))
        menu.add_command(label="Quick reminder", command=self.settings.quick_reminder)
        menu.add_command(label="Capture an idea", command=self.settings.show_ideas)
        menu.add_command(label="Quiet for 30 minutes",command=lambda:self._do(lambda:self.service.quiet(30)))
        menu.add_command(label="Resume reminders",command=lambda:self._do(lambda:self.service.quiet(None)))
        menu.add_separator()
        menu.add_command(label="Hide pet (open settings)",command=self.hide_pet)
        menu.add_command(label="Exit FocusPet",command=self.close)
        try:
            menu.tk_popup(event.x_root,event.y_root)
        finally:
            menu.grab_release()

    def hide_pet(self):
        self._hidden=True
        self.pet.cancel_motion()
        self.pet.window.withdraw()
        self.bubble.hide()
        self.settings.show()

    def show_pet(self):
        if self._hidden:
            self._hidden=False
            self.pet.window.deiconify()
            WindowPositioner.no_activate(self.pet.window)
            self._shown=None
            self.refresh()

    def _schedule_tick(self):
        if not self._closing:
            self._tick_timer=self.root.after(self.TICK_MS,self._tick)

    def _tick(self):
        self._tick_timer=None
        self.refresh()
        self._schedule_tick()

    def refresh(self):
        if self._closing:
            return
        try:
            result=self.service.tick()
            self._error_reported=False
            self.settings.update_status()
            show_check = self.self_check.update(
                self.service.now, self.service.state.focus,
                self.service.state.settings.work_self_checks and not self._hidden
                and not self.service.state.quiet_until and not result.reminder)
            if self._check_shown and not show_check:
                self._check_shown = False
                self.bubble.hide()
            if self._hidden:
                return
            preferences = self.service.state.settings
            self.pet.set_character(preferences.character)
            self.pet.set_timing(preferences.movement_speed, preferences.frame_rate)
            self.pet.set_large(preferences.large_pet)
            self.bubble.set_contrast(preferences.high_contrast)
            if result.reminder and preferences.stationary_reminders:
                self.pet.cancel_motion()
            elif not preferences.motion:
                if result.reminder and self._shown and self._shown[0] == result.reminder.occurrence.id:
                    self.pet.finish_motion()
                else:
                    self.pet.cancel_motion()
            if preferences.stationary_reminders:
                self._pending = None
            self.pet.ensure_visible()
            self.current=result.reminder
            if result.reminder:
                self._notice=False
                self._last_roam=time.monotonic()
                reminder=result.reminder
                key=(reminder.occurrence.id,reminder.occurrence.status,reminder.task,self.service.state.settings.snooze_minutes)
                if self._shown!=key:
                    new_occurrence=self._shown is None or self._shown[0]!=reminder.occurrence.id
                    self._shown=key
                    self.pet.set_state(PetState.REMINDING)
                    self._show_reminder(reminder)
                    if (new_occurrence and reminder.occurrence.status is Status.PRESENTED
                            and not self.service.state.quiet_until):
                        play_cue(reminder.occurrence.cue_volume)
                    if new_occurrence and not preferences.stationary_reminders:
                        self._begin_placement(reminder)
            else:
                self._pending=None
                self._shown=None
                mode=self.service.state.focus
                completion = preferences.completion_star and time.monotonic() < self._completion_until
                state = companion_state(mode.mode if mode else None, bool(self.service.state.quiet_until),
                                        not preferences.hide_focus_character, completion)
                if mode or state is PetState.COMPLETED:
                    self.pet.cancel_motion()
                self.pet.set_state(state)
                if result.completed_focus:
                    self._show_finish(result.completed_focus.mode)
                elif show_check:
                    if not self._check_shown:
                        self._check_shown = True
                        self.bubble.show("Focus check-in", "Continue with your current action?",
                                         [("Dismiss", self._dismiss_check)])
                elif mode:
                    self._notice=False
                    self.bubble.hide()
                elif not self._notice:
                    self.bubble.hide()
                    if state is PetState.IDLE:
                        self._maybe_roam()
        except (ValueError,OSError):
            if not self._error_reported:
                self._error_reported=True
                self.bubble.hide()
                self.settings.status.set("Local state could not be updated. Check the data folder; your file has not been replaced by defaults.")
                self.pet.set_state(PetState.RESTING)

    def _dismiss_check(self):
        self.self_check.dismiss(self.service.now)
        self._check_shown = False
        self.bubble.hide()

    def _maybe_roam(self):
        state=self.service.state
        if not (state.settings.idle_roam and state.settings.motion) or state.focus or state.quiet_until:
            self._last_roam=time.monotonic()
            return
        if self.settings.window.winfo_viewable() or time.monotonic()-self._last_roam<90:
            return
        self._last_roam=time.monotonic()
        point=self.pet.point
        area=DesktopPlacement(self.desktop.work_areas()).area_for(point)
        candidate=area.clamp(Point(point.x+self._roam_direction*140,point.y),self.pet.width,self.pet.height)
        if candidate==point:
            self._roam_direction*=-1
            candidate=area.clamp(Point(point.x+self._roam_direction*140,point.y),self.pet.width,self.pet.height)
        self.pet.move_to(candidate,True)
        self._roam_direction*=-1

    def _do(self,action:Callable[[],None]):
        try:
            action()
            self.refresh()
        except (ValueError,OSError) as error:
            self.settings.status.set(str(error) if isinstance(error,ValueError) else "Local state could not be saved.")
            self.settings.show()

    def _complete_task(self, identifier):
        self.service.finish(identifier, True)
        if self.service.state.settings.completion_star:
            self._completion_until = time.monotonic() + 2

    def _choose_snooze(self, identifier: str) -> None:
        minutes = simpledialog.askinteger("Defer this reminder", "Minutes (1–120)",
                                          parent=self.bubble.window, minvalue=1, maxvalue=120,
                                          initialvalue=self.service.state.settings.snooze_minutes)
        if minutes is not None:
            self._do(lambda: self.service.snooze(identifier, minutes))

    def _show_reminder(self,reminder:Reminder):
        occurrence=reminder.occurrence
        identifier=occurrence.id
        task=reminder.task
        started=occurrence.status is Status.STARTED
        actions=[]
        if not started:
            actions.append(("Start",lambda:self._do(lambda:self.service.start(identifier))))
        actions.extend([("Done",lambda:self._do(lambda:self._complete_task(identifier))),
                        (f"Later · {self.service.state.settings.snooze_minutes} min",
                         lambda:self._do(lambda:self.service.snooze(identifier))),
                        ("Skip",lambda:self._do(lambda:self.service.finish(identifier,False))),
                        ("Choose delay…",lambda:self._choose_snooze(identifier)),
                        ("Dismiss",lambda:self._do(lambda:self.service.dismiss(identifier)))])
        prompt=("You're working on this. " if started else "")+task.first_step
        self.bubble.show(task.title,prompt,actions)

    def _begin_placement(self,reminder:Reminder):
        self._token+=1
        self._pending=None
        target=reminder.task.target
        if (self.service.state.settings.auto_locate and target.application
                and self.worker.start(self._token,target.application)):
            self._pending=(self._token,reminder,time.monotonic()+self.LOOKUP_LIMIT)
            self._poll_lookup()
        else:
            self._place_reminder(reminder,None)

    def _poll_lookup(self):
        if self._lookup_timer is not None:
            self.root.after_cancel(self._lookup_timer)
            self._lookup_timer=None
        if not self._pending or self._closing:
            return
        token,reminder,deadline=self._pending
        found=self.worker.poll()
        while found is not None and found[0]!=token:
            found=self.worker.poll()
        if found is not None or time.monotonic()>=deadline:
            self._pending=None
            if self.current and self.current.occurrence.id==reminder.occurrence.id and not self._hidden:
                self._place_reminder(reminder,found[1] if found else None)
        else:
            self._lookup_timer=self.root.after(70,self._poll_lookup)

    def _place_reminder(self,reminder:Reminder,icon:Rect|None):
        placement=DesktopPlacement(self.desktop.work_areas())
        target=(placement.for_icon(icon,self.pet.width,self.pet.height) if icon else
                reminder.task.target.anchor or self.pet.point)
        self.pet.move_to(target,self.service.state.settings.motion)

    def _show_finish(self,mode:FocusMode):
        self._notice=True
        def dismiss():
            self._notice=False
            self.bubble.hide()
        def begin_break():
            dismiss()
            self._do(lambda:self.service.begin_focus(FocusMode.BREAK))
        if mode is FocusMode.WORK:
            self.bubble.show("Focus session ended","If it suits you, take a short movement break.",
                             [("Start break",begin_break),("Close",dismiss)])
        else:
            checkpoint = self.service.state.return_note or self.service.state.current_action
            self.bubble.show("Break ended", checkpoint or "Take a moment to choose your next small step.",
                             [("Close",dismiss)])

    def close(self):
        self._closing=True
        self.pet.cancel_motion()
        for timer in (self._tick_timer,self._lookup_timer):
            if timer is not None:
                self.root.after_cancel(timer)
        self.root.destroy()
