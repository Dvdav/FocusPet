# Windows 11 validation checklist

## What has been tested

Linux/Python 3.12: the standard-library automated test suite covers task/date/interval validation, occurrence transitions, scheduler deduplication, quiet and focus gating, missed/coalesced slots, explicit demo, persistence, optional feedback, lock, simulated DST, movement math and work-area geometry. Python source compilation and CLI help also pass.

## Remaining real desktop verification

The development runner is headless and does not have Windows APIs or a display. No graphical screenshot, Windows-native launch, mixed-DPI experiment, UIA taskbar lookup or executable build has been verified. This is a first source release, not a fully validated corporate deployment.

Use a non-sensitive test profile and an organization-approved environment:

- [ ] `python -m focuspet --data-dir <scratch-folder>` opens one fox, not a console error; exiting releases the lock.
- [ ] No mandatory dependency installation for basic operation; multiple launches using the same data folder are rejected.
- [ ] Pet is small, transparent where supported and above regular applications; click/drag, double-click settings and right-click menu work.
- [ ] While typing in another app, a scheduled reminder does not steal focus or prevent typing; inspect transparent regions and clicking behavior. Windows native nonactivation is best effort.
- [ ] Settings layout fits the display, form labels are readable, task list selection and keyboard tab navigation function; buttons remain reachable at 100%, 125%, 150% and 200% scaling.
- [ ] Save both an email and chat task with a manual anchor. Test selected task; pet moves toward saved point, displays the first action and supports Start, Done, Later and Skip.
- [ ] Install the optional approved UI Automation dependency. Verify Outlook and Teams pinned/running/grouped taskbar buttons, different taskbar placements and different Windows 11 updates; ambiguous/inaccessible cases use manual fallback.
- [ ] Uninstall or omit pywinauto; no errors, no network access, manual target still works.
- [ ] Use two monitors with different DPI and a monitor to the left/above primary (negative coordinates). Move pet and bubble between them, reconnect/disconnect one display, and verify clamping, alignment and dimensions.
- [ ] Using Tab and Space, enable Larger pet, High-contrast cards and Keep pet in place for reminders. Save and test a task with a distant anchor. Verify the enlarged pet stays put, the card and buttons are legible, and keyboard focus is visible. Repeat near monitor edges at different DPI. Restart, verify persistence, then disable each option and retest.
- [ ] Hide the character during work. Start and pause a work timer, open settings from the small menu button, then start a break and check the resting fox. Enable the completion star and disable motion. Confirm Done briefly shows a stationary star, Skip and Later do not, and focus stays in the foreground application. Hide and show the pet from Settings.
- [ ] Disable motion, turn idle walks on/off, and test quiet mode, focus, pause, resume, break timer and session recovery after sleep/restart.
- [ ] Verify interval coalescing, snooze, one-off schedule, work hours, disabled tasks and late reminder cutoff. Test local time changes.
- [ ] Edit/add/remove tasks and restart. Opt in/out of local feedback, clear it, and verify private data remains in the configured data directory.
- [ ] Observe idle CPU and memory in Task Manager; verify animations stop on arrival and optional idle walking cadence is low. Establish a measured resource budget, not an unverified claim.
- [ ] Run basic app with network disabled. No email or chat content, credentials, screenshots, keys or clipboard should be collected. Do not inspect sensitive work content during this test.
- [ ] Build approved dependencies and executable on the actual Windows version; test clean launch, close/uninstall and signatures/policy requirements. Do not bypass enterprise restrictions.

- [ ] Create a quick reminder with the menu and the configured Settings shortcut. Check the preview and cancel path. With a quiet test environment, try volumes 0 and 20, quiet mode with override, and an unavailable audio device. Confirm the visual card stays usable.

- [ ] With the network disconnected and a permitted installed speech language, open Quick reminder and click Dictate. Speak one phrase, edit it and cancel the dialog. Check that the reminder list is unchanged. Repeat and explicitly save, then delete the task. Try Cancel dictation mid-phrase, closing the dialog while listening, silence, denied microphone permission and unavailable recognition. Verify typing works throughout and the recognition process exits.

### Companion routes and characters

- [ ] At a fixed travel speed, repeat the same route at 10, 25 and 40 frames/sec. Check that the walking pose cadence stays consistent and the pet stops animating on arrival. Repeat a vertical crossing with motion disabled and confirm instant placement without a landing pose.

- [ ] Install a validated local pack, preview it, save it and restart. Check transparency, normal and larger sizes, idle fallback for missing poses and the focus menu button. Remove the pack and restart to verify the fox returns.

- [ ] Arrange two monitors above a third, with the lower monitor straddling their shared boundary. Save manual anchors on each upper monitor and request test reminders from below. Check climbing, descending and landing on each side, including negative coordinates and unequal DPI.
- [ ] Test a horizontal crossing, then leave a gap between displays. The pet should relocate immediately across a gap. Disable motion and repeat with touching displays. Disconnect the destination monitor during travel and verify that the pet and reminder remain accessible.
- [ ] Switch between Fox and Blue alien in Preferences. Check preview, restart persistence, larger size and reduced motion. Verify the reminder card stays clear of the enlarged character near the top edge.

## Deliberate limitations

- Explorer taskbar labels can differ by OS version, language and app state. Automatic lookup is best effort; exact icon identification is not guaranteed. The lookup is not allowed to inspect application content or click controls.
- First renderer uses Tkinter rather than PySide6. Overlay transparency, no-activate styles, DPI mapping and native placement must be validated on Windows, particularly when moving across monitors. Non-Windows is a developer fallback only.
- Idle walks are opt-in. Pet position and fallback anchors are absolute coordinates and may need recalibrating if displays or the taskbar move.
- No integration with inbox contents, chat contents, calendar, company systems or system-wide activity monitoring.
- Default timers are editable convenience values, not evidence-based fixed prescriptions.
- Source is English-only in the initial milestone. A new localization/renderer may be implemented later.
- JSON is not encrypted; use generic task labels and avoid sensitive information.
- No autonomous updates or auto-start; no deployment bypass. Dependency version ranges are not a full hashed lockfile; record the approved resolved versions when validating a release.

## Evidence/UX acceptance

Track only optional local feedback. It is not a clinical trial or performance measurement. Ask whether the pet helps the user remember a task, take the first step, and return after interruption without increasing distraction. Revisit design choices with the evidence register, rather than assuming a character is therapeutic.
