# BMScope

Battery Management & Diagnostic Platform — first desktop UI build.

## Run

1. Install Python 3.11 or newer.
2. Open a terminal in this folder.
3. Create a virtual environment:

   `python -m venv .venv`

4. Activate it on Windows:

   `.venv\Scripts\activate`

5. Install dependencies:

   `pip install -r requirements.txt`

6. Start:

   `python app.py`

This version is **simulation mode only**. It creates the professional application shell and dashboard using simulated BMS values.

Next stages:
- Cell Monitoring page
- Thermal page
- Safety & Protection page
- Analytics with live graphs
- Diagnostics/event log
- Communication page
- SQLite data logging
- Serial/USB
- CAN / RS485 integration
