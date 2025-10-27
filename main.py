from fastapi import FastAPI, Request, WebSocket
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
import os
from dotenv import load_dotenv
from groq import Groq
import json
import uuid
from typing import Dict, List, Any
from supermemory import Supermemory  
import opik 
from .system_prompt import SYSTEM_PROMPT

load_dotenv()

app = FastAPI()

# Load API keys
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
WOLFRAM_API_KEY = os.getenv("WOLFRAM_API_KEY")
SUPERMEMORY_API_KEY = os.getenv("SUPERMEMORY_API_KEY")
OPIK_API_KEY = os.getenv("OPIK_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found in environment variables")
if not SUPERMEMORY_API_KEY:
    raise ValueError("SUPERMEMORY_API_KEY not found in environment variables")
if not WOLFRAM_API_KEY:
    raise ValueError("WOLFRAM_API_KEY not found in environment variables")
if not OPIK_API_KEY:
    raise ValueError("OPIK_API_KEY not found in environment variables")

client = Groq(api_key=GROQ_API_KEY)
memory_client = Supermemory(api_key=SUPERMEMORY_API_KEY)  
opik.configure(api_key=OPIK_API_KEY) 

# Optional: In-memory for short-term sessions (Supermemory handles long-term)
conversations: Dict[str, List[Dict[str, str]]] = {}

# Mount static files if you add CSS/JS separately (optional; HTML is self-contained)
# app.mount("/static", StaticFiles(directory="static"), name="static")

# Templates directory for serving index.html
templates = Jinja2Templates(directory="templates")

def get_or_create_conversation(session_id: str) -> List[Dict[str, str]]:
    if session_id not in conversations:
        system_prompt = SYSTEM_PROMPT
        conversations[session_id] = [{"role": "system", "content": system_prompt}]
    return conversations[session_id]

def prune_conversation(messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    # Keep system + last 18 messages (9 turns) to avoid token limits
    if len(messages) > 19:
        return [{"role": "system", "content": messages[0]["content"]}] + messages[-18:]
    return messages

async def get_supermemory_context(prompt: str, session_id: str) -> str:
    """Search Supermemory for relevant context and format it for injection."""
    try:
        # Search for relevant memories using the prompt as query
        search_response = await memory_client.search.execute(q=prompt, limit=3)  # Top 3 relevant memories
        if search_response.results:
            # Format retrieved memories as context string
            context = "\n".join([f"Memory: {mem['content'][:200]}..." for mem in search_response.results])
            return f"Relevant past context/memories: {context}\n\nUser's current query: {prompt}"
        return prompt  # Fallback to plain prompt if no memories
    except Exception as e:
        print(f"Supermemory search error: {e}")
        return prompt

async def add_to_supermemory(prompt: str, response: str, session_id: str):
    """Store the interaction as a new memory in Supermemory."""
    try:
        full_interaction = f"User: {prompt}\nAssistant: {response}"
        await memory_client.memories.add(content=full_interaction, metadata={"session_id": session_id})
    except Exception as e:
        print(f"Supermemory add error: {e}")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

# HTTP POST endpoint for chat (with Supermemory)
@app.post("/chat")
@opik.track
async def chat_endpoint(request: Request):
    data = await request.json()
    prompt = data.get("prompt", "")
    session_id = data.get("session_id", str(uuid.uuid4()))
    
    if not prompt:
        return {"response": "Please provide a prompt.", "session_id": session_id}
    
    # Get short-term history (optional hybrid)
    messages = get_or_create_conversation(session_id)
    
    # Inject Supermemory context
    augmented_prompt = await get_supermemory_context(prompt, session_id)
    messages.append({"role": "user", "content": augmented_prompt})
    messages = prune_conversation(messages)
    
    try:
        # Call Groq with augmented messages
        chat_completion = client.chat.completions.create(
            messages=messages,
            temperature=0.1,
            max_tokens=2048,
            model= "groq/compound-mini",
            compound_custom={
                "tools":{
                    "enabled_tools":["browser_automation", "web_search", "wolfram_alpha", "code_interpreter"],
                    "wolfram_settingd":{"authorization":WOLFRAM_API_KEY}
                }
            }
        )
        
        response_message = chat_completion.choices[0].message.content
        messages.append({"role": "assistant", "content": response_message})
        
        # Store in Supermemory for long-term persistence
        await add_to_supermemory(prompt, response_message, session_id)
        
        return {"response": response_message, "session_id": session_id}
    
    except Exception as e:
        return {"response": f"Error processing request: {str(e)}", "session_id": session_id}

# WebSocket endpoint for chat (with Supermemory) - Async compatible
@app.websocket("/ws")
@opik.track
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            try:
                prompt_data = json.loads(data)
                prompt = prompt_data.get("prompt", "")
                session_id = prompt_data.get("session_id", str(uuid.uuid4()))
                if not prompt:
                    await websocket.send_text(json.dumps({"response": "Please provide a prompt.", "session_id": session_id}))
                    continue
            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({"response": "Invalid JSON format.", "session_id": str(uuid.uuid4())}))
                continue
            
            # Get short-term history
            messages = get_or_create_conversation(session_id)
            
            # Inject Supermemory context
            augmented_prompt = await get_supermemory_context(prompt, session_id)
            messages.append({"role": "user", "content": augmented_prompt})
            messages = prune_conversation(messages)
            
            try:
                # Call Groq
                chat_completion = client.chat.completions.create(
                    messages=messages,
                    temperature=0.1,
                    max_tokens=2048,
                    model= "groq/compound-mini",
                    compound_custom={
                        "tools":{
                            "enabled_tools":["browser_automation", "web_search", "wolfram_alpha", "code_interpreter"],
                            "wolfram_settingd":{"authorization":WOLFRAM_API_KEY}
                        }
                    }
                )
                
                response_message = chat_completion.choices[0].message.content
                messages.append({"role": "assistant", "content": response_message})
                
                # Store in Supermemory
                await add_to_supermemory(prompt, response_message, session_id)
                
                await websocket.send_text(json.dumps({"response": response_message, "session_id": session_id}))
            
            except Exception as e:
                await websocket.send_text(json.dumps({"response": f"Error processing request: {str(e)}", "session_id": session_id}))
            
    except Exception as disconnect_error:
        print(f"WebSocket disconnected: {disconnect_error}")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
