import os
import json
import httpx
from dotenv import load_dotenv

load_dotenv("e:/Startup Park/sentinel/backend/.env")

NOTION_API_KEY = os.getenv("NOTION_API_KEY")
NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID")

def _txt(content: str, bold=False, color=None):
    block = {"type": "text", "text": {"content": content}}
    if bold or color:
        block["annotations"] = {}
        if bold:  block["annotations"]["bold"]  = True
        if color: block["annotations"]["color"] = color
    return block

def _heading1(text: str):
    return {"object":"block","type":"heading_1","heading_1":{"rich_text":[_txt(text)]}}

def _heading2(text: str):
    return {"object":"block","type":"heading_2","heading_2":{"rich_text":[_txt(text)]}}

def _paragraph(*parts):
    return {"object":"block","type":"paragraph","paragraph":{"rich_text": list(parts)}}

def _divider():
    return {"object":"block","type":"divider","divider":{}}

def _callout(text: str, icon: str, color: str):
    return {
        "object":"block","type":"callout",
        "callout": {
            "rich_text": [_txt(text)],
            "icon": {"type":"emoji","emoji": icon},
            "color": f"{color}_background"
        }
    }

def _quote(*parts):
    return {"object":"block","type":"quote","quote":{"rich_text": list(parts)}}

def _todo(text, checked=True):
    return {"object":"block","type":"to_do","to_do":{"rich_text":[_txt(text)], "checked": checked}}

payload = {
    "parent": {"database_id": NOTION_DATABASE_ID},
    "properties": {
        "Name": {"title": [{"text": {"content": f"[SENTINEL TEST] SITREP"}}]}
    },
    "children": [
        _callout(f"🚨 CRITICAL INCIDENT REPORT", "🚨", "red"),
        _divider(),
        _heading1("1. Executive Summary"),
        _quote(_txt("Test sitrep", color="blue")),
        _divider(),
        _heading1("2. Real-Time Telemetry"),
        _callout(f"QML Emergency Probability: 95%", "🔬", "blue"),
        _paragraph(_txt("Severity Level: ", bold=True), _txt(f"5/5", color="red")),
        _divider(),
        _heading1("3. Active Response Units"),
        _todo(f"Dispatch units", True),
        _divider()
    ]
}

headers = {
    "Authorization": f"Bearer {NOTION_API_KEY}",
    "Content-Type":  "application/json",
    "Notion-Version": "2022-06-28"
}

resp = httpx.post("https://api.notion.com/v1/pages", headers=headers, json=payload, timeout=8.0)
print(resp.status_code)
try:
    print(resp.json())
except:
    print(resp.text)
