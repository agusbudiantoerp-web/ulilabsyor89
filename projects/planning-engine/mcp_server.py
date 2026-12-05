"""MCP stdio server for calendar-based 14-day schedule lookahead.

Run from this directory:
  python mcp_server.py --tasks tasks.csv --rels relationships.csv --project-start 2026-12-01
Configure the MCP client to launch this command with the project's CSV paths.
"""
from __future__ import annotations
import argparse
import json
import pandas as pd
from mcp.server.fastmcp import FastMCP
from engine.schedule_intelligence import calendar_lookahead

mcp = FastMCP("planning-engine-lookahead")
_DATA = {"tasks":None,"rels":None,"project_start":None,"calendar":"working","holidays":[]}

@mcp.tool()
def load_schedule(tasks_csv: str, relationships_csv: str, project_start: str,
                  calendar: str = "working", holidays_csv: str = "") -> str:
    """Load activity and relationship CSVs for lookahead. Tasks need task_id,name,duration; rels need pred,succ,type,lag."""
    tasks = pd.read_csv(tasks_csv)
    rels = pd.read_csv(relationships_csv)
    holidays = pd.read_csv(holidays_csv)["date"].astype(str).tolist() if holidays_csv else []
    _DATA.update(tasks=tasks,rels=rels,project_start=project_start,calendar=calendar,holidays=holidays)
    return json.dumps({"loaded_activities":len(tasks),"relationships":len(rels),"project_start":project_start,
                       "calendar":calendar,"holidays":len(holidays)})

@mcp.tool()
def get_two_week_lookahead(horizon_days: int = 14) -> str:
    """Return scheduled activities intersecting the next 14 calendar days (or chosen horizon)."""
    if _DATA["tasks"] is None:
        return json.dumps({"error":"Call load_schedule first."})
    df = calendar_lookahead(_DATA["tasks"],_DATA["rels"],_DATA["project_start"],
                            horizon_days=horizon_days,calendar=_DATA["calendar"],holidays=_DATA["holidays"])
    return df.to_json(orient="records",date_format="iso")

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--tasks",required=True)
    parser.add_argument("--rels",required=True)
    parser.add_argument("--project-start",required=True)
    parser.add_argument("--calendar",choices=["working","calendar"],default="working")
    parser.add_argument("--holidays",default="")
    args=parser.parse_args()
    _DATA["tasks"]=pd.read_csv(args.tasks)
    _DATA["rels"]=pd.read_csv(args.rels)
    _DATA["project_start"]=args.project_start
    _DATA["calendar"]=args.calendar
    _DATA["holidays"]=pd.read_csv(args.holidays)["date"].astype(str).tolist() if args.holidays else []
    mcp.run()
