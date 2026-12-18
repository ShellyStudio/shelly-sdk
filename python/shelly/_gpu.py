import json
import time
from typing import Any, Callable

from shelly._storage import CoreUnavailable, Volume, core_request, snake

POLL_SECONDS = 1.0
GPU_PROBLEMS = {
    "gpu-not-allowed": "the project may not use graphics cards — add gpu = true to [permissions] and let the owner allow it",
    "gpu-volume-not-allowed": "the project may not use this volume",
    "gpu-no-card": "no graphics card is free for projects",
    "gpu-file-not-found": "no such file",
    "gpu-unsupported": "not supported",
    "gpu-bad-request": "wrong options",
    "gpu-timeout": "the task took too long",
    "gpu-model-failed": "the model did not download",
    "gpu-no-model": "no such language model — the owner installs models in the server settings",
    "gpu-llm-failed": "the language model did not answer",
    "gpu-image-failed": "the image did not download or build",
    "gpu-busy": "the project already has 4 graphics card tasks running or waiting",
    "gpu-task-failed": "the task failed"
}


class GpuError(RuntimeError):
    def __init__(self, code: str, reason: str | None) -> None:
        super().__init__(f"gpu: {GPU_PROBLEMS.get(code, 'the task failed')}{f': {reason}' if reason else ''}")
        self.code = code


def _call(operation: str, body: dict[str, Any] | None = None) -> Any:
    payload = None if body is None else json.dumps({key: value for key, value in body.items() if value is not None}).encode("utf-8")
    try:
        status, raw = core_request(f"/__core/gpu/{operation}", "GET" if body is None else "POST", payload, "application/json")
    except CoreUnavailable:
        raise RuntimeError("gpu works only inside Shelly") from None
    try:
        answer = json.loads(raw) if raw else None
    except ValueError:
        answer = None
    if status >= 400:
        code = answer.get("code") if isinstance(answer, dict) else None
        reason = answer.get("reason") if isinstance(answer, dict) else None
        raise GpuError(code or "gpu-task-failed", reason or f"answered {status}")
    return answer


def _source(source: dict[str, Any], name: str) -> dict[str, str]:
    volume = source.get("volume") if isinstance(source, dict) else None
    volume_name = volume.name if isinstance(volume, Volume) else volume
    path = source.get("path") if isinstance(source, dict) else None
    if not isinstance(volume_name, str) or not isinstance(path, str):
        raise TypeError(f"gpu.{name}: give {{\"volume\": ..., \"path\": ...}}")
    return {"volume": volume_name, "path": path}


def _embed_item(item: Any) -> dict[str, str]:
    if isinstance(item, str):
        return {"text": item}
    return _source(item, "embed")


def _wait(task: dict[str, Any], on_progress: Callable[[float], None] | None) -> Any:
    last = None
    while True:
        progress = task.get("progress")
        if on_progress is not None and isinstance(progress, (int, float)) and progress != last:
            last = progress
            on_progress(float(progress))
        if task.get("state") == "done":
            return snake(task.get("result"))
        if task.get("state") == "failed":
            error = task.get("error") or {}
            raise GpuError(error.get("code") or "gpu-task-failed", error.get("message"))
        time.sleep(POLL_SECONDS)
        task = _call(f"jobs/{task['id']}")


class Gpu:
    def cards(self) -> list[dict[str, Any]]:
        return snake(_call("cards"))

    def models(self) -> list[dict[str, Any]]:
        return snake(_call("models"))

    def chat(self, messages: list[dict[str, str]], model: str | None = None, max_tokens: int | None = None, on_token: Callable[[str], None] | None = None) -> str:
        if not isinstance(messages, list):
            raise TypeError("gpu.chat: give a list of {\"role\": ..., \"text\": ...}")
        task = _call("chat", {"messages": messages, "model": model, "maxTokens": max_tokens})
        sent = 0
        while True:
            result = task.get("result") or {}
            text = result.get("text") if isinstance(result.get("text"), str) else ""
            if len(text) > sent:
                if on_token is not None:
                    on_token(text[sent:])
                sent = len(text)
            if task.get("state") == "done":
                return text
            if task.get("state") == "failed":
                error = task.get("error") or {}
                raise GpuError(error.get("code") or "gpu-llm-failed", error.get("message"))
            task = _call(f"jobs/{task['id']}?after={sent}")

    def run(self, image: str, command: list[str], volumes: list[Any] | None = None, card: str | None = None, timeout: str | None = None, on_output: Callable[[str], None] | None = None) -> dict[str, Any]:
        if not isinstance(image, str):
            raise TypeError("gpu.run: give a Docker image, like ghcr.io/owner/tool:1.2")
        if not isinstance(command, list) or not all(isinstance(part, str) for part in command):
            raise TypeError("gpu.run: give the command as a list of strings")
        names = [volume.name if isinstance(volume, Volume) else volume for volume in volumes or []]
        if not all(isinstance(name, str) for name in names):
            raise TypeError("gpu.run: volumes are storage.volume(...) or their names")
        task = _call("run", {"image": image, "command": command, "volumes": names, "card": card, "timeout": timeout})
        sent = 0
        line = ""
        while True:
            result = task.get("result") or {}
            output = result.get("output") if isinstance(result.get("output"), str) else ""
            if len(output) > sent:
                if on_output is not None:
                    parts = (line + output[sent:]).splitlines(keepends=True)
                    line = parts.pop() if parts and not parts[-1].endswith(("\n", "\r")) else ""
                    for part in parts:
                        on_output(part.rstrip("\r\n"))
                sent = len(output)
            if task.get("state") == "done":
                if on_output is not None and line:
                    on_output(line)
                return {"exit_code": result.get("exitCode"), "output": output}
            if task.get("state") == "failed":
                error = task.get("error") or {}
                raise GpuError(error.get("code") or "gpu-task-failed", error.get("message"))
            task = _call(f"jobs/{task['id']}?after={sent}")

    def upscale(self, source: dict[str, Any], scale: int = 2, to: str | None = None, card: str | None = None, cards: str | list[str] | None = None, codec: str | None = None, quality: str | None = None, on_progress: Callable[[float], None] | None = None) -> dict[str, Any]:
        task = _call("upscale", {**_source(source, "upscale"), "scale": scale, "to": to, "card": card, "cards": cards, "codec": codec, "quality": quality})
        return _wait(task, on_progress)

    def transcode(self, source: dict[str, Any], to: str, codec: str = "hevc", height: int | None = None, quality: str = "balanced", card: str | None = None, on_progress: Callable[[float], None] | None = None) -> dict[str, Any]:
        if not isinstance(to, str):
            raise TypeError("gpu.transcode: give to, where to save the video")
        task = _call("transcode", {**_source(source, "transcode"), "to": to, "codec": codec, "height": height, "quality": quality, "card": card})
        return _wait(task, on_progress)

    def transcribe(self, source: dict[str, Any], language: str = "auto", translate_to: str | None = None, subtitles: str | None = None, card: str | None = None, on_progress: Callable[[float], None] | None = None) -> dict[str, Any]:
        task = _call("transcribe", {**_source(source, "transcribe"), "language": language, "translateTo": translate_to, "subtitles": subtitles, "card": card})
        return _wait(task, on_progress)

    def embed(self, value: Any) -> Any:
        is_list = isinstance(value, list)
        task = _call("embed", {"items": [_embed_item(item) for item in (value if is_list else [value])]})
        items = _wait(task, None)["items"]
        if is_list:
            return [item.get("vector") for item in items]
        if not items or not items[0].get("vector"):
            raise GpuError("gpu-unsupported", items[0].get("error") if items else None)
        return items[0]["vector"]

    def similarity(self, left: list[float], right: list[float]) -> float:
        if not isinstance(left, list) or not isinstance(right, list) or len(left) != len(right):
            raise TypeError("gpu.similarity: give two vectors from gpu.embed")
        return sum(a * b for a, b in zip(left, right))


gpu = Gpu()