# Answer quality

**Not measured yet.** There are no numbers here because the evaluation has not been run
with a real AI model. The command below replaces this page with the results.

```bash
docker compose up -d --wait db
cd backend
uv run python -m evals --report
```

It needs `GEMINI_API_KEY` in `.env`. A free key works. The run sends 10 requests a minute,
which `--rpm` changes. If a daily limit stops it, run the same command later and it
continues where it ended.

## What it measures

44 questions about four documents, in English and Arabic. The documents answer 32 of them.
The other 12 have no answer, and SpecSage should say so.

| Measure | Question it answers |
| --- | --- |
| Retrieval hit rate | Did the right page reach the model that writes the answer? |
| Expected facts | Does the answer say the right thing? |
| Citation correctness | Do the citations point to a page that holds the answer? |
| Language | Is the answer in the language of the question? |
| Correct refusals | Does it say "not found" when there is no answer? |

Fixed rules do the scoring, not another AI. The questions are in
`backend/evals/questions.json`. Tests check that every expected page really holds its answer.
