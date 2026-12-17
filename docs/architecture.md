# Architecture and decisions

## Design goals

Maintainable object-oriented code without needless inheritance, independently testable policies, replaceable platform components and an offline-by-default runtime. User autonomy and minimal attention cost are higher priorities than engagement.

```mermaid
flowchart TD
    Composition["Composition root (__main__)"] --> Controller["DesktopController"]
    Composition --> Service["FocusPetService"]
    Controller --> Service
    Controller --> Views["PetWindow / SettingsWindow / ReminderWindow"]
    Controller --> Locator["DesktopLocator port"]
    Views --> Geometry["DesktopPlacement / Movement"]
    Service --> Scheduler["Scheduler / ReminderPolicy"]
    Scheduler --> Domain["Task / Schedule / Occurrence / FocusSession"]
    Service --> Clock["Clock port"]
    Service --> Repository["StateRepository port"]
    Clock --> Sys["SystemClock"]
    Repository --> JSON["JsonStateRepository / StateCodec"]
    Locator --> Win["WindowsDesktop / StaticDesktop"]
```

Dependencies point inward: the domain imports no infrastructure or GUI. Application rules depend on domain types and structural interfaces (Protocols). The composition root supplies concrete adapters. Tests inject fake clocks and repositories. Immutable value objects and state snapshots use dataclasses; transitions are explicit operations rather than external status mutations. Use composition over deep class hierarchies.

### State lifecycle

Scheduled occurrence → queued → presented → started → done/skipped. Presented or started occurrences may be snoozed; snoozed returns to presented. Stale items expire. At most one occurrence is active. Each scheduled slot gets a deterministic ID (task ID + local date + local time), so restarting or repeated local-hour DST transitions cannot create a duplicate within the retained state window.

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Presented
    Presented --> Started
    Presented --> Snoozed
    Started --> Snoozed
    Snoozed --> Presented
    Presented --> Done
    Started --> Done
    Started --> Skipped
    Presented --> Dismissed
    Started --> Dismissed
    Presented --> Skipped
    Queued --> Expired
    Snoozed --> Expired
    Presented --> Expired
    Started --> Expired
```

The scheduler checks at one-second intervals while the desktop event loop is active, reconciles the current local date, expires stale occurrences according to configured lateness, coalesces repeated missed slots for the same task and chooses a single due reminder. An explicit snooze takes precedence over future repeats of that task. Started occurrences expire after one day so a forgotten item does not block the next day. Skipped/done are explicit user decisions; disabling a task cancels its pending occurrences. Demo reminders use their own IDs. One-off tasks do not recur; slots from earlier dates are not reconstructed after a long downtime.

Working hours, quiet mode and focus/break sessions gate regular presentation. A paused focus session still gates reminders until resumed or stopped. The late-reminder cutoff continues running during quiet/focus, which avoids a backlog of old popups; a longer configurable grace period can retain them. Demo reminders are an explicit user request, independent of work hours.

### Local timing

Persist timestamps with an offset (normally UTC); apply recurring schedules to local wall time via the Clock port. Skip nonexistent times in a forward DST gap when the OS conversion identifies them. Repeated local-time slots are deduplicated. Native time-zone behavior on Windows needs manual verification; the tests use IANA time-zone fixtures. Store focus session end/paused duration for restart recovery. A quiet interval never forces a break.

### Desktop behavior

A location request is made only for a newly displayed reminder with a target label. The optional Windows adapter queries Explorer taskbar controls, using a single background daemon worker. A two-second UI wait prevents slow UI Automation from freezing the event loop; a stale result is ignored. A hanging native lookup cannot be forcibly interrupted; the worker is abandoned for UI purposes and subsequent lookups use fallback until it returns.

The movement and layout models are independent of rendering. Windows monitor work areas come from native APIs; the positioner tries a per-monitor-DPI-aware process, non-activating top-level window styles, and signed virtual screen coordinates. Real mixed-DPI and shell behavior are unverified. When a monitor disappears, the pet is clamped into a current work area. Tk emits a simple color-key-transparent overlay on Windows, with an opaque fallback elsewhere. Reduced motion immediately jumps to the destination; idle walks are explicitly opt-in. The original fox can be replaced by another view implementation.

### ADR-001: standard-library UI for the initial milestone

Use Python 3.12 as the development and initial packaging target, with Python 3.11+ source compatibility. Tkinter is included in typical approved Windows Python distributions and avoids a large required GUI package on corporate systems. PySide6 remains a possible later replacement if transparency, accessibility, animation or multi-monitor behavior proves inadequate. Do not expose Tk types in the domain or application. Optional pywinauto provides scoped UI Automation; a manual anchor always works independently of it on a supported display.

### ADR-002: JSON repository, no database dependency

Use a versioned atomic JSON snapshot for the small initial state. Typed repository port enables a future SQLite adapter if needed. No persistent telemetry, account tokens or medical records. Single-instance OS lock prevents simultaneous writes; atomic replace protects against partial writes. An unreadable or unknown-schema state is rejected instead of silently overwritten. Local state is not encrypted.

Terminal occurrence history is limited to roughly two days and exists to deduplicate scheduled reminders. Optional usefulness counters are separate, disabled by default and erased on opt-out. A user can delete the entire data directory after closing FocusPet. No sensitive local state belongs in Git.

### ADR-003: gentle reminders with user autonomy

Only one actionable reminder at a time; no forced actions, punitive language, scoring, or default continuous movement. Present a task and one next step. Start changes application state only; it does not launch another application. Done, Later and Skip are user controlled. A taskbar match is an assistive cue, not validation of productivity. Provide a clear exit; no startup persistence.

### ADR-004: evidence as a reviewed input, not a medical claim

The evidence register documents sources, confidence, outcome and limitations; accepted design features reference the rationale. Pet movement, position-based cues, exact timing values and feedback UI are product hypotheses. Review evidence before each substantial release. A study of CBT or another digital product is not proof of efficacy of this app.

### Extension checklist

1. Create or extend a GitHub issue with acceptance criteria and an evidence/privacy impact review.
2. Write or extend domain/application tests first; add platform tests using mocks and a real Windows checklist where needed.
3. Implement an object with a cohesive responsibility; inject dependencies, avoid module-global mutable state.
4. Keep optional Windows integration isolated; prove the fallback.
5. Test error paths, restarts, disabled features and opt-outs.
6. Review code and documentation; report limitations instead of claiming unperformed Windows or clinical validation.
