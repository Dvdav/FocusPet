# FocusPet contributor instructions

## Scope and principles

FocusPet is a local task companion, not treatment or a clinically proven medical product. Keep clinical and employer-specific personal information out of this public repository. Do not add message-content access, telemetry, screen captures, keylogging, credential handling, or enterprise-policy bypasses.

- Preserve object-oriented boundaries: immutable domain/value objects, application use cases, structural Protocol ports and concrete adapters.
- Favor composition and dependency injection. Avoid god classes where responsibilities can be separated; do not create an inheritance hierarchy simply for style.
- Keep Tk, filesystem, Windows UI Automation and real clocks out of the domain. New logic should be testable with a fake clock/repository/locator.
- All motion, reminders and feedback must be user-controllable, gentle and low-distraction. Do not introduce punishment, mandatory streaks or forced actions.
- Review `docs/evidence.md` before proposing ADHD-related behavior. Cite evidence precisely, distinguish extrapolation and hypotheses, and never claim efficacy of this app without validation.
- Windows-specific changes need an explicit fallback and documented manual test steps. Do not claim Windows validation on a headless Linux runner.

## Workflow

1. Read the corresponding GitHub issue and `docs/architecture.md`.
2. Run `python -m unittest discover -s tests -v` as a baseline.
3. Change only related modules; add tests, including negative paths. Keep unrelated changes separate.
4. Run automated tests and `python -m compileall -q focuspet run_focuspet.py`.
5. Describe changes, tests, uncertainties, and any required Windows checklist items in a PR. Keep issue open when real verification remains.
6. Do not commit local state, credentials, packages, build output or private notes.

Initial target: Python 3.12 on Windows 11. Tkinter source run requires no third-party dependencies. pywinauto and PyInstaller are optional dependencies; review package/license/policy compatibility before adding or updating packages. A license for FocusPet is an owner decision.
