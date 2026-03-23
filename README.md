# 📋 Discord To-Do Bot — Setup Guide

## Requirements
- Python 3.10+
- A Discord Bot Token

---

## 1. Create your Discord Bot

1. Go to https://discord.com/developers/applications
2. Click **New Application** → give it a name → **Create**
3. Go to **Bot** in the left sidebar → click **Add Bot**
4. Under **Token**, click **Reset Token** and copy it — you'll need it shortly
5. Scroll down to **Privileged Gateway Intents** — no extras needed for this bot
6. Go to **OAuth2 → URL Generator**:
   - Scopes: ✅ `bot`, ✅ `applications.commands`
   - Bot Permissions: ✅ `Send Messages`, ✅ `Embed Links`
7. Copy the generated URL, open it in your browser, and invite the bot to your server

---

## 2. Install dependencies

```bash
pip install -r requirements.txt
```

---

## 3. Set your bot token

**Linux / macOS:**
```bash
export DISCORD_TOKEN="your_token_here"
```

**Windows (Command Prompt):**
```cmd
set DISCORD_TOKEN=your_token_here
```

**Windows (PowerShell):**
```powershell
$env:DISCORD_TOKEN="your_token_here"
```

Alternatively, create a `.env` file and load it with `python-dotenv`.

---

## 4. Run the bot

```bash
python bot.py
```

You should see:
```
✅ Logged in as YourBot#1234 (123456789)
📋 Synced 1 slash command(s)
```

> **Note:** Slash commands may take up to 1 hour to appear globally. For instant updates during testing, register commands to a specific guild (see discord.py docs).

---

## Commands

| Command | Description |
|---|---|
| `/todo list` | Show all tasks with subtask progress |
| `/todo add <title> [priority] [tags]` | Add a task (priority: low/medium/high) |
| `/todo subtask <parent_id> <title>` | Add a subtask — blocks parent until done |
| `/todo done <id>` | Mark a task or subtask as complete |
| `/todo remove <id>` | Permanently delete a task or subtask |
| `/todo edit <id> [title] [priority] [tags]` | Edit a task's details |
| `/todo help` | Show command reference |

---

## How subtasks work

- A parent task **cannot** be marked done if it has incomplete subtasks
- Completing all subtasks unlocks the parent for completion
- Subtasks are shown indented under their parent in `/todo list`

---

## Data storage

Tasks are stored in `tasks.json` in the same folder as `bot.py`, organized by server ID. Back this file up to preserve your data.
