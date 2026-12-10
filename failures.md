# Triage failure modes

| Condition | Handling |
| --- | --- |
| JSON wrapped in Markdown | Strip surrounding JSON or bare code fences before parsing. |
| Broken JSON, missing fields, unexpected fields, wrong types, or an incomplete response | Try one repair with the schema, original output, validation error, and relevant customer context if the budget permits. |
| No budget for repair, invalid repair, or failed repair request | Emit a validated zero-confidence result and flag it for human review. Continue processing later messages. |
| Timeout or connection failure on classification | Retry within the per-message budget. If classification still fails, report the API failure and keep the prior history. |
| Authentication, quota, or request failure on classification | Surface the API error class without including credentials or request content. |
| Summarization fails or runs out of budget | Keep the ten most recent complete turns and use a bounded local summary of older customer excerpts. |
| Cache entry expires or fails schema validation | Treat it as a miss and classify again. |
| Token usage is missing | Keep the operation and model in the CSV with blank token and price fields. Evaluation withholds cost savings when usage is incomplete. |
| Another process updates the same customer during an API call | Reject the stale write and ask the operator to retry the message. |
