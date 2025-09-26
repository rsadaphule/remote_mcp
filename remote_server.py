# remote-deployment/streamable_mcp_server.py
from fastmcp import FastMCP
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import asyncio
import json
import logging
from typing import AsyncGenerator, Dict, Any
from datetime import datetime
import uuid

# Import our existing task manager components
from task_manager import TaskStorage, Task



# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class StreamableMCPServer:
    def __init__(self):
        self.storage = TaskStorage()
        self.app = FastAPI(title="Streamable MCP Task Manager")
        self.setup_cors()
        self.setup_routes()
        
    def setup_cors(self):
        """Setup CORS for cross-origin requests"""
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],  # In production, specify actual origins
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["*"],
        )
    
    def setup_routes(self):
        """Setup HTTP routes for MCP streamable transport"""
        
        @self.app.post("/mcp")
        async def mcp_endpoint(request: Request):
            """Main MCP endpoint for streamable HTTP transport"""
            try:
                # Read the JSON-RPC request
                body = await request.body()
                if not body:
                    raise HTTPException(status_code=400, detail="Empty request body")
                
                # Parse JSON-RPC request
                try:
                    rpc_request = json.loads(body.decode('utf-8'))
                except json.JSONDecodeError:
                    raise HTTPException(status_code=400, detail="Invalid JSON")
                
                # Process the MCP request
                response = await self.handle_mcp_request(rpc_request)
                
                # Return JSON-RPC response
                return Response(
                    content=json.dumps(response),
                    media_type="application/json",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive"
                    }
                )
                
            except Exception as e:
                logger.error(f"MCP request error: {e}")
                error_response = {
                    "jsonrpc": "2.0",
                    "id": rpc_request.get("id") if 'rpc_request' in locals() else None,
                    "error": {
                        "code": -32603,
                        "message": f"Internal error: {str(e)}"
                    }
                }
                return Response(
                    content=json.dumps(error_response),
                    media_type="application/json",
                    status_code=500
                )
        
        @self.app.get("/health")
        async def health_check():
            """Health check endpoint"""
            return {
                "status": "healthy",
                "timestamp": datetime.now().isoformat(),
                "service": "MCP Task Manager",
                "version": "1.0.0"
            }
        
        @self.app.get("/")
        async def root():
            """Root endpoint with API information"""
            return {
                "service": "Streamable MCP Task Manager",
                "version": "1.0.0",
                "mcp_endpoint": "/mcp",
                "transport": "streamable-http",
                "documentation": "https://docs.mcp.dev",
                "capabilities": {
                    "resources": ["tasks://all", "tasks://today", "tasks://task/{id}"],
                    "tools": ["create_task", "complete_task", "update_task", "delete_task", "search_tasks"],
                    "prompts": ["daily_planning", "weekly_review", "task_breakdown"]
                }
            }
    
    async def handle_mcp_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Handle incoming MCP JSON-RPC request"""
        method = request.get("method")
        params = request.get("params", {})
        request_id = request.get("id")
        
        try:
            if method == "initialize":
                return await self.handle_initialize(request_id, params)
            elif method == "resources/list":
                return await self.handle_list_resources(request_id)
            elif method == "resources/read":
                return await self.handle_read_resource(request_id, params)
            elif method == "tools/list":
                return await self.handle_list_tools(request_id)
            elif method == "tools/call":
                return await self.handle_call_tool(request_id, params)
            elif method == "prompts/list":
                return await self.handle_list_prompts(request_id)
            elif method == "prompts/get":
                return await self.handle_get_prompt(request_id, params)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32601,
                        "message": f"Method not found: {method}"
                    }
                }
        except Exception as e:
            logger.error(f"Error handling {method}: {e}")
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32603,
                    "message": f"Internal error: {str(e)}"
                }
            }
    
    async def handle_initialize(self, request_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle MCP initialize request"""
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "resources": {},
                    "tools": {},
                    "prompts": {}
                },
                "serverInfo": {
                    "name": "Streamable Task Manager",
                    "version": "1.0.0"
                }
            }
        }
    
    async def handle_list_resources(self, request_id: str) -> Dict[str, Any]:
        """Handle resources/list request"""
        resources = [
            {
                "uri": "tasks://all",
                "name": "All Tasks",
                "description": "List of all tasks with summary",
                "mimeType": "text/markdown"
            },
            {
                "uri": "tasks://today", 
                "name": "Today's Tasks",
                "description": "Tasks due today",
                "mimeType": "text/markdown"
            },
            {
                "uri": "tasks://task/{task_id}",
                "name": "Individual Task",
                "description": "Details for a specific task",
                "mimeType": "text/markdown"
            }
        ]
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"resources": resources}
        }
    
    async def handle_read_resource(self, request_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle resources/read request"""
        uri = params.get("uri")
        
        if uri == "tasks://all":
            content = await self.get_all_tasks_content()
        elif uri == "tasks://today":
            content = await self.get_today_tasks_content()
        elif uri.startswith("tasks://task/"):
            task_id = uri.split("/")[-1]
            content = await self.get_task_content(task_id)
        else:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32602,
                    "message": f"Unknown resource URI: {uri}"
                }
            }
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "contents": [
                    {
                        "type": "text",
                        "text": content
                    }
                ]
            }
        }
    
    async def handle_list_tools(self, request_id: str) -> Dict[str, Any]:
        """Handle tools/list request"""
        tools = [
            {
                "name": "create_task",
                "description": "Create a new task",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Task title"},
                        "description": {"type": "string", "description": "Task description"},
                        "priority": {"type": "string", "enum": ["low", "medium", "high"], "default": "medium"},
                        "due_date": {"type": "string", "description": "Due date in YYYY-MM-DD format"}
                    },
                    "required": ["title"]
                }
            },
            {
                "name": "complete_task",
                "description": "Mark a task as completed",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "task_id": {"type": "string", "description": "ID of task to complete"}
                    },
                    "required": ["task_id"]
                }
            },
            {
                "name": "search_tasks",
                "description": "Search tasks by query",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query"}
                    },
                    "required": ["query"]
                }
            }
        ]
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"tools": tools}
        }
    
    async def handle_call_tool(self, request_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle tools/call request"""
        tool_name = params.get("name")
        arguments = params.get("arguments", {})
        
        try:
            if tool_name == "create_task":
                result = await self.create_task(arguments)
            elif tool_name == "complete_task":
                result = await self.complete_task(arguments)
            elif tool_name == "search_tasks":
                result = await self.search_tasks(arguments)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": request_id,
                    "error": {
                        "code": -32601,
                        "message": f"Unknown tool: {tool_name}"
                    }
                }
            
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": result
                        }
                    ]
                }
            }
        except Exception as e:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32603,
                    "message": f"Tool execution error: {str(e)}"
                }
            }
    
    async def handle_list_prompts(self, request_id: str) -> Dict[str, Any]:
        """Handle prompts/list request"""
        prompts = [
            {
                "name": "daily_planning",
                "description": "Generate daily planning prompt with current tasks",
                "arguments": [
                    {
                        "name": "focus_area",
                        "description": "Area to focus on (work, personal, etc.)",
                        "required": False
                    }
                ]
            },
            {
                "name": "weekly_review",
                "description": "Generate weekly review prompt",
                "arguments": []
            }
        ]
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {"prompts": prompts}
        }
    
    async def handle_get_prompt(self, request_id: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle prompts/get request"""
        prompt_name = params.get("name")
        arguments = params.get("arguments", {})
        
        if prompt_name == "daily_planning":
            prompt_text = await self.generate_daily_planning_prompt(arguments)
        elif prompt_name == "weekly_review":
            prompt_text = await self.generate_weekly_review_prompt()
        else:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32601,
                    "message": f"Unknown prompt: {prompt_name}"
                }
            }
        
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "description": f"Generated {prompt_name} prompt",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": prompt_text
                        }
                    }
                ]
            }
        }
    
    # Content generation methods
    async def get_all_tasks_content(self) -> str:
        """Get all tasks formatted content"""
        tasks = self.storage.get_all_tasks()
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

    async def get_today_tasks_content(self) -> str:
        """Get today's tasks formatted content"""
        from datetime import date
        today = date.today().isoformat()
        today_tasks = [
            task for task in self.storage.get_all_tasks() 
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

    async def get_task_content(self, task_id: str) -> str:
        """Get individual task content"""
        task = self.storage.get_task(task_id)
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

    # Tool implementations
    async def create_task(self, arguments: Dict[str, Any]) -> str:
        """Create a new task"""
        try:
            task = self.storage.create_task(
                title=arguments["title"],
                description=arguments.get("description", ""),
                priority=arguments.get("priority", "medium"),
                due_date=arguments.get("due_date", "")
            )
            logger.info(f"Remote task created: {task.id} - {task.title}")
            return f"✅ Created task: '{task.title}' (ID: {task.id[:8]})"
        except Exception as e:
            logger.error(f"Task creation failed: {e}")
            return f"❌ Error creating task: {e}"

    async def complete_task(self, arguments: Dict[str, Any]) -> str:
        """Complete a task"""
        task_id = arguments["task_id"]
        task = self.storage.update_task(task_id, completed=True)
        if task:
            logger.info(f"Remote task completed: {task_id}")
            return f"✅ Completed task: '{task.title}'"
        else:
            return f"❌ Task {task_id} not found"

    async def search_tasks(self, arguments: Dict[str, Any]) -> str:
        """Search tasks"""
        query = arguments["query"].lower()
        matching_tasks = [
            task for task in self.storage.get_all_tasks()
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

    # Prompt generators
    async def generate_daily_planning_prompt(self, arguments: Dict[str, Any]) -> str:
        """Generate daily planning prompt"""
        focus_area = arguments.get("focus_area", "general")
        today_tasks = await self.get_today_tasks_content()
        all_tasks = await self.get_all_tasks_content()
        
        from datetime import date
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

    async def generate_weekly_review_prompt(self) -> str:
        """Generate weekly review prompt"""
        all_tasks = await self.get_all_tasks_content()
        
        from datetime import date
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

# Create server instance
server = StreamableMCPServer()
app = server.app

import os

port = int(os.getenv("PORT", 8000))  # Railway provides PORT env var


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "remote_server:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )