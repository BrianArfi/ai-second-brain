# agy-bridge local backends detail

Moved out of SKILL.md to keep it under the size limit. Nothing here changed.

- **9router** (`type: openai-compatible`): a local router on `127.0.0.1:20128`. No token: it holds
  the upstream subscription itself, which is what `no_auth: true` means. `--doctor` reports whether
  the daemon is up, because a credential check would call it healthy while every call gets
  connection-refused. It proxies the SAME Antigravity subscription `agy` uses, so it is wired in as
  the LAST bulk-cheap candidate, never ahead of the agy entries. What it adds is no subprocess per
  call, exact token counts where the CLI estimates, and the `bpm/*` models agy cannot reach.

  **Text only.** On 2026-08-21 all seven Gemini models tested through it accepted audio, discarded
  it, and returned invented text with no error. Never route audio through a proxy without proving
  it forwards the audio first -- `meeting-recorder/transcribe.py --verify-providers` is that proof,
  and exists because of this.

- **ollama** (`type: openai-compatible`): local weights on `127.0.0.1:11434/v1`. No token, no cloud,
  no quota. It exists so a weak open model has a job it can actually do: one narrow prompt in, text
  out, no tools.

  **Use the `/v1` path, never `/api/generate`.** The native path returns the model's raw tool-call
  JSON inside the message body. Nothing parses it, so the app prints it as the reply, which is how
  a gpt-oss session ends up showing `{"file_path": ...}` blocks on screen instead of reading a file.
  The `/v1` endpoint returns parsed content and a real `tool_calls` array.

  The daemon is not always on loopback: it may run in WSL, in a container, or on another machine.
  Set `OLLAMA_BASE_URL` rather than editing `models.json`, because the same config is read from all
  three checkouts. `--doctor` and `--setup` report whether it is reachable.

  It is the LAST candidate in `bulk-cheap`, `cross-lineage` and `draft`, and is deliberately absent
  from `reasoning`. A local 120B is what you fall back to when nothing else is reachable, not what
  you lead with, and it never gets the tasks where the reasoning is the deliverable.
