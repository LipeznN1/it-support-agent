# IT Support Agent

Chat assistant for IT teams that runs on a **local AI model**. It answers questions by looking up the company's IP spreadsheet, OCS Inventory and an internal knowledge base. With Ollama running locally, no data is sent to external AI services.

![Chat with fictional data](docs/chat.png)

## Features

- Finds the IP, user or department of a computer, and suggests free IPs in a range
- Shows hardware, installed software and inactive computers from OCS Inventory
- Answers procedures and common issues from a knowledge base written in Markdown
- Learns through the chat: "remember that the support extension is 2010"
- Records how an issue was solved, for the next time it happens
- Tests devices with ping and DNS lookup
- Shows every lookup made for each answer, so it can be checked
- OpenAI-compatible API, for use in Open WebUI

## How it works

```
Browser ── app.py ── agent.py ── Ollama (local model)
                        │
                        └── tools/ ── spreadsheets (.xlsx, .csv)
                                   ├─ OCS Inventory (MySQL, read-only)
                                   ├─ knowledge base (.md, .txt)
                                   └─ ping and DNS
```

1. The question goes to the model together with the rules (`rules.md`), the most relevant knowledge base excerpts and the list of available tools.
2. The model asks for a tool, such as `search_ip_spreadsheet`.
3. The agent runs it and returns the result to the model, up to 6 rounds per question.
4. The model writes the answer from the data found.

The model is not trained with company data. The knowledge base is searched on each question (BM25), so an edited file is used right away.

## Requirements

- Windows 10 or 11 with Python 3.10 or later
- [Ollama](https://ollama.com), with a model that supports tools (default: `qwen2.5:7b`)
- About 6 GB of free disk space; a GPU with 8 GB is recommended

## Installation

1. Download the repository and run `Install.bat`. It creates the Python environment, copies `config.example.ini` to `config.ini` and downloads the model.
2. Run `Start-Agent.bat`. The chat opens at http://127.0.0.1:8090.

The repository includes a fictional spreadsheet and knowledge base, so it can be tried right away.

## Configuration

Edit `config.ini` and restart the agent:

| Section | Purpose |
|---|---|
| `[ai]` | Model, Ollama address, context size |
| `[server]` | Address and port |
| `[spreadsheets]` | Files or folders with the IP spreadsheets; network paths are accepted |
| `[ocs]` | OCS Inventory database, with a read-only user |
| `[knowledge]` | Knowledge base folder |

Before using real data, delete the files starting with `EXAMPLE`. Spreadsheets can have any columns: the first row with two or more filled cells is used as the header.

## Knowledge base

Add `.md` or `.txt` files to the `knowledge` folder, with one subject per heading. For issues, follow `knowledge/issues/_TEMPLATE.md`. Behavior and style are set in `rules.md`.

## Adding a tool

Write a function in the `tools` folder and import the file in `load_all()`:

```python
@tool("Returns the phone extension of a department.", department="Department name")
def department_extension(department: str) -> str:
    return "Extension 2010"
```

The model decides when to use it from the description.

## Open WebUI

Add an OpenAI connection with the URL `http://127.0.0.1:8090/v1` and any key. The model appears as `it-support-agent`.

## Tests

```bash
python -m unittest discover tests
```

## Security

- The tools only read data. The only files written are the knowledge base notes.
- OCS queries use parameters, a read-only session and a fixed list of grouping columns. No SQL comes from the model.
- Notes that mention passwords are refused.
- `config.ini`, real spreadsheets and knowledge base files are not versioned.
- **There is no login.** By default only the local computer has access. If `host` is changed to `0.0.0.0`, restrict the port in the firewall to the IT network.
- Answers come from a language model and can be wrong. Check the lookup shown above the answer before acting on it.
