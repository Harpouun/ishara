import json

import pytest
from contract import message_types, validate
from pydantic import ValidationError

from worker.messages import (
    BROWSER_MESSAGE,
    WORKER_MESSAGE,
    BrowserMessage,
    QualityWarning,
    QualityWarningData,
    WorkerMessage,
    encode,
)

ADAPTERS = {"WorkerMessage": WORKER_MESSAGE, "BrowserMessage": BROWSER_MESSAGE}


def dc_examples(examples: dict) -> list[tuple[str, dict]]:
    return [(name, entry) for name, entry in examples.items() if name.startswith("dc.")]


def test_every_contract_message_type_is_modelled():
    for name, union in (("WorkerMessage", WorkerMessage), ("BrowserMessage", BrowserMessage)):
        modelled = {cls.model_fields["type"].default for cls in union.__origin__.__args__}
        assert modelled == message_types(name)


def test_every_dc_example_validates_and_round_trips(examples):
    found = dc_examples(examples)
    assert len(found) == 9
    for name, entry in found:
        validate(entry["schema"], entry["value"])
        model = ADAPTERS[entry["schema"]].validate_python(entry["value"])
        encoded = json.loads(model.model_dump_json(exclude_none=True))
        assert encoded == entry["value"], name
        validate(entry["schema"], encoded)


def test_encoded_worker_messages_match_the_schema(examples):
    for _, entry in dc_examples(examples):
        if entry["schema"] == "WorkerMessage":
            validate(
                "WorkerMessage", json.loads(encode(WORKER_MESSAGE.validate_python(entry["value"])))
            )


def test_quality_warning_without_fps_omits_the_field():
    payload = json.loads(encode(QualityWarning(data=QualityWarningData(reason="no_person"))))
    assert payload == {"v": 1, "type": "quality.warning", "data": {"reason": "no_person"}}
    validate("WorkerMessage", payload)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(v=2),
        lambda m: m.update(extra=True),
        lambda m: m["data"].update(segment_id="x" * 33),
        lambda m: m["data"].update(t=-1),
    ],
)
def test_invalid_worker_messages_are_rejected(examples, mutate):
    message = json.loads(json.dumps(examples["dc.signing.started"]["value"]))
    mutate(message)
    with pytest.raises(ValidationError):
        WORKER_MESSAGE.validate_python(message)


def test_recognition_rejects_bad_gloss_id(examples):
    message = json.loads(json.dumps(examples["dc.recognition.final"]["value"]))
    message["data"]["signs"][0]["gloss_id"] = "Not An Id"
    with pytest.raises(ValidationError):
        WORKER_MESSAGE.validate_python(message)
