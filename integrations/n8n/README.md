# n8n workflow

[specsage-telegram-alert.json](specsage-telegram-alert.json) lets another system ask
SpecSage a question through n8n. The caller gets the answer with its citations. When
the documents do not hold the answer, your team gets a Telegram message.

```mermaid
flowchart LR
    A[Webhook] --> B[Ask SpecSage] --> C[Return the cited answer] --> D{Found?}
    D -- no --> E[Telegram alert]
    B -- failed --> F[Return the error]
```

## Set it up

1. In n8n, create a workflow and choose **Import from file**.
2. Create three credentials and choose each one in its node:

   | Node | Credential | Value |
   | --- | --- | --- |
   | Question received | Header Auth | A header name such as `X-Webhook-Secret` and a long random value |
   | Ask SpecSage | Bearer Auth | An API key from SpecSage, under Settings |
   | Alert on Telegram | Telegram API | The token that [@BotFather](https://t.me/BotFather) gives your bot |

3. Open the **Settings** node. Set `telegram_chat_id`, and `specsage_url` if needed:

   | Where n8n runs | `specsage_url` |
   | --- | --- |
   | Docker Desktop, same computer as SpecSage | `http://host.docker.internal:8000` |
   | Directly on the same computer | `http://localhost:8000` |
   | Another server | The public `https://` address of SpecSage |

4. Send your bot a message first. Telegram bots cannot start a conversation.
5. Activate the workflow.

The file holds placeholders only. n8n keeps the real values in its own encrypted
credentials.

## Try it

```bash
curl -X POST http://localhost:5678/webhook/specsage-ask \
  -H "X-Webhook-Secret: your-secret" -H "Content-Type: application/json" \
  -d '{"question": "How many days of annual leave do I get?"}'
```

```json
{
  "found": true,
  "answer": "Full-time employees receive 25 days of annual leave per year. [1]",
  "citations": [
    {"number": 1, "document": "policy.pdf", "page": 3, "section": "2. Annual Leave"}
  ]
}
```

| Status | Meaning |
| --- | --- |
| 200 | Answered, or `found` is `false` |
| 403 | The webhook secret is missing or wrong |
| 422 | The question is missing or too long |
| 429 | A question limit was reached |
| 502 | SpecSage could not answer. `error` says why |

## Privacy

The alert sends the text of the question to Telegram. Remove the last node if questions
may be confidential. n8n does not store successful runs of this workflow, but it does
keep failed ones, including the question, so that you can see what went wrong.

Tested with n8n 2.50.20.
