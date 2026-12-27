# Connecting AI assistants

SpecSage includes an MCP server. MCP (Model Context Protocol) is a common way for AI
assistants to use other programs, so an assistant such as Claude can look things up in
your documents while you work with it.

| Tool | What it does |
| --- | --- |
| `ask_documents` | Answers a question, with citations to the exact page |
| `search_documents` | Returns the exact text of matching passages |
| `list_documents` | Lists documents and whether they are ready |

All three only read. There is no tool to upload, change or delete anything. The server
uses an ordinary SpecSage API key, so it sees one workspace and shares its question
limits. Questions asked through it count in the dashboard.

## Set it up

You need SpecSage running with `docker compose up`, and an API key from Settings. Add this
to your assistant's MCP configuration. In Claude Desktop that file opens from Settings >
Developer > Edit Config.

```json
{
  "mcpServers": {
    "specsage": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i", "--network", "specsage_default",
        "-e", "SPECSAGE_API_KEY", "-e", "SPECSAGE_URL=http://api:8000",
        "specsage-backend", "python", "-m", "mcp_server"
      ],
      "env": {"SPECSAGE_API_KEY": "specsage_..."}
    }
  }
}
```

Restart the assistant, then ask it something like "What does our policy say about annual
leave?"

For a SpecSage on another server, remove `"--network", "specsage_default"` and set
`SPECSAGE_URL` to its `https://` address.

Without Docker, run it from the `backend` folder with `SPECSAGE_API_KEY` set. The address
defaults to `http://localhost:8000`:

```bash
uv run python -m mcp_server
```

## Good to know

- **Privacy.** Answers and passages go to the company behind your assistant. Connect only
  assistants that may see these documents.
- **The key is a password.** Do not commit the configuration file. Give each assistant its
  own key, so that you can revoke one without the others.
- **Text in documents can try to instruct the assistant.** The server tells assistants to
  treat it as information only, but cannot force them to.
- The server runs on the same computer as the assistant. Connecting to it over the web is
  not supported.
