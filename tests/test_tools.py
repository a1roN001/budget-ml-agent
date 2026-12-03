import json
from types import SimpleNamespace
import pytest
from pydantic import BaseModel, ConfigDict

from agent.agent import Agent
from agent.tools import (
    Tool,
    ToolRegistry,
    create_default_registry,
    nlp_preprocess,
)


# --- 1. Тесты реестра и валидации ---

class DummyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: int
    label: str = "default"


def _dummy_func(x: int, label: str = "default") -> dict:
    return {"doubled": x * 2, "label": label}


def test_registry_register_and_duplicate():
    registry = ToolRegistry()
    tool = Tool(
        name="dummy",
        description="Test tool",
        input_schema=DummyInput,
        func=_dummy_func,
    )
    registry.register(tool)
    assert registry.get("dummy") is tool
    assert len(registry.list_tools()) == 1

    with pytest.raises(ValueError, match="already registered"):
        registry.register(tool)


def test_registry_unknown_tool():
    registry = ToolRegistry()
    result = registry.execute("non_existent", {"x": 1})
    assert result.success is False
    assert "not found" in result.error


def test_registry_validation_errors():
    registry = ToolRegistry()
    registry.register(
        Tool(name="dummy", description="Test", input_schema=DummyInput, func=_dummy_func)
    )

    # Неверный тип аргумента (неприводимая строка вместо int)
    res_bad_type = registry.execute("dummy", {"x": "not_a_number"})
    assert res_bad_type.success is False
    assert "Invalid arguments" in res_bad_type.error

    # Отсутствует обязательный аргумент
    res_missing = registry.execute("dummy", {"label": "only_label"})
    assert res_missing.success is False
    assert "Invalid arguments" in res_missing.error

    # Лишний аргумент (проверка extra="forbid")
    res_extra = registry.execute("dummy", {"x": 5, "unexpected": 123})
    assert res_extra.success is False
    assert "Invalid arguments" in res_extra.error


def test_registry_execution_and_serialization():
    registry = ToolRegistry()
    registry.register(
        Tool(name="dummy", description="Test", input_schema=DummyInput, func=_dummy_func)
    )

    result = registry.execute("dummy", {"x": 21, "label": "answer"})
    assert result.success is True
    assert result.data == {"doubled": 42, "label": "answer"}

    # Проверка сериализации в JSON
    serialized = result.to_json()
    parsed = json.loads(serialized)
    assert parsed["success"] is True
    assert parsed["data"]["doubled"] == 42


# --- 2. Тесты nlp_preprocess ---

def test_nlp_preprocess_russian():
    text = "Пользователь изучает машинное обучение!"
    res = nlp_preprocess(text)

    assert res["original_text"] == text
    assert res["normalized_text"] == "пользователь изучает машинное обучение"
    assert res["tokens"] == ["пользователь", "изучает", "машинное", "обучение"]
    assert res["lemmas"] == ["пользователь", "изучать", "машинный", "обучение"]
    assert res["language_detected"] == "ru"


def test_nlp_preprocess_english():
    text = "Cats are running faster than dogs!!!"
    res = nlp_preprocess(text)

    assert res["normalized_text"] == "cats are running faster than dogs"
    assert res["tokens"] == ["cats", "are", "running", "faster", "than", "dogs"]
    assert res["lemmas"] == ["cat", "be", "run", "fast", "than", "dog"]
    assert res["language_detected"] == "en"


def test_nlp_preprocess_mixed():
    text = "Изучаю machine learning и нейросети"
    res = nlp_preprocess(text)

    assert res["language_detected"] == "mixed"
    assert res["tokens"] == ["изучаю", "machine", "learning", "и", "нейросети"]
    assert res["lemmas"] == ["изучать", "machine", "learn", "и", "нейросеть"]


@pytest.mark.parametrize("empty_input", ["", "   ", "!!! ??? ---"])
def test_nlp_preprocess_empty_and_punctuation(empty_input):
    res = nlp_preprocess(empty_input)

    assert res["original_text"] == empty_input
    assert res["normalized_text"] == ""
    assert res["tokens"] == []
    assert res["lemmas"] == []
    assert res["language_detected"] == "unknown"


# --- 3. Тест цикла вызова инструментов в Agent (без реального API) ---

class MockMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls

    def model_dump(self, exclude_none=True):
        data = {"role": "assistant"}
        if self.content is not None:
            data["content"] = self.content
        if self.tool_calls is not None:
            data["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in self.tool_calls
            ]
        return data


class FakeProvider:
    """Имитирует 2 шага: сначала запрос на вызов тула, затем финальный ответ."""
    def __init__(self):
        self.calls = 0

    def chat_completion(self, messages, model, tools=None):
        self.calls += 1
        if self.calls == 1:
            tool_call = SimpleNamespace(
                id="call_123",
                function=SimpleNamespace(
                    name="nlp_preprocess",
                    arguments=json.dumps({"text": "Коты бежали"}),
                ),
            )
            msg = MockMessage(content=None, tool_calls=[tool_call])
        else:
            msg = MockMessage(content="Готово: кот, бежать", tool_calls=None)

        usage = SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=usage)


def test_agent_tool_calling_loop(monkeypatch):
    # Отключаем запись логов использования на диск во время теста
    monkeypatch.setattr("agent.agent.log_usage", lambda record: None)

    registry = create_default_registry()
    provider = FakeProvider()
    agent = Agent(
        provider=provider,
        model="fake-model",
        max_history_messages=10,
        tool_registry=registry,
    )

    reply = agent.send("Разбей на леммы: Коты бежали")

    assert reply == "Готово: кот, бежать"
    assert provider.calls == 2
    # В истории должно быть 4 записи: user -> assistant(tool_calls) -> tool -> assistant
    assert len(agent.messages) == 4
    assert agent.messages[2]["role"] == "tool"
    tool_output = json.loads(agent.messages[2]["content"])
    assert tool_output["data"]["lemmas"] == ["кот", "бежать"]
