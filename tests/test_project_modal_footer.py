"""Lock the New Project dialog so Cancel and Create stay inside a short viewport."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

HUD = (Path(__file__).resolve().parents[1] / "darkbox_foundry" / "hud.py").read_text(encoding="utf-8")


class ProjectModalFooterTests(unittest.TestCase):
    def test_actions_stay_outside_the_scrolling_body(self) -> None:
        modal = HUD.split('id="projectModal"', 1)[1].split("</dialog>", 1)[0]
        body = modal.index('<div class="project-body">')
        error = modal.index('id="projectError"')
        cancel = modal.index('id="cancelBtn"')
        create = modal.index(">Create project<")
        self.assertLess(body, error)
        self.assertLess(error, cancel)
        self.assertLess(cancel, create)
        self.assertIn("</div>", modal[body:error])

    def test_open_dialog_pins_the_footer(self) -> None:
        dialog = re.search(r"#projectModal\[open\]\{([^}]+)\}", HUD)
        footer = re.search(r"#projectForm>\.flex\{([^}]+)\}", HUD)
        body = re.search(r"#projectForm \.project-body\{([^}]+)\}", HUD)
        self.assertIsNotNone(dialog)
        self.assertIsNotNone(footer)
        self.assertIsNotNone(body)
        for part in ("display:flex", "flex-direction:column", "overflow:hidden", "padding:0", "max-height:"):
            self.assertIn(part, dialog.group(1))
        self.assertIn("flex:none", footer.group(1))
        self.assertIn("overflow:auto", body.group(1))
        self.assertIn("min-height:0", body.group(1))


if __name__ == "__main__":
    unittest.main()
