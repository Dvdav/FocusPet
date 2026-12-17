from dataclasses import replace
from datetime import date, datetime, time, timezone
import json
from pathlib import Path
import tempfile
import unittest

from focuspet.domain import FocusMode, FocusSession, Occurrence, Point, Schedule, Target
from focuspet.instance import InstanceLock
from focuspet.storage import JsonStateRepository, StateCodec, default_state

NOW=datetime(2026,12,17,9,0,tzinfo=timezone.utc)


class StorageTests(unittest.TestCase):
    def test_default_examples_opt_in(self):
        state=default_state()
        self.assertTrue(state.tasks)
        self.assertTrue(all(not t.enabled for t in state.tasks))

    def test_appearance_preferences(self):
        state = default_state()
        keys = ("large_pet", "high_contrast", "stationary_reminders", "hide_focus_character", "completion_star")
        settings = replace(state.settings, **dict.fromkeys(keys, True))
        document = StateCodec.encode(replace(state, settings=settings))
        self.assertEqual(StateCodec.decode(document).settings, settings)
        for key in keys:
            with self.subTest(key=key), self.assertRaises(ValueError):
                replace(settings, **{key: "false"})
            del document["state"]["settings"][key]
        self.assertEqual(StateCodec.decode(document), state)

    def test_idea_list_persistence_and_legacy_default(self):
        state = replace(default_state(), thoughts=("First", "Second"))
        document = StateCodec.encode(state)
        self.assertEqual(StateCodec.decode(document), state)
        document["state"]["thoughts"] = "invalid"
        with self.assertRaises(ValueError):
            StateCodec.decode(document)
        del document["state"]["thoughts"]
        self.assertEqual(StateCodec.decode(document).thoughts, ())

    def test_checkpoint_storage_and_old_note(self):
        state = replace(default_state(), current_action="Read", return_note="Summarize", plan=("Read", "Write"))
        document = StateCodec.encode(state)
        self.assertEqual(StateCodec.decode(document), state)
        del document["state"]["current_action"]
        self.assertEqual(StateCodec.decode(document), replace(state, current_action=""))

    def test_feedback_comparison_roundtrip_and_old_counters(self):
        from focuspet.domain import Feedback
        state = replace(default_state(), feedback=Feedback(skipped=2),
                        feedback_baseline=Feedback(helpful=1, done=3))
        document = StateCodec.encode(state)
        self.assertEqual(StateCodec.decode(document), state)
        del document["state"]["feedback_baseline"]
        document["state"]["feedback"] = {"helpful": 2, "distracting": 1}
        self.assertEqual(StateCodec.decode(document).feedback, Feedback(2, 1))

    def test_roundtrip(self):
        task=replace(default_state().tasks[0],enabled=True,target=Target("Mail",Point(-100,500)),
                     schedule=Schedule(time(9),once_on=date(2026,12,17)))
        state=replace(default_state(),tasks=(task,),focus=FocusSession.begin(FocusMode.WORK,NOW,25,"note"),
                      occurrences=(Occurrence("key",task.id,NOW,NOW).present(),))
        self.assertEqual(StateCodec.decode(StateCodec.encode(state)),state)

    def test_atomic_save_and_corrupt_state_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"state.json"
            repo=JsonStateRepository(path)
            repo.save(default_state())
            self.assertEqual(repo.load(),default_state())
            self.assertEqual(list(Path(folder).iterdir()),[path])
            path.write_text("invalid json",encoding="utf-8")
            with self.assertRaises(ValueError):
                repo.load()
            self.assertEqual(path.read_text(encoding="utf-8"),"invalid json")

    def test_unknown_schema_rejected(self):
        doc=StateCodec.encode(default_state())
        doc["version"]=999
        with self.assertRaises(ValueError):
            StateCodec.decode(doc)

    def test_instance_lock_prevents_second_writer(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"instance.lock"
            with InstanceLock(path):
                with self.assertRaises(RuntimeError):
                    with InstanceLock(path):
                        self.fail("A second process lock should be rejected.")
            with InstanceLock(path):
                pass
