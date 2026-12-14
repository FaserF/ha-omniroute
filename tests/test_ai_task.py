"""Test OmniRoute AI Task platform."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.omniroute.ai_task import (
    OmniRouteAITaskEntity,
    async_setup_entry,
)
from custom_components.omniroute.const import DOMAIN


@pytest.mark.asyncio
async def test_ai_task_setup_entry(hass, mock_config_entry):
    """Test setting up ai_task platform."""
    mock_add = MagicMock()
    mock_client = MagicMock()
    mock_coord = MagicMock()

    hass.data[DOMAIN] = {
        mock_config_entry.entry_id: {
            "client": mock_client,
            "coordinator": mock_coord,
        }
    }

    await async_setup_entry(hass, mock_config_entry, mock_add)
    assert mock_add.called
    entities = mock_add.call_args[0][0]
    assert len(entities) == 1
    assert isinstance(entities[0], OmniRouteAITaskEntity)


@pytest.mark.asyncio
async def test_ai_task_execution(hass, mock_config_entry):
    """Test executing generative AI task."""
    mock_client = MagicMock()
    mock_client.async_chat_completion = AsyncMock(
        return_value={
            "choices": [{"message": {"content": "Reasoning complete."}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        }
    )
    mock_coord = MagicMock()

    entity = OmniRouteAITaskEntity(mock_config_entry, mock_client, mock_coord)
    entity.hass = hass

    assert entity.device_info["manufacturer"] == "OmniRoute"
    assert entity.device_info["model"] == "AI Gateway & Router"

    result = await entity.async_execute_task(
        prompt="Synthesize power consumption trends",
        model="coding-cascade",
    )

    assert result["success"] is True
    assert result["response"] == "Reasoning complete."
    assert result["model"] == "coding-cascade"
    assert entity._last_task_timestamp is not None
    assert entity.extra_state_attributes["status"] == "ready"

    attrs = entity.extra_state_attributes
    assert attrs["tasks_executed"] == 1
    assert attrs["last_model_used"] == "coding-cascade"
    assert attrs["last_latency_ms"] is not None
    assert attrs["last_task_timestamp"] == entity._last_task_timestamp


@pytest.mark.asyncio
async def test_ai_task_generate_data_and_image_ha_protocol(hass, mock_config_entry):
    """Test _async_generate_data and _async_generate_image match HA AITaskEntity API."""
    import base64
    from types import SimpleNamespace

    mock_client = MagicMock()
    mock_client.async_chat_completion = AsyncMock(
        return_value={
            "choices": [{"message": {"content": '```json\n{"name": "Lights"}\n```'}}]
        }
    )
    png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n").decode("ascii")
    mock_client.async_generate_image = AsyncMock(
        return_value=[f"data:image/png;base64,{png_b64}"]
    )
    mock_coord = MagicMock()
    entity = OmniRouteAITaskEntity(mock_config_entry, mock_client, mock_coord)
    entity.hass = hass

    task = SimpleNamespace(instructions="Suggest a name", structure=object())
    chat_log = SimpleNamespace(conversation_id="conv-123", content=[])
    data_res = await entity._async_generate_data(task, chat_log)
    assert data_res.conversation_id == "conv-123"
    assert data_res.data == {"name": "Lights"}

    img_task = SimpleNamespace(instructions="Draw a smart home")
    img_res = await entity._async_generate_image(img_task, chat_log)
    assert img_res.image_data == b"\x89PNG\r\n\x1a\n"
    assert img_res.mime_type == "image/png"
    assert img_res.conversation_id == "conv-123"


@pytest.mark.asyncio
async def test_ai_task_generate_image(mock_config_entry):
    """Test generating image via AI task entity."""
    mock_client = MagicMock()
    mock_client.async_generate_image = AsyncMock(
        return_value=["http://image.url/1.png"]
    )
    mock_coord = MagicMock()

    entity = OmniRouteAITaskEntity(mock_config_entry, mock_client, mock_coord)
    urls = await entity.async_generate_image("Sunset over mountain cabin")
    assert urls == ["http://image.url/1.png"]


@pytest.mark.asyncio
async def test_ai_task_analyze_image(mock_config_entry):
    """Test multimodal vision analysis."""
    mock_client = MagicMock()
    mock_client.async_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": "The image shows a front door delivery package."
                    }
                }
            ]
        }
    )
    mock_coord = MagicMock()

    entity = OmniRouteAITaskEntity(mock_config_entry, mock_client, mock_coord)
    desc = await entity.async_analyze_image(
        prompt="What is in the porch camera?",
        image_url="http://camera.local/snapshot.jpg",
    )
    assert desc == "The image shows a front door delivery package."
