import pytest
from app.services.llm import MockLLM
@pytest.mark.asyncio
async def test_booking_intent():
    result=await MockLLM().classify_intent("می‌خواهم نوبت رزرو کنم")
    assert result["intent"]=="appointment"
@pytest.mark.asyncio
async def test_symptom_handoff():
    result=await MockLLM().classify_intent("درد شدید دارم")
    assert result["requires_human"] is True
@pytest.mark.asyncio
async def test_unknown_intent_requires_human():
    result=await MockLLM().classify_intent("یک سوال خاص دارم")
    assert result["requires_human"] is True
