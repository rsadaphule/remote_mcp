from fastmcp import FastMCP
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import json
import uuid
from datetime import datetime, date
from pathlib import Path
import asyncio

# Data models
class Task(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    completed: bool = False
    priority: str = "medium"  # low, medium, high
    due_date: Optional[str] = None
    created_at: str
    updated_at: str

# In-memory storage (we'll use JSON file for persistence)
class TaskStorage:
    def __init__(self, file_path: str = "tasks.json"):
        self.file_path = Path(file_path)
        self.tasks: Dict[str, Task] = {}
        self.load_tasks()
    
    def load_tasks(self):
        """Load tasks from JSON file"""
        if self.file_path.exists():
            try:
                with open(self.file_path, 'r') as f:
                    data = json.load(f)
                    self.tasks = {
                        task_id: Task(**task_data) 
                        for task_id, task_data in data.items()
                    }
            except Exception as e:
                print(f"Error loading tasks: {e}")
                self.tasks = {}
    
    def save_tasks(self):
        """Save tasks to JSON file"""
        try:
            with open(self.file_path, 'w') as f:
                data = {
                    task_id: task.model_dump() 
                    for task_id, task in self.tasks.items()
                }
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Error saving tasks: {e}")
    
    def create_task(self, title: str, description: str = None, 
                   priority: str = "medium", due_date: str = None) -> Task:
        task = Task(
            id=str(uuid.uuid4()),
            title=title,
            description=description,
            priority=priority,
            due_date=due_date,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )
        self.tasks[task.id] = task
        self.save_tasks()
        return task
    
    def get_task(self, task_id: str) -> Optional[Task]:
        return self.tasks.get(task_id)
    
    def get_all_tasks(self) -> List[Task]:
        return list(self.tasks.values())
    
    def update_task(self, task_id: str, **updates) -> Optional[Task]:
        if task_id not in self.tasks:
            return None
        
        task = self.tasks[task_id]
        for key, value in updates.items():
            if hasattr(task, key):
                setattr(task, key, value)
        
        task.updated_at = datetime.now().isoformat()
        self.save_tasks()
        return task
    
    def delete_task(self, task_id: str) -> bool:
        if task_id in self.tasks:
            del self.tasks[task_id]
            self.save_tasks()
            return True
        return False

# Initialize storage
storage = TaskStorage()

# Create FastMCP app
mcp = FastMCP("Personal Task Manager")

# RESOURCES: Define what data the AI can access
@mcp.resource("tasks://all")
async def get_all_tasks():
    """Get all tasks as a resource"""
    tasks = storage.get_all_tasks()
    task_list = "\n".join([
        f"• [{task.id[:8]}] {task.title} "
        f"({'✅' if task.completed else '❌'}) "
        f"(Priority: {task.priority})"
        for task in tasks
    ])
    
    return f"""# All Tasks ({len(tasks)} total)

{task_list if task_list else "No tasks found."}

## Summary
- Total tasks: {len(tasks)}
- Completed: {len([t for t in tasks if t.completed])}
- Pending: {len([t for t in tasks if not t.completed])}
- High priority: {len([t for t in tasks if t.priority == 'high'])}
"""

@mcp.resource("tasks://today")
async def get_today_tasks():
    """Get today's tasks"""
    today = date.today().isoformat()
    today_tasks = [
        task for task in storage.get_all_tasks() 
        if task.due_date == today
    ]
    
    if not today_tasks:
        return f"# Today's Tasks ({today})\n\nNo tasks due today! 🎉"
    
    task_list = "\n".join([
        f"• {task.title} "
        f"({'✅' if task.completed else '❌'}) "
        f"(Priority: {task.priority})"
        for task in today_tasks
    ])
    
    return f"""# Today's Tasks ({today})

{task_list}

## Today's Summary  
- Tasks due: {len(today_tasks)}
- Completed: {len([t for t in today_tasks if t.completed])}
- Remaining: {len([t for t in today_tasks if not t.completed])}
"""

@mcp.resource("tasks://task/{task_id}")
async def get_single_task(task_id: str):
    """Get details for a specific task"""
    task = storage.get_task(task_id)
    if not task:
        return f"Task {task_id} not found."
    
    return f"""# Task Details

**ID:** {task.id}
**Title:** {task.title}
**Description:** {task.description or "No description"}
**Status:** {'✅ Completed' if task.completed else '❌ Pending'}
**Priority:** {task.priority}
**Due Date:** {task.due_date or "No due date"}
**Created:** {task.created_at}
**Updated:** {task.updated_at}
"""

# TOOLS: Define actions the AI can perform
@mcp.tool()
async def create_task(
    title: str,
    description: str = "",
    priority: str = "medium",
    due_date: str = ""
) -> str:
    """Create a new task
    
    Args:
        title: Task title (required)
        description: Detailed description of the task
        priority: Task priority (low, medium, high)
        due_date: Due date in YYYY-MM-DD format
    """
    try:
        task = storage.create_task(
            title=title,
            description=description or None,
            priority=priority,
            due_date=due_date or None
        )
        return f"✅ Created task: '{task.title}' (ID: {task.id[:8]})"
    except Exception as e:
        return f"❌ Error creating task: {e}"

@mcp.tool()
async def complete_task(task_id: str) -> str:
    """Mark a task as completed
    
    Args:
        task_id: The ID of the task to complete
    """
    task = storage.update_task(task_id, completed=True)
    if task:
        return f"✅ Completed task: '{task.title}'"
    else:
        return f"❌ Task {task_id} not found"

@mcp.tool()
async def update_task(
    task_id: str,
    title: str = "",
    description: str = "",
    priority: str = "",
    due_date: str = ""
) -> str:
    """Update an existing task
    
    Args:
        task_id: The ID of the task to update
        title: New title for the task
        description: New description for the task  
        priority: New priority (low, medium, high)
        due_date: New due date in YYYY-MM-DD format
    """
    updates = {}
    if title:
        updates['title'] = title
    if description:
        updates['description'] = description
    if priority:
        updates['priority'] = priority
    if due_date:
        updates['due_date'] = due_date
    
    if not updates:
        return "❌ No updates provided"
    
    task = storage.update_task(task_id, **updates)
    if task:
        return f"✅ Updated task: '{task.title}'"
    else:
        return f"❌ Task {task_id} not found"

@mcp.tool()
async def delete_task(task_id: str) -> str:
    """Delete a task
    
    Args:
        task_id: The ID of the task to delete
    """
    task = storage.get_task(task_id)
    if task and storage.delete_task(task_id):
        return f"✅ Deleted task: '{task.title}'"
    else:
        return f"❌ Task {task_id} not found"

@mcp.tool()
async def search_tasks(query: str) -> str:
    """Search tasks by title or description
    
    Args:
        query: Search query string
    """
    query = query.lower()
    matching_tasks = [
        task for task in storage.get_all_tasks()
        if query in task.title.lower() or 
           (task.description and query in task.description.lower())
    ]
    
    if not matching_tasks:
        return f"No tasks found matching '{query}'"
    
    results = "\n".join([
        f"• [{task.id[:8]}] {task.title} "
        f"({'✅' if task.completed else '❌'}) "
        f"(Priority: {task.priority})"
        for task in matching_tasks
    ])
    
    return f"Found {len(matching_tasks)} tasks matching '{query}':\n\n{results}"

# PROMPTS: Define reusable AI instruction templates
@mcp.prompt()
async def daily_planning(focus_area: str = "general") -> str:
    """Generate a daily planning prompt
    
    Args:
        focus_area: What to focus on (work, personal, health, etc.)
    """
    today_tasks = await get_today_tasks()
    all_tasks = await get_all_tasks()
    
    return f"""# Daily Planning Session - {date.today()}

Focus Area: {focus_area}

## Current Task Status
{all_tasks}

## Today's Specific Tasks
{today_tasks}

## Please help me:
1. **Prioritize** today's tasks based on importance and urgency
2. **Identify** any missing tasks I should add for {focus_area}
3. **Suggest** a realistic schedule for completing today's tasks
4. **Recommend** which tasks could be delegated or postponed if needed
5. **Create** a motivational plan to stay focused throughout the day

Please provide specific, actionable advice based on my current task list.
"""

@mcp.prompt()
async def weekly_review() -> str:
    """Generate a weekly review prompt"""
    all_tasks = await get_all_tasks()
    
    return f"""# Weekly Review - Week of {date.today()}

## Current Task Status
{all_tasks}

## Please analyze my productivity and help me:

### Accomplishments Review
1. What tasks did I complete this week?
2. What were my biggest wins?
3. Which goals did I make progress on?

### Challenge Analysis  
1. What tasks am I consistently not completing?
2. What patterns do you notice in my incomplete tasks?
3. What might be blocking my progress?

### Planning Ahead
1. What should be my top 3 priorities for next week?
2. Which incomplete tasks should I reschedule, delegate, or eliminate?
3. What new tasks should I add to support my goals?

### Process Improvement
1. How can I better organize my task management?
2. What changes would make me more productive?
3. Are there any tools or techniques you'd recommend?

Please provide specific insights and actionable recommendations based on my task data.
"""

@mcp.prompt()
async def task_breakdown(task_title: str, complexity: str = "medium") -> str:
    """Generate a prompt for breaking down complex tasks
    
    Args:
        task_title: The title of the task to break down
        complexity: How complex the task is (simple, medium, complex)
    """
    return f"""# Task Breakdown Assistant

## Task to Break Down
**Title:** {task_title}
**Complexity Level:** {complexity}

## Please help me break this task into manageable subtasks:

### Analysis
1. What are the main components or phases of this task?
2. What dependencies exist between different parts?
3. What resources or skills will I need?
4. What potential obstacles should I anticipate?

### Breakdown
1. **Create a step-by-step breakdown** with specific, actionable subtasks
2. **Estimate time** required for each subtask  
3. **Identify dependencies** between subtasks
4. **Suggest priority order** for completion
5. **Recommend milestones** to track progress

### Planning
1. How should I schedule these subtasks?
2. What can be done in parallel vs. sequentially?
3. Where should I start for maximum momentum?
4. What's the minimum viable completion (80/20 approach)?

Please provide a detailed breakdown that I can immediately start working with.
"""


if __name__ == "__main__":
    mcp.run()