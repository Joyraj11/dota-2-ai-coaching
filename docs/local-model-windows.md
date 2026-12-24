# Local model on your Windows PC

The next item is chosen by a local AI model on this PC. There is no online API and no API key. If the model is not installed, the dashboard says so. It does not fall back to the old scoring rules.

## Model

| | |
|---|---|
| Runtime | [Ollama](https://ollama.com/download) for Windows |
| Model | `qwen2.5:7b` (Qwen2.5 7B Instruct, Q4_K_M) |
| Model download | 4.7 GB |
| Disk | about 8 GB free: Ollama plus the model, with room to spare |
| Memory | about 6 GB while the model is loaded. 16 GB system RAM is the practical floor beside Dota 2 |
| GPU | optional. A card with 8 GB VRAM is faster. CPU-only works |
| Paid service | none |

Ollama listens on `127.0.0.1:11434`. The coach talks only to that local address.

A lighter model, `qwen2.5:3b` (1.9 GB download, about 4 GB memory), can be used by setting `DOTA_COACH_MODEL=qwen2.5:3b` before starting the coach. The default remains `qwen2.5:7b`.

## Install

1. Install Ollama. In PowerShell:

```powershell
winget install Ollama.Ollama
```

Or download the Windows installer from https://ollama.com/download and run it. No administrator account is required for the per-user install.

2. Close and reopen PowerShell so `ollama` is on PATH. Check:

```powershell
ollama --version
```

3. Pull the model. This is the 4.7 GB download:

```powershell
ollama pull qwen2.5:7b
```

4. Confirm it is listed:

```powershell
ollama list
```

You should see `qwen2.5:7b`. Leave Ollama running. The Windows app starts it after install. If `ollama list` fails, start Ollama from the Start menu and try again.

5. Start the coach from the kit folder as before:

```powershell
.\.venv\Scripts\python.exe -m core
```

Open `http://127.0.0.1:47630/`. The next-item panel should name an item and say it was picked by `qwen2.5:7b`.

## If the model is missing

The dashboard headline reads **Local model is not installed**. Reasons say whether Ollama is not running or the model is not pulled. Install steps are on that panel. Item advice stays off until the model is ready.

## What the model sees

Hero, role, clock, gold, inventory, saved lineup, enemy heroes, entered enemy items, and OpenDota purchase counts for that hero. Those counts are context. The model is not given a hand-written item order.

## Memory beside Dota

Dota 2 and the model share RAM, and a GPU if one is used. If the game stutters, close other apps, or pull `qwen2.5:3b` and set `DOTA_COACH_MODEL=qwen2.5:3b`. The coach still will not call an online API.
