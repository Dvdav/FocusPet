import unittest
from unittest.mock import Mock

from focuspet.animation import PetState
from focuspet.characters import CHARACTERS, FoxRenderer, create_renderer
from focuspet.storage import StateCodec, default_state


class CharacterTests(unittest.TestCase):
    def test_available_characters_render_all_states(self):
        for name in CHARACTERS:
            for state in PetState:
                with self.subTest(name=name, state=state):
                    canvas = Mock()
                    create_renderer(name, canvas).draw(state, 1)
                    canvas.delete.assert_called_once_with("all")
                    canvas.scale.assert_called_with("all", 0, 0, 1.0, 1.0)

    def test_selection_persistence_and_fallback(self):
        document = StateCodec.encode(default_state())
        settings = document["state"]["settings"]
        settings["character"] = "Blue alien"
        self.assertEqual(StateCodec.decode(document).settings.character, "Blue alien")
        del settings["character"]
        self.assertEqual(StateCodec.decode(document).settings.character, "Fox")
        self.assertIsInstance(create_renderer("Unavailable", Mock()), FoxRenderer)
