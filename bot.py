import discord
from discord.ext import commands
from discord import app_commands
import json
import os
from typing import Optional

# ── Storage ───────────────────────────────────────────────────────────────────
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

# ── Role Check ────────────────────────────────────────────────────────────────
MOD_ROLE_NAME = "Mod"

def has_mod_role(user: discord.Member) -> bool:
    return any(r.name == MOD_ROLE_NAME for r in user.roles)

# ── Helpers ───────────────────────────────────────────────────────────────────
PRIORITY_EMOJI = {"low": "🟢", "medium": "🟡", "high": "🔴"}

def build_embed(tasks: list, guild_name: str) -> discord.Embed:
    embed = discord.Embed(title=f"📋 {guild_name} — To-Do List", color=0x5865f2)
    if not tasks:
        embed.description = "*No tasks yet! Click **➕ Add Task** to create one.*"
        return embed

    lines = []
    for t in tasks:
        if t.get("parent_id") is not None:
            continue
        status = "✅" if t["done"] else "⬜"
        pri = PRIORITY_EMOJI.get(t.get("priority", "medium"), "🟡")
        tags = f" `{'` `'.join(t['tags'])}`" if t.get("tags") else ""
        subtasks = t.get("subtasks", [])
        sub_info = f" *(subtasks: {sum(1 for s in subtasks if s['done'])}/{len(subtasks)})*" if subtasks else ""
        lines.append(f"{status} **#{t['id']}** {pri} {t['title']}{tags}{sub_info}")
        for st in subtasks:
            st_status = "✅" if st["done"] else "⬜"
            lines.append(f"　└ {st_status} **#{st['id']}** {st['title']}")

    embed.description = "\n".join(lines)
    embed.set_footer(text="Use the buttons below to manage tasks")
    return embed

# ── Modals ────────────────────────────────────────────────────────────────────
class AddTaskModal(discord.ui.Modal, title="Add a New Task"):
    task_title = discord.ui.TextInput(label="Task Title", placeholder="e.g. Write meeting notes", max_length=100)
    priority = discord.ui.TextInput(label="Priority (low / medium / high)", placeholder="medium", default="medium", max_length=6)
    tags = discord.ui.TextInput(label="Tags (comma-separated, optional)", placeholder="e.g. work, urgent", required=False)

    def __init__(self, message: discord.Message):
        super().__init__()
        self.message = message

    async def on_submit(self, interaction: discord.Interaction):
        pri = self.priority.value.strip().lower()
        if pri not in ("low", "medium", "high"):
            pri = "medium"
        tag_list = [t.strip() for t in self.tags.value.split(",") if t.strip()] if self.tags.value else []

        tasks = get_guild_tasks(interaction.guild_id)
        task = {
            "id": next_id(tasks),
            "title": self.task_title.value.strip(),
            "done": False,
            "priority": pri,
            "tags": tag_list,
            "subtasks": [],
            "parent_id": None,
            "added_by": str(interaction.user),
        }
        tasks.append(task)
        save_guild_tasks(interaction.guild_id, tasks)

        embed = build_embed(tasks, interaction.guild.name)
        view = TodoView(interaction.guild_id)
        await self.message.edit(embed=embed, view=view)
        await interaction.response.send_message(f"✅ Task **#{task['id']}** added!", ephemeral=True)


class AddSubtaskModal(discord.ui.Modal, title="Add a Subtask"):
    parent_id = discord.ui.TextInput(label="Parent Task ID", placeholder="e.g. 1")
    subtask_title = discord.ui.TextInput(label="Subtask Title", placeholder="e.g. Draft outline", max_length=100)

    def __init__(self, message: discord.Message):
        super().__init__()
        self.message = message

    async def on_submit(self, interaction: discord.Interaction):
        try:
            pid = int(self.parent_id.value.strip())
        except ValueError:
            await interaction.response.send_message("❌ Parent ID must be a number.", ephemeral=True)
            return

        tasks = get_guild_tasks(interaction.guild_id)
        parent = find_task(tasks, pid)
        if not parent:
            await interaction.response.send_message(f"❌ No task with ID **#{pid}** found.", ephemeral=True)
            return
        if parent.get("parent_id") is not None:
            await interaction.response.send_message("❌ You can't add a subtask to a subtask.", ephemeral=True)
            return

        all_ids = tasks + parent.get("subtasks", [])
        subtask = {
            "id": next_id(all_ids),
            "title": self.subtask_title.value.strip(),
            "done": False,
            "parent_id": pid,
            "added_by": str(interaction.user),
        }
        parent.setdefault("subtasks", []).append(subtask)
        save_guild_tasks(interaction.guild_id, tasks)

        embed = build_embed(tasks, interaction.guild.name)
        view = TodoView(interaction.guild_id)
        await self.message.edit(embed=embed, view=view)
        await interaction.response.send_message(f"🔗 Subtask **#{subtask['id']}** added under **#{pid}**!", ephemeral=True)


class RemoveTaskModal(discord.ui.Modal, title="Remove a Task"):
    task_id = discord.ui.TextInput(label="Task ID to Remove", placeholder="e.g. 3")

    def __init__(self, message: discord.Message):
        super().__init__()
        self.message = message

    async def on_submit(self, interaction: discord.Interaction):
        try:
            tid = int(self.task_id.value.strip())
        except ValueError:
            await interaction.response.send_message("❌ ID must be a number.", ephemeral=True)
            return

        tasks = get_guild_tasks(interaction.guild_id)

        root = find_task(tasks, tid)
        if root:
            tasks.remove(root)
            save_guild_tasks(interaction.guild_id, tasks)
            embed = build_embed(tasks, interaction.guild.name)
            view = TodoView(interaction.guild_id)
            await self.message.edit(embed=embed, view=view)
            await interaction.response.send_message(f"🗑️ Task **#{tid}** removed.", ephemeral=True)
            return

        for t in tasks:
            sub = find_task(t.get("subtasks", []), tid)
            if sub:
                t["subtasks"].remove(sub)
                save_guild_tasks(interaction.guild_id, tasks)
                embed = build_embed(tasks, interaction.guild.name)
                view = TodoView(interaction.guild_id)
                await self.message.edit(embed=embed, view=view)
                await interaction.response.send_message(f"🗑️ Subtask **#{tid}** removed.", ephemeral=True)
                return

        await interaction.response.send_message(f"❌ No task with ID **#{tid}** found.", ephemeral=True)


class DoneTaskModal(discord.ui.Modal, title="Mark Task as Done"):
    task_id = discord.ui.TextInput(label="Task ID to Complete", placeholder="e.g. 2")

    def __init__(self, message: discord.Message):
        super().__init__()
        self.message = message

    async def on_submit(self, interaction: discord.Interaction):
        try:
            tid = int(self.task_id.value.strip())
        except ValueError:
            await interaction.response.send_message("❌ ID must be a number.", ephemeral=True)
            return

        tasks = get_guild_tasks(interaction.guild_id)

        target = find_task(tasks, tid)
        if not target:
            for t in tasks:
                target = find_task(t.get("subtasks", []), tid)
                if target:
                    break

        if not target:
            await interaction.response.send_message(f"❌ No task with ID **#{tid}** found.", ephemeral=True)
            return

        if target.get("subtasks"):
            pending = [s for s in target["subtasks"] if not s["done"]]
            if pending:
                pending_list = ", ".join(f"#{s['id']}" for s in pending)
                await interaction.response.send_message(
                    f"⚠️ Complete subtasks first: {pending_list}", ephemeral=True
                )
                return

        target["done"] = True
        save_guild_tasks(interaction.guild_id, tasks)

        embed = build_embed(tasks, interaction.guild.name)
        view = TodoView(interaction.guild_id)
        await self.message.edit(embed=embed, view=view)
        await interaction.response.send_message(f"🎉 Task **#{tid}** marked as done!", ephemeral=True)


class EditTaskModal(discord.ui.Modal, title="Edit a Task"):
    task_id = discord.ui.TextInput(label="Task ID to Edit", placeholder="e.g. 1")
    new_title = discord.ui.TextInput(label="New Title (leave blank to keep)", required=False, max_length=100)
    new_priority = discord.ui.TextInput(label="New Priority (low/medium/high)", required=False, max_length=6)
    new_tags = discord.ui.TextInput(label="New Tags (comma-separated)", required=False)

    def __init__(self, message: discord.Message):
        super().__init__()
        self.message = message

    async def on_submit(self, interaction: discord.Interaction):
        try:
            tid = int(self.task_id.value.strip())
        except ValueError:
            await interaction.response.send_message("❌ ID must be a number.", ephemeral=True)
            return

        tasks = get_guild_tasks(interaction.guild_id)
        target = find_task(tasks, tid)
        if not target:
            await interaction.response.send_message(f"❌ No task with ID **#{tid}** found.", ephemeral=True)
            return

        if self.new_title.value.strip():
            target["title"] = self.new_title.value.strip()
        if self.new_priority.value.strip().lower() in ("low", "medium", "high"):
            target["priority"] = self.new_priority.value.strip().lower()
        if self.new_tags.value.strip():
            target["tags"] = [t.strip() for t in self.new_tags.value.split(",") if t.strip()]

        save_guild_tasks(interaction.guild_id, tasks)

        embed = build_embed(tasks, interaction.guild.name)
        view = TodoView(interaction.guild_id)
        await self.message.edit(embed=embed, view=view)
        await interaction.response.send_message(f"✏️ Task **#{tid}** updated!", ephemeral=True)


# ── Persistent View with Buttons ──────────────────────────────────────────────
class TodoView(discord.ui.View):
    def __init__(self, guild_id: int):
        super().__init__(timeout=None)
        self.guild_id = guild_id

    def check_mod(self, interaction: discord.Interaction) -> bool:
        return has_mod_role(interaction.user)

    @discord.ui.button(label="➕ Add Task", style=discord.ButtonStyle.primary, custom_id="todo:add")
    async def add_task(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.check_mod(interaction):
            await interaction.response.send_message("❌ You need the **Mod** role.", ephemeral=True)
            return
        await interaction.response.send_modal(AddTaskModal(interaction.message))

    @discord.ui.button(label="🔗 Add Subtask", style=discord.ButtonStyle.secondary, custom_id="todo:subtask")
    async def add_subtask(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.check_mod(interaction):
            await interaction.response.send_message("❌ You need the **Mod** role.", ephemeral=True)
            return
        await interaction.response.send_modal(AddSubtaskModal(interaction.message))

    @discord.ui.button(label="✅ Mark Done", style=discord.ButtonStyle.success, custom_id="todo:done")
    async def mark_done(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.check_mod(interaction):
            await interaction.response.send_message("❌ You need the **Mod** role.", ephemeral=True)
            return
        await interaction.response.send_modal(DoneTaskModal(interaction.message))

    @discord.ui.button(label="✏️ Edit", style=discord.ButtonStyle.secondary, custom_id="todo:edit")
    async def edit_task(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.check_mod(interaction):
            await interaction.response.send_message("❌ You need the **Mod** role.", ephemeral=True)
            return
        await interaction.response.send_modal(EditTaskModal(interaction.message))

    @discord.ui.button(label="🗑️ Remove", style=discord.ButtonStyle.danger, custom_id="todo:remove")
    async def remove_task(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.check_mod(interaction):
            await interaction.response.send_message("❌ You need the **Mod** role.", ephemeral=True)
            return
        await interaction.response.send_modal(RemoveTaskModal(interaction.message))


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

@bot.tree.command(name="todo", description="Open the to-do board")
async def todo(interaction: discord.Interaction):
    if not has_mod_role(interaction.user):
        await interaction.response.send_message("❌ You need the **Mod** role.", ephemeral=True)
        return
    tasks = get_guild_tasks(interaction.guild_id)
    embed = build_embed(tasks, interaction.guild.name)
    view = TodoView(interaction.guild_id)
    await interaction.response.send_message(embed=embed, view=view)

if __name__ == "__main__":
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise ValueError("Set the DISCORD_TOKEN environment variable!")
    bot.run(token)
