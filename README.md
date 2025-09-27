CAP GTM Handout Generator (PyQt GUI)

This repository contains a GTM handout generator dor Civil Air Patrol ES staff to utilize for helping members complete independent training.

Requirements

- Python 3.9+
- Install dependencies:

  pip install -r requirements.txt

Run

- Start the GUI:

  python main.py

Notes

- Data is stored in `gtm_tool_data/sections.json` and `gtm_tool_data/members.json`.
- PDFs are saved to the `output/` folder by default (change in Settings tab).
- The app requires a display (not headless).
