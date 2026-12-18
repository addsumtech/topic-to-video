"""The Blender side of a plate (scripts/blender_plate.py). Every module here runs INSIDE Blender (bpy), imported by
blender/runner.py; nothing here is imported by the host Python except hdri.py (the HDRI library, plain Python: scripts/hdri.py
uses it too) and roomplate.py's camera fit and check image (plain Python; the rest of it needs bpy)."""
