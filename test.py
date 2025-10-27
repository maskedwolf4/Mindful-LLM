from groq import Groq
import os
from dotenv import load_dotenv

load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
WOLFRAM_API_KEY = os.getenv("WOLFRAM_API_KEY")

client = Groq(api_key=GROQ_API_KEY)

def llm_call(prompt: str) -> str:

    system_prompt = """You are and helpful assistant for surfing weband providing answers to user questions. 
    You also have additional capabilities of code generation and execution.
    You have acces to wolfram-alpha for performing scientific calculations and mathematical operations.
    Always maiantain a professional but friendly tone while responding to user
    
    """

    user_prompt = prompt

    chat_completion = client.chat.completions.create(
        messages=[
            {

                "role": "user",
                "content": system_prompt,
            },
            {
                "role": "user",
                "content" : user_prompt,
            }
        ],
        model= "groq/compound-mini",
        compound_custom={
            "tools":{
                "enabled_tools":["browser_automation", "web_search", "wolfram_alpha", "code_interpreter"],
                "wolfram_settingd":{"authorization":WOLFRAM_API_KEY}
            }
        }
    )

    message = chat_completion.choices[0].message.content
    return message

# prompt = "Give me info about Next generation sequencing"
# print(llm_call(prompt=prompt))