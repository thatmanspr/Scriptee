#!/usr/bin/env python3
"""Compatibility imports for Scriptee's flat module layout; CLI via cli.main."""

if __name__ == "__main__":
    from cli import main
    main()
    raise SystemExit(0)

import config
import text_format
import fountain
import stats
import recovery
import pdf_geometry
import pdf_export
import ui_helpers
import screens
import versions
import editor
import app

from config import *  # noqa: F401,F403
from text_format import *  # noqa: F401,F403
from fountain import *  # noqa: F401,F403
from stats import *  # noqa: F401,F403
from recovery import *  # noqa: F401,F403
from pdf_geometry import *  # noqa: F401,F403
from pdf_export import *  # noqa: F401,F403
from ui_helpers import *  # noqa: F401,F403
from screens import *  # noqa: F401,F403
from versions import *  # noqa: F401,F403
from editor import *  # noqa: F401,F403
from app import *  # noqa: F401,F403

# A few underscore-prefixed helpers the test suite calls directly; star
# imports skip names starting with "_", so pull these in by hand.
from pdf_export import _pdf_element_is_glued, _forced_style  # noqa: F401
from pdf_geometry import _recompute_pdf_geometry, _apply_pdf_font_config, _pdf_font_for_style  # noqa: F401
from config import _bundled_courier_prime  # noqa: F401
from fountain import _needs_action_force  # noqa: F401
from text_format import _styled_wrap_uncached, _collapsed_offset, _inverse_collapsed_offset, _inverse_display_offset  # noqa: F401

