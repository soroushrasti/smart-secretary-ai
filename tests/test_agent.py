import json, pytest
from app.agent.llm_chat import MockChat
from app.agent.tools import normalize_phone, normalize_text
from app.services.directory import parse_directory

def test_phone_normalization():
    assert normalize_phone("۰۹۱۲۳۴۵۶۷۸۹") == "09123456789"
    assert normalize_phone("+98 912 345 6789") == "09123456789"
    assert normalize_phone("12") is None

def test_persian_normalization():
    assert normalize_text("كيان") == "کیان"

def test_directory_parser_tolerant():
    out = parse_directory({"data": {"results": [{"full_name": "دکتر الف", "expertise": "پوست", "slug": "/dr/1"}, {"x": 1}]}})
    assert out == [{"name": "دکتر الف", "specialty": "پوست", "city": "", "url": "/dr/1", "next_available": ""}]

SLOTS = {"doctor": {"id": "d1", "name": "دکتر الف", "specialty": "پوست"}, "service": {"id": "s1", "name": "ویزیت"},
         "slots": [{"index": 1, "start_at": "2030-01-01T10:00:00+03:30", "label": "x"}, {"index": 2, "start_at": "2030-01-01T10:30:00+03:30", "label": "y"}]}
def tool(name, res): return {"role": "tool", "tool_call_id": "c", "name": name, "content": json.dumps(res)}

@pytest.mark.asyncio
async def test_mock_flow_search_then_slots_then_book():
    m = MockChat()
    r = await m.chat([{"role": "user", "content": "وقت دکتر پوست می‌خواهم"}], [])
    assert r["tool_calls"][0]["name"] == "search_doctors"
    r = await m.chat([{"role": "tool", "tool_call_id": "c", "name": "search_doctors", "content": json.dumps({"doctors": [{"id": "d1", "name": "الف", "specialty": "پوست"}], "matched_query": True})}], [])
    assert r["tool_calls"][0]["name"] == "find_available_slots"
    r = await m.chat([tool("find_available_slots", SLOTS), {"role": "assistant", "content": "list"},
                      {"role": "user", "content": "رزرو ۲ علی رضایی ۰۹۱۲۳۴۵۶۷۸۹"}], [])
    c = r["tool_calls"][0]
    assert c["name"] == "book_appointment" and c["arguments"]["start_at"].endswith("10:30:00+03:30") and c["arguments"]["patient_name"] == "علی رضایی"

@pytest.mark.asyncio
async def test_mock_smalltalk_gives_help():
    r = await MockChat().chat([{"role": "user", "content": "سلام"}], [])
    assert not r["tool_calls"] and r["content"]
