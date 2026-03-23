import discord
from discord.ext import commands
from discord import app_commands
import json
import os
from typing import Optional

# ── Storage ──────────────────────────────────────────────────────────────────
DATA_FILE = "tasks.json"

def load_data() -> dict:
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    return {}

def save_data(data: dict):
    with open(DATA_FILE, "w") as f:
        json.dump(data, f, indent=2)

def get_guild_tasks(guild_id: int) -> list:
    data = load_data()
    return data.get(str(guild_id), [])

def save_guild_tasks(guild_id: int, tasks: list):
    data = load_data()
    data[str(guild_id)] = tasks
    save_data(data)

def next_id(tasks: list) -> int:
    return max((t["id"] for t in tasks), default=0) + 1

def find_task(tasks: list, task_id: int) -> Optional[dict]:
    return next((t for t in tasks if t["id"] == task_id), None)

# ── Bot Setup ─────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"✅ Logged in as {bot.user} ({bot.user.id})")
    try:
        synced = await bot.tree.sync()
        print(f"📋 Synced {len(synced)} slash command(s)")
    except Exception as e:
        print(f"❌ Sync error: {e}")

# ── Helpers ───────────────────────────────────────────────────────────────────
PRIORITY_COLORS = {
    "low":    0x57f287,   # green
    "medium": 0xfee75c,   # yellow
    "high":   0xed4245,   # red
}
PRIORITY_EMOJI = {"low": "🟢", "medium": "🟡", "high": "🔴"}

def build_list_embed(tasks: list, guild_name: str) -> discord.Embed:
    embed = discord.Embed(
        title=f"📋 {guild_name} — To-Do List",
        color=0x5865f2
    )
    if not tasks:
        embed.description = "*No tasks yet! Use `/todo add` to create one.*"
        return embed

    # Group: incomplete root tasks first, then done
    def render_task(t: dict, indent: str = "") -> str:
        status = "✅" if t["done"] else "⬜"
        pri = PRIORITY_EMOJI.get(t.get("priority", "medium"), "🟡")
        tags = f" `{'` `'.join(t['tags'])}`" if t.get("tags") else ""
        line = f"{indent}{status} **#{t['id']}** {pri} {t['title']}{tags}"

        subtasks = t.get("subtasks", [])
        if subtasks:
            total = len(subtasks)
            done_count = sum(1 for s in subtasks if s["done"])
            line += f" *(subtasks: {done_count}/{total})*"
        return line

    lines = []
    for t in tasks:
        if t.get("parent_id") is not None:
            continue   # subtasks rendered inline
        lines.append(render_task(t))
        for st in t.get("subtasks", []):
            st_line = render_task(st, indent="　└ ")
            lines.append(st_line)

    embed.description = "\n".join(lines)
    embed.set_footer(text="Use /todo help to see all commands")
    return embed

# ── Role Check ───────────────────────────────────────────────────────────────
MOD_ROLE_NAME = "Mod"

def has_mod_role(interaction: discord.Interaction) -> bool:
    role_names = [r.name for r in interaction.user.roles]
    return MOD_ROLE_NAME in role_names

async def check_mod(interaction: discord.Interaction) -> bool:
    if not has_mod_role(interaction):
        await interaction.response.send_message(
            f"❌ You need the **{MOD_ROLE_NAME}** role to use this command.",
            ephemeral=True
        )
        return False
    return True

# ── Commands ──────────────────────────────────────────────────────────────────
todo = app_commands.Group(name="todo", description="Manage the server to-do list")

@todo.command(name="list", description="Show all tasks")
async def todo_list(interaction: discord.Interaction):
    if not await check_mod(interaction): return
    tasks = get_guild_tasks(interaction.guild_id)
    embed = build_list_embed(tasks, interaction.guild.name)
    await interaction.response.send_message(embed=embed)


@todo.command(name="add", description="Add a new task")
@app_commands.describe(
    title="Task title",
    priority="Priority level (default: medium)",
    tags="Comma-separated tags, e.g. work,urgent"
)
@app_commands.choices(priority=[
    app_commands.Choice(name="🟢 Low", value="low"),
    app_commands.Choice(name="🟡 Medium", value="medium"),
    app_commands.Choice(name="🔴 High", value="high"),
])
async def todo_add(
    interaction: discord.Interaction,
    title: str,
    priority: app_commands.Choice[str] = None,
    tags: str = ""
):
    if not await check_mod(interaction): return
    tasks = get_guild_tasks(interaction.guild_id)
    pri = priority.value if priority else "medium"
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    task = {
        "id": next_id(tasks),
        "title": title,
        "done": False,
        "priority": pri,
        "tags": tag_list,
        "subtasks": [],
        "parent_id": None,
        "added_by": str(interaction.user),
    }
    tasks.append(task)
    save_guild_tasks(interaction.guild_id, tasks)

    embed = discord.Embed(
        title="✅ Task Added",
        description=f"**#{task['id']}** — {title}",
        color=PRIORITY_COLORS[pri]
    )
    embed.add_field(name="Priority", value=f"{PRIORITY_EMOJI[pri]} {pri.capitalize()}", inline=True)
    if tag_list:
        embed.add_field(name="Tags", value=" ".join(f"`{t}`" for t in tag_list), inline=True)
    await interaction.response.send_message(embed=embed)


@todo.command(name="subtask", description="Add a subtask to an existing task")
@app_commands.describe(
    parent_id="ID of the parent task",
    title="Subtask title"
)
async def todo_subtask(interaction: discord.Interaction, parent_id: int, title: str):
    if not await check_mod(interaction): return
    tasks = get_guild_tasks(interaction.guild_id)
    parent = find_task(tasks, parent_id)

    if not parent:
        await interaction.response.send_message(f"❌ No task with ID **#{parent_id}** found.", ephemeral=True)
        return
    if parent.get("parent_id") is not None:
        await interaction.response.send_message("❌ You can't add a subtask to a subtask.", ephemeral=True)
        return

    subtask_id = next_id(tasks + parent.get("subtasks", []))
    subtask = {
        "id": subtask_id,
        "title": title,
        "done": False,
        "parent_id": parent_id,
        "added_by": str(interaction.user),
    }
    parent.setdefault("subtasks", []).append(subtask)
    save_guild_tasks(interaction.guild_id, tasks)

    embed = discord.Embed(
        title="🔗 Subtask Added",
        description=f"**#{subtask_id}** — {title}\n↳ under **#{parent_id}** — {parent['title']}",
        color=0x5865f2
    )
    await interaction.response.send_message(embed=embed)


@todo.command(name="done", description="Mark a task (or subtask) as completed")
@app_commands.describe(task_id="ID of the task to mark as done")
async def todo_done(interaction: discord.Interaction, task_id: int):
    if not await check_mod(interaction): return
    tasks = get_guild_tasks(interaction.guild_id)

    # Search root tasks and subtasks
    target = find_task(tasks, task_id)
    if not target:
        for t in tasks:
            target = find_task(t.get("subtasks", []), task_id)
            if target:
                break

    if not target:
        await interaction.response.send_message(f"❌ No task with ID **#{task_id}** found.", ephemeral=True)
        return

    # Check subtasks are all done before allowing parent completion
    if target.get("subtasks"):
        pending = [s for s in target["subtasks"] if not s["done"]]
        if pending:
            pending_list = ", ".join(f"#{s['id']}" for s in pending)
            await interaction.response.send_message(
                f"⚠️ Can't complete **#{task_id}** yet — pending subtasks: {pending_list}",
                ephemeral=True
            )
            return

    target["done"] = True
    save_guild_tasks(interaction.guild_id, tasks)

    embed = discord.Embed(
        title="🎉 Task Completed!",
        description=f"**#{task_id}** — {target['title']}",
        color=0x57f287
    )
    await interaction.response.send_message(embed=embed)


@todo.command(name="remove", description="Remove a task or subtask permanently")
@app_commands.describe(task_id="ID of the task to remove")
async def todo_remove(interaction: discord.Interaction, task_id: int):
    if not await check_mod(interaction): return
    tasks = get_guild_tasks(interaction.guild_id)

    # Try root task
    root = find_task(tasks, task_id)
    if root:
        tasks.remove(root)
        save_guild_tasks(interaction.guild_id, tasks)
        await interaction.response.send_message(
            embed=discord.Embed(
                title="🗑️ Task Removed",
                description=f"**#{task_id}** — {root['title']}",
                color=0xed4245
            )
        )
        return

    # Try subtask
    for t in tasks:
        sub = find_task(t.get("subtasks", []), task_id)
        if sub:
            t["subtasks"].remove(sub)
            save_guild_tasks(interaction.guild_id, tasks)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="🗑️ Subtask Removed",
                    description=f"**#{task_id}** — {sub['title']}\n↳ from **#{t['id']}** — {t['title']}",
                    color=0xed4245
                )
            )
            return

    await interaction.response.send_message(f"❌ No task with ID **#{task_id}** found.", ephemeral=True)


@todo.command(name="edit", description="Edit a task's title, priority, or tags")
@app_commands.describe(
    task_id="ID of the task to edit",
    title="New title (leave blank to keep current)",
    priority="New priority (leave blank to keep current)",
    tags="New tags, comma-separated (leave blank to keep current)"
)
@app_commands.choices(priority=[
    app_commands.Choice(name="🟢 Low", value="low"),
    app_commands.Choice(name="🟡 Medium", value="medium"),
    app_commands.Choice(name="🔴 High", value="high"),
])
async def todo_edit(
    interaction: discord.Interaction,
    task_id: int,
    title: str = None,
    priority: app_commands.Choice[str] = None,
    tags: str = None
):
    if not await check_mod(interaction): return
    tasks = get_guild_tasks(interaction.guild_id)
    target = find_task(tasks, task_id)
    if not target:
        await interaction.response.send_message(f"❌ No task with ID **#{task_id}** found.", ephemeral=True)
        return

    if title:
        target["title"] = title
    if priority:
        target["priority"] = priority.value
    if tags is not None:
        target["tags"] = [t.strip() for t in tags.split(",") if t.strip()]

    save_guild_tasks(interaction.guild_id, tasks)

    pri = target.get("priority", "medium")
    embed = discord.Embed(
        title="✏️ Task Updated",
        description=f"**#{task_id}** — {target['title']}",
        color=PRIORITY_COLORS.get(pri, 0x5865f2)
    )
    embed.add_field(name="Priority", value=f"{PRIORITY_EMOJI[pri]} {pri.capitalize()}", inline=True)
    if target.get("tags"):
        embed.add_field(name="Tags", value=" ".join(f"`{t}`" for t in target["tags"]), inline=True)
    await interaction.response.send_message(embed=embed)


@todo.command(name="help", description="Show all available commands")
async def todo_help(interaction: discord.Interaction):
    embed = discord.Embed(title="📋 To-Do Bot — Commands", color=0x5865f2)
    cmds = [
        ("/todo list", "Show all tasks and subtasks"),
        ("/todo add <title> [priority] [tags]", "Add a new task"),
        ("/todo subtask <parent_id> <title>", "Add a subtask (blocks parent until done)"),
        ("/todo done <id>", "Mark a task or subtask as done"),
        ("/todo remove <id>", "Delete a task or subtask"),
        ("/todo edit <id> [title] [priority] [tags]", "Edit an existing task"),
    ]
    for name, value in cmds:
        embed.add_field(name=f"`{name}`", value=value, inline=False)
    embed.set_footer(text="Tasks are shared across the whole server.")
    await interaction.response.send_message(embed=embed, ephemeral=True)


# Register group and run
bot.tree.add_command(todo)

if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise ValueError("Set the DISCORD_TOKEN environment variable!")
    bot.run(token)
