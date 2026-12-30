### 3.0.1 Question Tool Rule

**CRITICAL: Never ask questions in plain markdown or plain chat.** Every question to the user must go through a native question/input tool.

- Always attempt the native tool first, in this order:
  1. `AskUserQuestion`
  2. `request_user_input`
- Only fall back to a plain message if the tool call actually fails or throws an error. Do not assume the tool is unavailable — try it first.
- Asking in markdown when a native tool is available is a violation of this rule.
- Exception: the message that asks for testing and the leftovers list are plain messages.
