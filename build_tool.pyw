#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "Soft"))
if len(sys.argv) > 1:
    from build import main as cli_main; cli_main()
else:
    from ra_build_tool import main as gui_main; gui_main()
