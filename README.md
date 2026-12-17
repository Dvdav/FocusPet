# FocusPet

A small, local desktop companion for turning planned work into approachable next steps. Designed for adults who benefit from external reminders and a low-distraction workspace, including people with ADHD. **FocusPet is a productivity aid, not treatment or a clinically validated intervention.**

## Quick start (Windows 11)

Use an organization-approved Python installation with Tcl/Tk included. Python 3.12 is the initial development target; Python 3.11 or newer is required. No package installation is required for basic reminders.

```powershell
git clone https://github.com/Dvdav/FocusPet.git
cd FocusPet
py -3.12 -m focuspet
```

If your approved Python environment is invoked as `python`, use `python -m focuspet` instead.

A small orange fox appears near the bottom-right of the display. Double-click it or right-click and choose **Settings / tasks**. The example tasks are disabled until you choose to enable them.

### First test

1. Select **Check email** or **Check chat** in Settings.
2. Drag the pet above the desired application icon and use **Use pet position** to save a fallback position.
3. Save the task; select **Test selected task** to see a reminder immediately.
4. Choose Start, Done, Later or Skip. Start marks the task as in progress; it does not open or click the target application.
5. Set the desired time, weekdays and enable the real reminders. For multiple reminders per day, fill in Repeat interval and Until. For one-off tasks, use the ISO date field (YYYY-MM-DD) and leave the interval blank.

Use Preferences to choose working hours, snooze, late-reminder limit, motion, occasional idle walks (off by default), optional automatic taskbar lookup and local feedback. The **Focus** tab includes adjustable work and break timers and an optional return-to-task note. Quiet mode and active focus/break sessions suppress ordinary reminders. An expressly requested test reminder can still appear.

### Optional automatic taskbar location

For supported Windows 11 taskbars, install the optional dependency through an approved Python package source:

```powershell
py -3.12 -m pip install -r requirements-windows.txt
```

Enable **Try taskbar application detection** in Preferences. Enter a recognizable application label such as Outlook or Teams in the task. FocusPet searches only the Explorer taskbar's button names and bounding rectangles, not messages or application content. A timeout, inaccessible taskbar, no match or ambiguous match uses the manually saved position instead. Automatically identifying every Windows 11 shell layout is not guaranteed.

### Build an executable locally

Run the build on Windows, not on Linux or macOS. If your organization permits the dependencies:

```powershell
py -3.12 -m pip install -r requirements-build.txt
py -3.12 -m PyInstaller --noconfirm --clean --windowed --onefile --name FocusPet --collect-submodules pywinauto run_focuspet.py
```

The expected output is `dist/FocusPet.exe`. The supplied `build.ps1` runs the same build command after dependencies are installed. For a folder-based distribution, omit `--onefile`. No admin elevation, signing workaround, or bypass of workplace controls is provided. **The Windows executable has not been built in the development environment.**

## Architecture

Domain objects and policies are independent of Tk, Windows UI Automation, filesystem access and real time. Infrastructure services implement typed ports and are composed in the entry point.

- `focuspet/domain.py`: immutable task, schedule, occurrence, focus session, geometry and settings models.
- `focuspet/application.py`: application service, scheduler and reminder policy.
- `focuspet/ports.py`: interfaces for clocks, storage, desktop location and pet rendering.
- `focuspet/storage.py`, `clock.py`, `instance.py`: local infrastructure and single-instance lock.
- `focuspet/desktop.py`: screen geometry, optional Windows taskbar and native placement adapter.
- `focuspet/animation.py`, `pet_view.py`: movement state and original vector-drawn fox.
- `focuspet/settings_view.py`, `controller.py`: views and interaction orchestration.

Read [architecture and decisions](docs/architecture.md) and [evidence register](docs/evidence.md) before extending the project.

## Test

```powershell
py -3.12 -m unittest discover -s tests -v
```

IANA time-zone data is needed for two DST fixtures; if absent (often on Windows), install the optional test requirements or expect these fixtures to be skipped. All other tests are dependency-free. The actual graphical interface and Windows taskbar integrations require a Windows desktop; use the [Windows validation checklist](docs/windows-validation.md).

## Privacy and control

- Local-only at runtime, no network requests, account credentials, analytics, screenshots, clipboard reading, keystroke capture or automatic email/chat content access.
- Taskbar lookup is limited to location discovery and can be turned off.
- User settings, task text, minimal occurrence state and optional feedback are stored in `%LOCALAPPDATA%\FocusPet\state.json` on Windows. The instance lock is local too. State is plain JSON, not encrypted. Avoid sensitive task text on a shared computer, or use abstract task names.
- Feedback counting is off by default and clearable. Reminder state is retained briefly for deduplication and recovery; terminal entries older than two days are removed on reconciliation.
- Use the pet menu to exit before deleting its data directory for a full local reset. Running with `--data-dir PATH` uses an isolated folder.
- Do not use the tool on a managed machine without permission. Do not commit any private settings, notes, or workplace data.

In Settings → Preferences, choose **Larger pet** for a 150% character size, **High-contrast cards** for black-and-white reminders, or **Keep pet in place for reminders** to show the action card without moving toward a taskbar icon or saved anchor. Save preferences to apply your choices.

Right-click the pet and choose **Capture an idea** to open the Ideas tab. Enter up to 240 characters and press Enter to save. The list holds 50 ideas in the same local plaintext state file as tasks. Select an entry and choose **Remove selected idea** to delete it after confirmation. Capturing an idea leaves the current reminder and focus timer in place.

In **Settings → Focus**, record the current action and what to do next. **Save and pause work** stores both fields and pauses a running work timer together. Use **Pause / resume** to continue it. Checkpoints survive restart, and the next action appears on the break-ended card. **Erase checkpoint** clears both fields.

In **Preferences**, **Hide character during work** replaces the fox with a small menu button during a work session, including while paused. Double-click it for settings or right-click for the pet menu. **Show a star after Done** enables a brief, stationary star beside the fox after completing a task. Both options start off.

Use **Work plan** for an unscheduled list of up to 30 actions. Save the list, then choose **Finish current action** to move to the next step. A focus timer is optional. Remaining actions are stored in the local state file.

In **Preferences**, preview the fox or blue alien and save your selection. With motion enabled, the pet follows connected monitor edges to a target. Disconnected displays use immediate relocation. Optional **10-minute work check-ins** appear during active work sessions and can be dismissed. Quiet mode suppresses them.

Choose **Quick reminder** in the pet menu. Type “Meeting in 10 minutes” or “Напомни про встречу завтра в 09:00”, preview the exact local date and time, then confirm. Lead minutes move the cue earlier. By default it is silent and waits through quiet time, focus and closed work hours. Each reminder offers a visual override and optional Windows sound volume. Quiet mode always suppresses sound. Use the Tasks tab to edit or delete the resulting task. Preferences offers an optional F6 or F8 shortcut while Settings is active.

With optional feedback enabled, Preferences counts explicit Done, Later and Skip actions on regular reminders, plus your Helpful and Distracting ratings. **Start comparison** saves the current counts as a baseline and starts fresh trial counts. Choose periods of similar length and task load, and change a preference yourself if you want to compare it. Clearing feedback or switching it off erases both periods.

On a reminder card, **Later** uses your usual delay. **Choose delay…** sets 1–120 minutes for this occurrence. **Dismiss** closes this occurrence and preserves future reminders, without counting it as Done or Skip.

On Windows, **Dictate** in Quick reminder listens for one phrase using the installed Windows desktop speech recognizer and default microphone. Review or erase the editable text, then preview and explicitly save. Cancel dictation or close the dialog to discard pending recognition. FocusPet writes no audio files. Typed input remains available when the recognizer, microphone or approved Windows PowerShell is unavailable. Language support depends on the installed recognizer.

In **Preferences**, **Speed (pixels/sec)** controls travel speed (150–900), and **Frames/sec** controls redraw frequency (10–40). Both settings apply to animated movement. Turn off **Animate pet movement** for immediate placement.

## Initial milestone and limitations

The initial source milestone includes scheduling, settings, reminders, a pet overlay, movement, focus and break sessions, optional feedback, a Windows locator adapter, and local persistence. Automated tests cover the domain/application, geometry, storage and motion. The development environment is headless Linux: visual layout, focus behavior, Windows taskbar discovery, mixed-DPI handling, and executable packaging remain **unverified on real Windows 11**. Manual anchoring is the fallback; all pet animation is optional. Read [known limitations and validation](docs/windows-validation.md).

See the [GitHub issue backlog](https://github.com/Dvdav/FocusPet/issues). The English interface and Tkinter first implementation are deliberate initial decisions; additional languages and other renderers can be added later. No third-party art is included. A repository license has not yet been selected by its owner.

For local character installation and the offline validation command, see [Local character art packs](docs/skin-packs.md).
