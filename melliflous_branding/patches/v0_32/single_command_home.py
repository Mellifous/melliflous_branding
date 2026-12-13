# Copyright (c) 2026, Melliflous and contributors
# License: MIT. See license.txt
"""Hide the standard Home workspace so Command Home is the only home screen.

The workspace row is not deleted. Desk boot can still resolve it. Users pinned
to that workspace are unpinned. The desk script sends /desk and /desk/home to
/desk/command-home.
"""

from melliflous_branding.single_home import ensure_single_home


def execute():
	ensure_single_home()
